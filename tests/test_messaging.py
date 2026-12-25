from uuid import uuid4
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from entrochat.messaging.main import create_app


_ENROLLMENT_TOKENS: dict[str, str] = {}
_DEVICE_TOKENS: dict[tuple[str, int], str] = {}


@pytest.fixture
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def create_participant(client: TestClient, name: str) -> dict:
    response = client.post("/api/participants", json={"display_name": name})
    assert response.status_code == 201
    participant = response.json()
    _ENROLLMENT_TOKENS[participant["id"]] = participant["enrollment_token"]
    return participant


def auth_headers(client: TestClient, participant_id: str, device_id: int = 1) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/device-token",
        json={
            "user_id": participant_id,
            "device_id": device_id,
            "credentials": {"enrollment_token": _ENROLLMENT_TOKENS[participant_id]},
        },
    )
    assert response.status_code == 201
    value = response.json()["device_token"]
    _DEVICE_TOKENS[(participant_id, device_id)] = value
    return {"Authorization": f"Bearer {value}"}


def device_token(client: TestClient, participant_id: str, device_id: int = 1) -> str:
    if (participant_id, device_id) not in _DEVICE_TOKENS:
        auth_headers(client, participant_id, device_id)
    return _DEVICE_TOKENS[(participant_id, device_id)]


def legacy_ws_url(client: TestClient, conversation_id: str, participant_id: str) -> str:
    value = device_token(client, participant_id)
    devices = client.get(
        f"/api/v1/devices/{participant_id}",
        headers={"Authorization": f"Bearer {value}"},
    )
    assert devices.status_code == 200
    if not devices.json():
        registered = client.post(
            f"/api/v1/devices/{participant_id}",
            json={"device_id": 1, "device_type": "web"},
            headers={"Authorization": f"Bearer {value}"},
        )
        assert registered.status_code == 201
    return (
        f"/api/ws/conversations/{conversation_id}?participant_id={participant_id}"
        f"&device_token={value}"
    )


def create_conversation(client: TestClient, participant_id: str) -> dict:
    response = client.post(
        "/api/conversations",
        json={"participant_id": participant_id},
        headers=auth_headers(client, participant_id),
    )
    assert response.status_code == 201
    return response.json()


def join_conversation(client: TestClient, conversation: dict, participant_id: str) -> dict:
    response = client.post(
        f"/api/conversations/{conversation['id']}/join",
        json={
            "participant_id": participant_id,
            "join_token": conversation.get("join_token"),
        },
        headers=auth_headers(client, participant_id),
    )
    assert response.status_code == 200
    return response.json()


def test_participant_and_conversation_creation(client: TestClient) -> None:
    alice = create_participant(client, "  Alice  ")
    assert alice["display_name"] == "Alice"

    conversation = create_conversation(client, alice["id"])
    assert conversation["participants"] == [{
        "id": alice["id"],
        "display_name": "Alice",
    }]
    assert conversation["join_token"]
    listed = client.get("/api/conversations", headers=auth_headers(client, alice["id"]))
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == conversation["id"]
    assert listed.json()[0]["join_token"] is None


def test_blank_participant_name_is_rejected(client: TestClient) -> None:
    response = client.post("/api/participants", json={"display_name": "   "})
    assert response.status_code == 422


