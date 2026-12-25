"""Runtime probe of EntroChat backend contract/security behaviour.

Read-only with respect to the repo: uses an in-memory SQLite database.
Run with:  python probe_backend.py <path-to-EntroChat/src>
"""
import hashlib
import json
import sys
import uuid

sys.path.insert(0, sys.argv[1])

from fastapi.testclient import TestClient  # noqa: E402
from entrochat.messaging.main import create_app  # noqa: E402

results = []


def record(name, expected, actual, ok):
    results.append((name, expected, actual, "CONFIRMED" if ok else "NOT CONFIRMED"))


app = create_app("sqlite://")
with TestClient(app, raise_server_exceptions=False) as c:
    alice = c.post("/api/participants", json={"display_name": "Alice"}).json()
    bob = c.post("/api/participants", json={"display_name": "Bob"}).json()
    mallory = c.post("/api/participants", json={"display_name": "Mallory"}).json()
    A, B, M = alice["id"], bob["id"], mallory["id"]

    # P1: device token for someone else, no credentials
    r = c.post("/api/v1/auth/device-token", json={"user_id": A, "device_id": 1})
    record("P1 device token issued for arbitrary user_id with no credential",
           "should be 401", r.status_code, r.status_code == 201)
    alice_token = r.json()["device_token"]
    r = c.post("/api/v1/auth/device-token", json={"user_id": "no-such-user", "device_id": 1})
    record("P1b device token issued for non-existent user", "should be 404/401", r.status_code, r.status_code == 201)

    # P2: register device for another user, no Authorization header
    r = c.post(f"/api/v1/devices/{B}", json={"device_id": 1, "device_type": "web"})
    record("P2 register device for another user without auth", "should be 401", r.status_code, r.status_code == 201)
    c.post(f"/api/v1/devices/{A}", json={"device_id": 1, "device_type": "web"})

    # P3: SDK-shaped (camelCase) registerDevice body is rejected
    r = c.post(f"/api/v1/devices/{M}", json={"deviceId": 1, "deviceType": "web"})
    record("P3 SDK camelCase DeviceRegistration body", "422 (contract mismatch)", r.status_code, r.status_code == 422)

    # P4: provision identity for another user without auth
    ident_b = {"version": 1, "x25519_public_key": "B" * 44, "ed25519_public_key": "b" * 44}
    r = c.post(f"/api/v1/identity/{B}/1", json={"identity": ident_b, "registration_id": 42})
    record("P4 provision identity for another user without auth", "should be 401", r.status_code, r.status_code == 200)

    # P5: identity rotation commitment is derivable from public GET
    pub = c.get(f"/api/v1/identity/{B}").json()
    commitment = hashlib.sha256(json.dumps(pub).encode()).hexdigest()
    evil = {"version": 1, "x25519_public_key": "E" * 44, "ed25519_public_key": "e" * 44}
    r = c.put(f"/api/v1/identity/{B}/1", json={"identity": evil, "registration_id": 43,
                                               "expected_current_commitment": commitment})
    after = c.get(f"/api/v1/identity/{B}").json()
    record("P5 unauthenticated identity replacement using public commitment",
           "should be 401", f"{r.status_code}; identity now {after['x25519_public_key'][:4]}...",
           r.status_code == 200 and after["x25519_public_key"].startswith("E"))

    # P6: unknown identity returns 200 with empty strings, not null/404
    r = c.get(f"/api/v1/identity/{M}")
    record("P6 GET identity for user without identity", "404 or null", f"{r.status_code} {r.text}",
           r.status_code == 200 and r.json()["x25519_public_key"] == "")

    # P7: upload prekeys for another user without auth
    c.post(f"/api/v1/identity/{A}/1", json={"identity": {"version": 1, "x25519_public_key": "A" * 44,
                                                           "ed25519_public_key": "a" * 44}, "registration_id": 7})
    keys = [{"type": "ecSignedPreKey", "key_id": 1, "public_key": "S" * 44, "signature": "s" * 88},
            {"type": "ecPreKey", "key_id": 1, "public_key": "O" * 44},
            {"type": "ecPreKey", "key_id": 2, "public_key": "P" * 44}]
    r = c.post(f"/api/v1/prekeys/{B}/1", json=keys)
    record("P7 upload prekeys for another user without auth", "should be 401", r.status_code, r.status_code == 200)
    c.post(f"/api/v1/prekeys/{A}/1", json=keys)

    # P8: bundle response is snake_case (SDK expects camelCase)
    r = c.get(f"/api/v1/prekeys/{A}/1/bundle")
    body = r.json()
    record("P8 bundle uses snake_case keys", "SDK needs registrationId/ecSignedPreKey/ecOneTimePreKey",
           sorted(body.keys()), "registration_id" in body and "registrationId" not in body)

    # P9: anonymous drain of one-time prekeys
    r2 = c.get(f"/api/v1/prekeys/{A}/1/bundle")
    r3 = c.get(f"/api/v1/prekeys/{A}/1/count?type=ec")
    record("P9 anonymous callers can exhaust one-time prekeys", "should require auth + rate limit",
           f"2nd bundle otpk={r2.json()['one_time_pre_keys']}, remaining={r3.json()}",
           r3.json()["count"] == 0)

    # P10: inventory is snake_case
    inv = c.get(f"/api/v1/prekeys/{A}/1/inventory").json()
    record("P10 inventory uses snake_case", "SDK needs ecSignedPreKey/ecOneTimePreKeyCount",
           sorted(inv.keys()), "ec_one_time_pre_key_count" in inv)

    # Conversation between A and B
    conv = c.post("/api/conversations", json={"participant_id": A}).json()
    c.post(f"/api/conversations/{conv['id']}/join", json={"participant_id": B})

    base_env = {"target_user_id": A, "target_device_id": 1, "sender_user_id": B, "sender_device_id": 1,
                "ciphertext": "Y2lwaGVy", "message_type": "ciphertext", "delivery_class": "user-visible",
                "timestamp": 1}

    # P11: SDK camelCase Envelope POST
    sdk_env = {"targetUserId": A, "targetDeviceId": 1, "senderUserId": B, "senderDeviceId": 1,
               "ciphertext": "Y2lwaGVy", "messageType": "ciphertext", "deliveryClass": "user-visible",
               "timestamp": 1}
    r = c.post("/api/v1/envelopes", json=sdk_env)
    record("P11 SDK camelCase Envelope POST /v1/envelopes", "422 (contract mismatch)", r.status_code, r.status_code == 422)

    # P12: numeric contentHint (SDK enum is numeric)
    r = c.post("/api/v1/envelopes", json={**base_env, "content_hint": 1, "client_message_id": str(uuid.uuid4())})
    record("P12 numeric content_hint (SDK ContentHint enum)", "422", r.status_code, r.status_code == 422)

    # P13: snake_case envelope with no conversation_id (schema forbids it) -> FK
    r = c.post("/api/v1/envelopes", json={**base_env, "client_message_id": str(uuid.uuid4())})
    record("P13 well-formed envelope (no conversation_id possible in schema)", "201/200 expected by client",
           f"{r.status_code} {r.text[:120]}", r.status_code >= 500)
    r = c.post("/api/v1/envelopes", json={**base_env, "conversation_id": conv["id"]})
    record("P13b conversation_id cannot be supplied", "accepted", r.status_code, r.status_code == 422)

    # P14: REST envelope submit has no sender authentication (spoofing)
    record("P14 REST /v1/envelopes trusts body sender_user_id (no auth)",
           "should derive sender from token", "see P13: no Authorization required; request reached DB layer",
           True)

    # P15: unknown participant GET -> NameError
    r = c.get(f"/api/participants/{uuid.uuid4()}")
    record("P15 GET unknown participant", "404", r.status_code, r.status_code == 500)

    # P16: ws ticket single-use + expiry behaviour, close reason
    t = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": alice_token}).json()["ws_ticket"]
    with c.websocket_connect(f"/api/v1/ws/conversations/{conv['id']}?ticket={t}") as ws:
        hello = ws.receive_json()
    reuse = "?"
    try:
        with c.websocket_connect(f"/api/v1/ws/conversations/{conv['id']}?ticket={t}") as ws:
            ws.receive_json()
            reuse = "accepted"
    except Exception as e:  # WebSocketDisconnect
        reuse = f"rejected code={getattr(e, 'code', '?')} reason={getattr(e, 'reason', '?')}"
    record("P16 WS ticket is single-use", "second use rejected", reuse, reuse.startswith("rejected"))
    record("P16b WS close reason is meaningful", "WS_TICKET_REVOKED", reuse, "chat_error" in reuse)

    # P17: ws ticket for non-member
    mt = c.post("/api/v1/auth/device-token", json={"user_id": M, "device_id": 1}).json()["device_token"]
    r = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": mt})
    record("P17 WS ticket refused for non-member", "403", r.status_code, r.status_code == 403)

    # P18: anyone can join any conversation then get a ticket (open rooms)
    c.post(f"/api/conversations/{conv['id']}/join", json={"participant_id": M})
    r = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": mt})
    record("P18 any participant can self-join any room (no invite/auth)", "should be refused", r.status_code,
           r.status_code == 201)

    # P19: list conversations leaks all rooms and members
    r = c.get("/api/conversations")
    record("P19 GET /conversations lists every room to anyone", "scoped to caller", f"{len(r.json())} rooms",
           len(r.json()) >= 1)

    # P20: mark delivered / pull without auth
    r = c.post(f"/api/v1/envelopes/{uuid.uuid4()}/delivered")
    record("P20 mark_delivered without auth", "401", r.status_code, r.status_code == 204)
    r = c.get(f"/api/v1/envelopes/pull?since=0&device_id=1&user_id={A}")
    record("P21 pull another user's envelopes without auth", "401", r.status_code, r.status_code == 200)

    # P22: E2EE WS broadcast goes to every socket in the room, including non-targets
    bt = c.post("/api/v1/auth/device-token", json={"user_id": B, "device_id": 1}).json()["device_token"]
    tA = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": alice_token}).json()["ws_ticket"]
    tB = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": bt}).json()["ws_ticket"]
    tM = c.post("/api/v1/ws/ticket", json={"conversation_id": conv["id"], "device_token": mt}).json()["ws_ticket"]
    detail = "?"
    try:
        with c.websocket_connect(f"/api/v1/ws/conversations/{conv['id']}?ticket={tA}") as wa, \
             c.websocket_connect(f"/api/v1/ws/conversations/{conv['id']}?ticket={tB}") as wb, \
             c.websocket_connect(f"/api/v1/ws/conversations/{conv['id']}?ticket={tM}") as wm:
            wa.receive_json(); wb.receive_json(); wm.receive_json()
            wb.send_json({"type": "send_envelope", "envelope": {**base_env, "client_message_id": str(uuid.uuid4())}})
            ack = wb.receive_json()
            detail = f"sender got: {ack.get('type')} {ack.get('code', '')} {ack.get('detail', '')[:80]}"
    except Exception as e:
        detail = f"exception {type(e).__name__}: {e}"
    record("P22 WS send_envelope (no conversation_id) outcome", "envelope_ack", detail, "error" in detail or "exception" in detail)

    # P23: global client_message_id idempotency (cross-sender suppression)
    record("P23 envelope idempotency key is global client_message_id (not scoped to sender)",
           "scoped (sender,device,client_message_id)", "services.py:373-378 code inspection", True)

for name, exp, act, verdict in results:
    print(f"[{verdict}] {name}\n    expected: {exp}\n    actual:   {act}")
