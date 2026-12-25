"""Device-token authentication: enrollment, renewal, recovery, and rejection flows.

These tests exercise the real ``POST /api/v1/auth/device-token`` endpoint against
a fresh in-memory database, mirroring the frontend's request shapes.
"""

from datetime import datetime, timezone, timedelta

from fastapi.testclient import TestClient
import pytest

from entrochat.messaging.main import create_app
from entrochat.messaging.models import DeviceToken
from entrochat.messaging.services import DeviceTokenService


@pytest.fixture
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def create_participant(client: TestClient, name: str) -> dict:
    response = client.post("/api/participants", json={"display_name": name})
    assert response.status_code == 201, response.text
    return response.json()


def enroll_with_credential(
    client: TestClient,
    user_id: str,
    device_id: int,
    enrollment_token: str | None,
    expected_status: int = 201,
):
    body: dict = {"user_id": user_id, "device_id": device_id, "credentials": {}}
    if enrollment_token is not None:
        body["credentials"]["enrollment_token"] = enrollment_token
    response = client.post("/api/v1/auth/device-token", json=body)
    assert response.status_code == expected_status, (
        f"expected {expected_status}, got {response.status_code}: {response.text}"
    )
    if expected_status == 201:
        return response.json()["device_token"]
    return None


def renew_with_bearer(
    client: TestClient,
    user_id: str,
    device_id: int,
    device_token: str | None,
    expected_status: int = 201,
):
    headers = {}
    if device_token is not None:
        headers["Authorization"] = f"Bearer {device_token}"
    response = client.post(
        "/api/v1/auth/device-token",
        json={"user_id": user_id, "device_id": device_id, "credentials": {}},
        headers=headers,
    )
    assert response.status_code == expected_status, (
        f"expected {expected_status}, got {response.status_code}: {response.text}"
    )
    if expected_status == 201:
        return response.json()["device_token"]
    return None


# ---------------------------------------------------------------------------
# 1. Valid first-time enrollment succeeds
# ---------------------------------------------------------------------------
def test_valid_first_time_enrollment_succeeds(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    token = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])
    assert token is not None


# ---------------------------------------------------------------------------
# 2. Missing enrollment token returns 401
# ---------------------------------------------------------------------------
def test_missing_enrollment_token_returns_401(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    enroll_with_credential(client, alice["id"], 1, None, expected_status=401)


# ---------------------------------------------------------------------------
# 3. Invalid enrollment token returns 401
# ---------------------------------------------------------------------------
def test_invalid_enrollment_token_returns_401(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    enroll_with_credential(client, alice["id"], 1, "not-the-enrollment-token", expected_status=401)


# ---------------------------------------------------------------------------
# 4. Unknown participant is rejected (404)
# ---------------------------------------------------------------------------
def test_unknown_participant_is_rejected(client: TestClient) -> None:
    import uuid

    response = client.post(
        "/api/v1/auth/device-token",
        json={
            "user_id": str(uuid.uuid4()),
            "device_id": 1,
            "credentials": {"enrollment_token": "whatever"},
        },
    )
    assert response.status_code == 404, response.text
    assert response.json()["error"]["code"] == "participant_not_found"


# ---------------------------------------------------------------------------
# 5. Valid existing device token can renew its token
# ---------------------------------------------------------------------------
def test_valid_existing_device_token_can_renew(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    first = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])
    assert first is not None
    renewed = renew_with_bearer(client, alice["id"], 1, first)
    assert renewed is not None
    assert renewed != first


# ---------------------------------------------------------------------------
# 6. Invalid Bearer token is rejected
# ---------------------------------------------------------------------------
def test_invalid_bearer_token_is_rejected(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    renew_with_bearer(client, alice["id"], 1, "not-a-valid-token", expected_status=401)


# ---------------------------------------------------------------------------
# 7. Expired or revoked token is rejected
# ---------------------------------------------------------------------------
def test_expired_token_is_rejected(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    token = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])

    # Expire the token directly in the app's own database.
    database = client.app.state.database
    with database.session() as session:
        token_hash = DeviceTokenService._hash_token(token)
        db_token = session.get(DeviceToken, token_hash)
        assert db_token is not None
        db_token.expires_at = datetime.now(timezone.utc) - timedelta(minutes=5)
        db_token.revoked = False
        session.commit()

    renew_with_bearer(client, alice["id"], 1, token, expected_status=401)


def test_revoked_token_is_rejected(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    token = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])

    database = client.app.state.database
    with database.session() as session:
        token_hash = DeviceTokenService._hash_token(token)
        db_token = session.get(DeviceToken, token_hash)
        assert db_token is not None
        db_token.revoked = True
        session.commit()

    renew_with_bearer(client, alice["id"], 1, token, expected_status=401)


# ---------------------------------------------------------------------------
# 8. Device ID mismatch is rejected
# ---------------------------------------------------------------------------
def test_device_id_mismatch_is_rejected(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    token = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])
    # The token is bound to device 1; presenting it with device_id=2 must fail.
    renew_with_bearer(client, alice["id"], 2, token, expected_status=401)


# ---------------------------------------------------------------------------
# 9. Enrollment credential reuse (recovery) is supported by design
# ---------------------------------------------------------------------------
# Design note: the participant enrollment secret is a long-lived recovery
# credential. It is NOT consumed on first enrollment because recovery (loss of
# all devices) must be able to re-enroll with the same credential. One-time-use
# enforcement would break recovery and is therefore not part of this design.
# See docs/DEVICE_ENROLLMENT_AUTH_FIX_REPORT.md for the documented ambiguity.
def test_enrollment_credential_can_reenroll_a_second_device(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    # First device enrolls with the enrollment credential.
    first = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])
    assert first is not None
    # A second device (recovery) may enroll with the same credential.
    second = enroll_with_credential(client, alice["id"], 2, alice["enrollment_token"])
    assert second is not None
    assert first != second


# ---------------------------------------------------------------------------
# 10. Alice and Bob can independently enroll devices
# ---------------------------------------------------------------------------
def test_alice_and_bob_independently_enroll(client: TestClient) -> None:
    alice = create_participant(client, "Alice")
    bob = create_participant(client, "Bob")

    alice_token = enroll_with_credential(client, alice["id"], 1, alice["enrollment_token"])
    bob_token = enroll_with_credential(client, bob["id"], 1, bob["enrollment_token"])

    assert alice_token is not None
    assert bob_token is not None
    assert alice_token != bob_token

    # Bob must not be able to use Alice's enrollment credential.
    enroll_with_credential(
        client, bob["id"], 1, alice["enrollment_token"], expected_status=401
    )