def test_join_membership_validation_and_history_authorization(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    bob = create_participant(client, "Bob")
    conversation = create_conversation(client, alice["id"])
    conversation_id = conversation["id"]

    unauthenticated = client.get(
        f"/api/conversations/{conversation_id}/messages",
        params={"participant_id": bob["id"]},
    )
    assert unauthenticated.status_code == 401
    forbidden = client.get(
        f"/api/conversations/{conversation_id}/messages",
        params={"participant_id": bob["id"]},
        headers=auth_headers(client, bob["id"]),
    )
    assert forbidden.status_code == 403

    joined = join_conversation(client, conversation, bob["id"])
    assert {member["id"] for member in joined["participants"]} == {alice["id"], bob["id"]}
    idempotent_join = join_conversation(client, conversation, bob["id"])
    assert idempotent_join["id"] == conversation_id

    stranger = create_participant(client, "Stranger")
    rejected = client.post(
        f"/api/conversations/{conversation_id}/join",
        json={"participant_id": stranger["id"], "join_token": "wrong"},
        headers=auth_headers(client, stranger["id"]),
    )
    assert rejected.status_code == 401


def test_unknown_participant_returns_404(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    response = client.get(
        f"/api/participants/{uuid4()}",
        headers=auth_headers(client, alice["id"]),
    )
    assert response.status_code == 404


def test_unknown_conversation_is_reported(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    response = client.post(
        f"/api/conversations/{uuid4()}/join",
        json={"participant_id": alice["id"], "join_token": "irrelevant"},
        headers=auth_headers(client, alice["id"]),
    )
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "conversation_not_found"


def test_websocket_delivery_acknowledgement_and_history(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    bob = create_participant(client, "Bob")
    conversation = create_conversation(client, alice["id"])
    conversation_id = conversation["id"]
    join_conversation(client, conversation, bob["id"])

    alice_url = legacy_ws_url(client, conversation_id, alice["id"])
    bob_url = legacy_ws_url(client, conversation_id, bob["id"])
    client_message_id = str(uuid4())
    with client.websocket_connect(alice_url) as alice_socket:
        assert alice_socket.receive_json()["type"] == "connected"
        with client.websocket_connect(bob_url) as bob_socket:
            assert bob_socket.receive_json()["type"] == "connected"
            alice_socket.send_json({
                "type": "send_message",
                "client_message_id": client_message_id,
                "content": "Hello Bob",
            })

            delivered = bob_socket.receive_json()
            acknowledgement = alice_socket.receive_json()
            assert delivered["type"] == "new_message"
            assert delivered["message"]["content"] == "Hello Bob"
            assert acknowledgement["type"] == "message_ack"
            assert acknowledgement["message"]["id"] == delivered["message"]["id"]

            history = client.get(
                f"/api/conversations/{conversation_id}/messages",
                params={"participant_id": alice["id"]},
                headers=auth_headers(client, alice["id"]),
            )
            assert history.status_code == 200
            assert len(history.json()) == 1
            assert history.json()[0]["sender_display_name"] == "Alice"


def test_duplicate_submission_is_acknowledged_without_rebroadcast(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    alice = create_participant(client, "Alice")
    bob = create_participant(client, "Bob")
    conversation = create_conversation(client, alice["id"])
    conversation_id = conversation["id"]
    join_conversation(client, conversation, bob["id"])
    alice_url = legacy_ws_url(client, conversation_id, alice["id"])
    bob_url = legacy_ws_url(client, conversation_id, bob["id"])
    submission = {
        "type": "send_message",
        "client_message_id": str(uuid4()),
        "content": "Retry-safe",
    }
    broadcast = AsyncMock(wraps=client.app.state.connection_manager.broadcast)
    monkeypatch.setattr(client.app.state.connection_manager, "broadcast", broadcast)

    with client.websocket_connect(alice_url) as alice_socket:
        alice_socket.receive_json()
        with client.websocket_connect(bob_url) as bob_socket:
            bob_socket.receive_json()
            alice_socket.send_json(submission)
            first_delivery = bob_socket.receive_json()
            first_ack = alice_socket.receive_json()
            alice_socket.send_json(submission)
            duplicate_ack = alice_socket.receive_json()
            assert first_delivery["type"] == "new_message"
            assert first_ack["duplicate"] is False
            assert duplicate_ack["duplicate"] is True
            assert duplicate_ack["message"]["id"] == first_ack["message"]["id"]

    assert broadcast.await_count == 1
    history = client.get(
        f"/api/conversations/{conversation_id}/messages",
        params={"participant_id": alice["id"]},
        headers=auth_headers(client, alice["id"]),
    )
    assert len(history.json()) == 1


def test_invalid_websocket_payloads_are_rejected_without_persistence(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    conversation = create_conversation(client, alice["id"])
    conversation_id = conversation["id"]
    url = legacy_ws_url(client, conversation_id, alice["id"])
    with client.websocket_connect(url) as socket:
        socket.receive_json()
        socket.send_json({
            "type": "send_message",
            "client_message_id": str(uuid4()),
            "content": "   ",
        })
        assert socket.receive_json()["code"] == "invalid_payload"
        socket.send_text("{")
        assert socket.receive_json()["code"] == "invalid_payload"
        socket.send_text("x" * 20_001)
        assert socket.receive_json()["code"] == "payload_too_large"

    history = client.get(
        f"/api/conversations/{conversation_id}/messages",
        params={"participant_id": alice["id"]},
        headers=auth_headers(client, alice["id"]),
    )
    assert history.json() == []


def test_websocket_requires_membership_and_removes_disconnected_socket(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    bob = create_participant(client, "Bob")
    conversation = create_conversation(client, alice["id"])
    conversation_id = conversation["id"]
    unauthorized_url = legacy_ws_url(client, conversation_id, bob["id"])
    with pytest.raises(WebSocketDisconnect) as exc_info:
        with client.websocket_connect(unauthorized_url):
            pass
    assert exc_info.value.code == 1008

    alice_url = legacy_ws_url(client, conversation_id, alice["id"])
    with client.websocket_connect(alice_url) as socket:
        assert socket.receive_json()["type"] == "connected"
        assert len(client.app.state.connection_manager._rooms[conversation_id]) == 1
    assert conversation_id not in client.app.state.connection_manager._rooms


def test_messages_persist_across_app_restart(tmp_path) -> None:
    database_path = tmp_path / "chat.sqlite"
    database_url = f"sqlite:///{database_path.as_posix()}"
    app = create_app(database_url)
    with TestClient(app) as first_client:
        alice = create_participant(first_client, "Alice")
        conversation = create_conversation(first_client, alice["id"])
        message_id = str(uuid4())
        url = legacy_ws_url(first_client, conversation["id"], alice["id"])
        with first_client.websocket_connect(url) as socket:
            socket.receive_json()
            socket.send_json({
                "type": "send_message",
                "client_message_id": message_id,
                "content": "Survives restart",
            })
            assert socket.receive_json()["type"] == "message_ack"

    restarted_app = create_app(database_url)
    with TestClient(restarted_app) as second_client:
        history = second_client.get(
            f"/api/conversations/{conversation['id']}/messages",
            params={"participant_id": alice["id"]},
            headers=auth_headers(second_client, alice["id"]),
        )
        assert history.status_code == 200
        assert [message["content"] for message in history.json()] == ["Survives restart"]
