"""API and WebSocket regressions for the authenticated E2EE relay."""

from datetime import datetime, timezone, timedelta
import hashlib
import json
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from starlette.websockets import WebSocketDisconnect

from entrochat.messaging.main import create_app
from entrochat.messaging.models import DeviceToken, Envelope, PreKey


@pytest.fixture
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def participant(client: TestClient, name: str) -> dict:
    response = client.post("/api/participants", json={"display_name": name})
    assert response.status_code == 201
    return response.json()


def token(client: TestClient, user: dict, device_id: int = 1) -> str:
    response = client.post(
        "/api/v1/auth/device-token",
        json={
            "user_id": user["id"],
            "device_id": device_id,
            "credentials": {"enrollment_token": user["enrollment_token"]},
        },
    )
    assert response.status_code == 201
    return response.json()["device_token"]


def auth(value: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {value}"}


def register(client: TestClient, user: dict, value: str) -> None:
    response = client.post(
        f"/api/v1/devices/{user['id']}",
        json={"device_id": 1, "device_type": "web"},
        headers=auth(value),
    )
    assert response.status_code == 201


def identity(marker: str) -> dict:
    return {
        "version": 1,
        "x25519_public_key": marker.upper() * 44,
        "ed25519_public_key": marker.lower() * 44,
    }


def provision(client: TestClient, user: dict, value: str, value_identity: dict) -> None:
    response = client.post(
        f"/api/v1/identity/{user['id']}/1",
        json={"identity": value_identity, "registration_id": 42},
        headers=auth(value),
    )
    assert response.status_code == 200


def prekeys() -> list[dict]:
    return [
        {"type": "ecSignedPreKey", "key_id": 1, "public_key": "S" * 44, "signature": "s" * 88},
        {"type": "ecPreKey", "key_id": 1, "public_key": "O" * 44},
        {"type": "ecPreKey", "key_id": 2, "public_key": "P" * 44},
        {"type": "kemOneTimePreKey", "key_id": 1, "public_key": "K" * 44, "signature": "k" * 88},
        {"type": "kemOneTimePreKey", "key_id": 2, "public_key": "L" * 44, "signature": "l" * 88},
        {"type": "kemLastResortPreKey", "key_id": 1, "public_key": "R" * 44, "signature": "r" * 88},
    ]


def upload(client: TestClient, user: dict, value: str) -> None:
    response = client.post(
        f"/api/v1/prekeys/{user['id']}/1",
        json=prekeys(),
        headers=auth(value),
    )
    assert response.status_code == 200


def conversation_between(client: TestClient, alice: dict, bob: dict, alice_token: str) -> dict:
    response = client.post(
        "/api/conversations/between",
        json={"participant_ids": [alice["id"], bob["id"]]},
        headers=auth(alice_token),
    )
    assert response.status_code == 201
    return response.json()


def envelope(conversation: dict, sender: dict, target: dict, marker: str = "Y2lwaGVy") -> dict:
    return {
        "conversation_id": conversation["id"],
        "target_user_id": target["id"],
        "target_device_id": 1,
        "sender_user_id": sender["id"],
        "sender_device_id": 1,
        "ciphertext": marker,
        "message_type": "ciphertext",
        "delivery_class": "user-visible",
        "content_kind": "message",
        "timestamp": 1,
        "client_message_id": str(uuid4()),
        "content_hint": 1,
    }


def test_enrollment_and_device_ownership_are_enforced(client: TestClient) -> None:
    alice = participant(client, "Alice")
    bob = participant(client, "Bob")

    missing = client.post(
        "/api/v1/auth/device-token",
        json={"user_id": alice["id"], "device_id": 1},
    )
    assert missing.status_code == 401
    nonexistent = client.post(
        "/api/v1/auth/device-token",
        json={"user_id": "missing", "device_id": 1, "credentials": {"enrollment_token": "x"}},
    )
    assert nonexistent.status_code == 404
    wrong = client.post(
        "/api/v1/auth/device-token",
        json={"user_id": alice["id"], "device_id": 1, "credentials": {"enrollment_token": "wrong"}},
    )
    assert wrong.status_code == 401

    alice_token = token(client, alice)
    bob_token = token(client, bob)
    register(client, alice, alice_token)

    spoofed = client.post(
        f"/api/v1/devices/{alice['id']}",
        json={"device_id": 1, "device_type": "web"},
        headers=auth(bob_token),
    )
    assert spoofed.status_code == 401
    anonymous = client.post(
        f"/api/v1/identity/{alice['id']}/1",
        json={"identity": identity("a"), "registration_id": 42},
    )
    assert anonymous.status_code == 401
    stolen = client.post(
        f"/api/v1/identity/{alice['id']}/1",
        json={"identity": identity("a"), "registration_id": 42},
        headers=auth(bob_token),
    )
    assert stolen.status_code == 401


def test_identity_replacement_requires_ownership_and_commitment(client: TestClient) -> None:
    alice = participant(client, "Alice")
    alice_token = token(client, alice)
    register(client, alice, alice_token)
    original = identity("a")
    provision(client, alice, alice_token, original)

    # Exact tuple re-provisioning is idempotent; a different tuple is not.
    provision(client, alice, alice_token, original)
    changed = client.post(
        f"/api/v1/identity/{alice['id']}/1",
        json={"identity": identity("b"), "registration_id": 42},
        headers=auth(alice_token),
    )
    assert changed.status_code == 409

    commitment = hashlib.sha256(
        json.dumps(original, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    wrong_commitment = client.put(
        f"/api/v1/identity/{alice['id']}/1",
        json={
            "identity": identity("b"),
            "registration_id": 43,
            "expected_current_commitment": "0" * 64,
        },
        headers=auth(alice_token),
    )
    assert wrong_commitment.status_code == 409
    rotated = client.put(
        f"/api/v1/identity/{alice['id']}/1",
        json={
            "identity": identity("b"),
            "registration_id": 43,
            "expected_current_commitment": commitment,
        },
        headers=auth(alice_token),
    )
    assert rotated.status_code == 200


def test_prekey_bundle_consumes_each_one_time_key_once(client: TestClient) -> None:
    alice = participant(client, "Alice")
    bob = participant(client, "Bob")
    alice_token = token(client, alice)
    bob_token = token(client, bob)
    register(client, alice, alice_token)
    register(client, bob, bob_token)
    bob_identity = identity("b")
    provision(client, bob, bob_token, bob_identity)
    upload(client, bob, bob_token)

    anonymous = client.get(f"/api/v1/prekeys/{bob['id']}/1/bundle")
    assert anonymous.status_code == 401
    first = client.get(f"/api/v1/prekeys/{bob['id']}/1/bundle", headers=auth(alice_token))
    second = client.get(f"/api/v1/prekeys/{bob['id']}/1/bundle", headers=auth(alice_token))
    assert first.status_code == second.status_code == 200
    assert first.json()["identity"] == bob_identity
    assert first.json()["one_time_pre_keys"][0]["key_id"] == 1
    assert second.json()["one_time_pre_keys"][0]["key_id"] == 2
    assert first.json()["kem_one_time_pre_key"]["key_id"] == 1
    assert second.json()["kem_one_time_pre_key"]["key_id"] == 2
    count = client.get(
        f"/api/v1/prekeys/{bob['id']}/1/count?type=ec",
        headers=auth(alice_token),
    )
    assert count.json()["count"] == 0


def test_expired_prekeys_are_not_consumed_or_returned(client: TestClient) -> None:
    alice = participant(client, "Alice")
    bob = participant(client, "Bob")
    alice_token = token(client, alice)
    bob_token = token(client, bob)
    register(client, alice, alice_token)
    register(client, bob, bob_token)
    provision(client, bob, bob_token, identity("b"))
    upload(client, bob, bob_token)

    with client.app.state.database.session() as session:
        session.query(PreKey).update({PreKey.expires_at: datetime(2000, 1, 1, tzinfo=timezone.utc)})
        session.commit()
    response = client.get(f"/api/v1/prekeys/{bob['id']}/1/bundle", headers=auth(alice_token))
    assert response.status_code == 404
    with client.app.state.database.session() as session:
        assert session.query(PreKey).filter(PreKey.consumed == True).count() == 0
    count = client.get(
        f"/api/v1/prekeys/{bob['id']}/1/count?type=ec",
        headers=auth(alice_token),
    )
    assert count.json()["count"] == 0


def test_envelope_auth_persistence_idempotency_and_acknowledgement(client: TestClient) -> None:
    alice = participant(client, "Alice")
    bob = participant(client, "Bob")
    alice_token = token(client, alice)
    bob_token = token(client, bob)
    register(client, alice, alice_token)
    register(client, bob, bob_token)
    conversation = conversation_between(client, alice, bob, alice_token)
    submission = envelope(conversation, alice, bob)

    anonymous = client.post("/api/v1/envelopes", json=submission)
    assert anonymous.status_code == 401
    spoofed = client.post("/api/v1/envelopes", json=submission, headers=auth(bob_token))
    assert spoofed.status_code == 401
    first = client.post("/api/v1/envelopes", json=submission, headers=auth(alice_token))
    assert first.status_code == 200, first.text
    duplicate = client.post("/api/v1/envelopes", json=submission, headers=auth(alice_token))
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True
    assert duplicate.json()["message_id"] == first.json()["message_id"]

    # The same client ID from another sender is an independent submission.
    reply = envelope(conversation, bob, alice)
    reply["client_message_id"] = submission["client_message_id"]
    accepted_reply = client.post("/api/v1/envelopes", json=reply, headers=auth(bob_token))
    assert accepted_reply.status_code == 200
    assert accepted_reply.json()["duplicate"] is False

    pulled = client.get(
        f"/api/v1/envelopes/pull?since=0&device_id=1&user_id={bob['id']}",
        headers=auth(bob_token),
    )
    assert pulled.status_code == 200
    assert len(pulled.json()["envelopes"]) == 1
    stored = pulled.json()["envelopes"][0]
    assert stored["ciphertext"] == submission["ciphertext"]
    assert stored["conversation_id"] == conversation["id"]
    assert "plaintext" not in stored

    forbidden_ack = client.post(
        f"/api/v1/envelopes/{first.json()['message_id']}/delivered",
        headers=auth(alice_token),
    )
    assert forbidden_ack.status_code == 401
    acknowledged = client.post(
        f"/api/v1/envelopes/{first.json()['message_id']}/delivered",
        headers=auth(bob_token),
    )
    assert acknowledged.status_code == 204

    with client.app.state.database.session() as session:
        rows = session.query(Envelope).all()
        assert len(rows) == 2
        assert all(row.payload.get("ciphertext") for row in rows)


def test_websocket_ticket_reuse_expiry_and_envelope_delivery(client: TestClient) -> None:
    alice = participant(client, "Alice")
    bob = participant(client, "Bob")
    alice_token = token(client, alice)
    bob_token = token(client, bob)
    register(client, alice, alice_token)
    register(client, bob, bob_token)
    conversation = conversation_between(client, alice, bob, alice_token)

    def ticket(value: str) -> str:
        response = client.post(
            "/api/v1/ws/ticket",
            json={"conversation_id": conversation["id"], "device_token": value},
        )
        assert response.status_code == 201
        return response.json()["ws_ticket"]

    invalid_url = f"/api/v1/ws/conversations/{conversation['id']}?ticket=invalid"
    with pytest.raises(WebSocketDisconnect) as invalid:
        with client.websocket_connect(invalid_url):
            pass
    assert invalid.value.code == 1008
    assert invalid.value.reason == "WS_TICKET_INVALID"

    expired_ticket = ticket(alice_token)
    ticket_hash = hashlib.sha256(expired_ticket.encode()).hexdigest()
    with client.app.state.database.session() as session:
        record = session.get(DeviceToken, ticket_hash)
        record.expires_at = datetime(2000, 1, 1, tzinfo=timezone.utc)
        session.commit()
    with pytest.raises(WebSocketDisconnect) as expired:
        with client.websocket_connect(
            f"/api/v1/ws/conversations/{conversation['id']}?ticket={expired_ticket}"
        ):
            pass
    assert expired.value.reason == "WS_TICKET_EXPIRED"

    alice_url = f"/api/v1/ws/conversations/{conversation['id']}?ticket={ticket(alice_token)}"
    bob_url = f"/api/v1/ws/conversations/{conversation['id']}?ticket={ticket(bob_token)}"
    with client.websocket_connect(alice_url) as alice_socket:
        assert alice_socket.receive_json()["type"] == "connected"
        with client.websocket_connect(bob_url) as bob_socket:
            assert bob_socket.receive_json()["type"] == "connected"
            submission = envelope(conversation, alice, bob)
            alice_socket.send_json({"type": "send_envelope", "envelope": submission})
            delivered = bob_socket.receive_json()
            acknowledgement = alice_socket.receive_json()
            assert delivered["type"] == "new_envelope"
            assert delivered["envelope"]["conversation_id"] == conversation["id"]
            assert delivered["envelope"]["ciphertext"] == submission["ciphertext"]
            assert acknowledgement["type"] == "envelope_ack"
            assert acknowledgement["duplicate"] is False

            alice_socket.send_json({"type": "send_envelope", "envelope": submission})
            replay_ack = alice_socket.receive_json()
            assert replay_ack["duplicate"] is True
            assert replay_ack["message_id"] == acknowledgement["message_id"]

    reused_url = alice_url
    with pytest.raises(WebSocketDisconnect) as reused:
        with client.websocket_connect(reused_url):
            pass
    assert reused.value.reason == "WS_TICKET_REVOKED"
