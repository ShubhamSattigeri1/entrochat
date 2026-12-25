import json
import logging
from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from sqlalchemy import select

from .connection_manager import ConnectionManager
from .database import Database
from .errors import (
    ChatError,
    DeviceTokenInvalid,
    TokenExpired,
    TokenRevoked,
    GroupNotFound,
    GroupMembershipNotActive,
)
from .models import Device, DeviceToken, GroupConversation, GroupMember
from .schemas import MessageSend, EnvelopeSendRequest, WSSendEnvelope, WSMarkDelivered
from .services import (
    ConversationService,
    MessageService,
    EnvelopeService,
    DeviceTokenService,
    DeviceService,
    GroupService,
    message_payload,
    envelope_wire_payload,
)

LOGGER = logging.getLogger("entrochat.messaging.websocket")
MAX_WEBSOCKET_PAYLOAD_BYTES = 20_000
router = APIRouter()


def _send_error(code: str, detail: str) -> dict:
    return {"type": "error", "code": code, "detail": detail}


def _verify_device_token(token: str, session) -> DeviceToken:
    """Verify device token and return the token record."""
    token_service = DeviceTokenService(session)
    try:
        return token_service.verify_token(token)
    except (DeviceTokenInvalid, TokenExpired, TokenRevoked) as e:
        raise ChatError(e.detail) from e


def _ticket_error(code: str) -> ChatError:
    error = ChatError(code)
    error.code = code
    return error


def _verify_ws_ticket(ticket: str, session) -> tuple[str, int]:
    """Verify and consume one single-use WebSocket ticket."""
    ticket_hash = DeviceTokenService._hash_token(ticket)
    
    # Try to get ticket from device_tokens table (where we store tickets with ws_ticket: prefix)
    # We need to find by token_hash where user_id starts with "ws_ticket:"
    # Since we can't easily query by prefix in SQLAlchemy, we'll look up by hash
    # and check if the user_id has the ws_ticket prefix
    
    # First try to find the token by hash
    db_token = session.get(DeviceToken, ticket_hash)
    if not db_token:
        raise _ticket_error("WS_TICKET_INVALID")
    
    # Check if it's a WebSocket ticket (user_id starts with ws_ticket:)
    if not db_token.user_id.startswith("ws_ticket:"):
        raise _ticket_error("WS_TICKET_INVALID")
    
    # Check if revoked
    if db_token.revoked:
        raise _ticket_error("WS_TICKET_REVOKED")
    
    # Check if expired - handle timezone-naive datetimes from database
    now = datetime.now(timezone.utc)
    expires_at = db_token.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < now:
        raise _ticket_error("WS_TICKET_EXPIRED")
    
    # Mark as revoked (single-use)
    db_token.revoked = True
    session.commit()
    
    # Extract original user_id and device_id
    original_user_id = db_token.user_id[len("ws_ticket:"):]
    device_id = db_token.device_id
    
    return original_user_id, device_id


@router.websocket("/api/ws/conversations/{conversation_id}")
async def conversation_socket(
    websocket: WebSocket,
    conversation_id: UUID,
    participant_id: UUID,
    device_token: str,
) -> None:
    """Legacy plaintext WebSocket endpoint with bound device authentication."""
    conversation_id_text = str(conversation_id)
    participant_id_text = str(participant_id)
    database: Database = websocket.app.state.database
    manager: ConnectionManager = websocket.app.state.connection_manager

    try:
        with database.session() as session:
            token = DeviceTokenService(session).verify_token(device_token)
            if token.user_id != participant_id_text:
                await websocket.close(code=1008, reason="device_token_mismatch")
                return
            DeviceService(session).validate_device_ownership(token.user_id, token.device_id)
            ConversationService(session).assert_member(
                conversation_id_text,
                participant_id_text,
            )
    except ChatError as exc:
        await websocket.close(code=1008, reason=exc.code)
        return

    await manager.connect(websocket, conversation_id_text, participant_id_text)
    try:
        await websocket.send_json({
            "type": "connected",
            "conversation_id": conversation_id_text,
            "participant_id": participant_id_text,
        })
        while True:
            raw_payload = await websocket.receive_text()
            if len(raw_payload.encode("utf-8")) > MAX_WEBSOCKET_PAYLOAD_BYTES:
                await websocket.send_json(
                    _send_error("payload_too_large", "WebSocket payload exceeds the allowed size")
                )
                continue
            try:
                decoded = json.loads(raw_payload)
                payload = MessageSend.model_validate(decoded)
            except (json.JSONDecodeError, ValidationError, TypeError, ValueError):
                await websocket.send_json(
                    _send_error(
                        "invalid_payload",
                        "Expected send_message with a UUID client_message_id and non-empty content",
                    )
                )
                continue

            try:
                with database.session() as session:
                    message, created = MessageService(session).create(
                        conversation_id_text,
                        participant_id_text,
                        str(payload.client_message_id),
                        payload.content,
                    )
                    serialized = message_payload(message)
            except ChatError as exc:
                await websocket.send_json(_send_error(exc.code, exc.detail))
                continue
            except Exception:
                LOGGER.exception("Failed to persist a WebSocket message")
                await websocket.send_json(
                    _send_error("message_persistence_failed", "Message could not be saved")
                )
                continue

            if created:
                await manager.broadcast(
                    conversation_id_text,
                    {"type": "new_message", "message": serialized},
                    exclude=websocket,
                )
            await websocket.send_json({
                "type": "message_ack",
                "client_message_id": str(payload.client_message_id),
                "duplicate": not created,
                "message": serialized,
            })
    except WebSocketDisconnect:
        LOGGER.info(
            "Participant %s disconnected from conversation %s",
            participant_id_text,
            conversation_id_text,
        )
    except Exception:
        LOGGER.exception("WebSocket session failed")
        try:
            await websocket.close(code=1011, reason="internal_error")
        except Exception:
            LOGGER.debug("WebSocket already closed after an error")
    finally:
        await manager.disconnect(websocket, conversation_id_text)


@router.websocket("/api/v1/ws/conversations/{conversation_id}")
async def e2ee_conversation_socket(
    websocket: WebSocket,
    conversation_id: UUID,
    ticket: str,
) -> None:
    """E2EE WebSocket endpoint with single-use ticket authentication."""
    conversation_id_text = str(conversation_id)
    database: Database = websocket.app.state.database
    manager: ConnectionManager = websocket.app.state.connection_manager

    # Verify WebSocket ticket (single-use)
    try:
        with database.session() as session:
            user_id, device_id = _verify_ws_ticket(ticket, session)

            # Verify participant membership and current device ownership.
            ConversationService(session).assert_member(conversation_id_text, user_id)
            DeviceService(session).validate_device_ownership(user_id, device_id)

            # If this is a group conversation, verify group membership.
            group = session.get(GroupConversation, conversation_id_text)
            if group is not None:
                group_svc = GroupService(session)
                group_svc.verify_active_member(conversation_id_text, user_id)
    except ChatError as exc:
        await websocket.close(code=1008, reason=exc.code)
        return

    # Connect with device-aware identifier
    device_participant_id = f"{user_id}:{device_id}"
    await manager.connect(websocket, conversation_id_text, device_participant_id)

    try:
        await websocket.send_json({
            "type": "connected",
            "conversation_id": conversation_id_text,
            "user_id": user_id,
            "device_id": device_id,
        })

        while True:
            raw_payload = await websocket.receive_text()
            if len(raw_payload.encode("utf-8")) > MAX_WEBSOCKET_PAYLOAD_BYTES:
                await websocket.send_json(
                    _send_error("payload_too_large", "WebSocket payload exceeds the allowed size")
                )
                continue

            try:
                decoded = json.loads(raw_payload)
                event_type = decoded.get("type")

                if event_type == "send_envelope":
                    payload = WSSendEnvelope.model_validate(decoded)
                    envelope_data = payload.envelope.model_dump(mode="json")
                    supplied_conversation_id = envelope_data.get("conversation_id")
                    if supplied_conversation_id and supplied_conversation_id != conversation_id_text:
                        await websocket.send_json(
                            _send_error("unauthorized", "Envelope conversation does not match the socket")
                        )
                        continue
                    envelope_data["conversation_id"] = conversation_id_text

                    # Validate sender matches authenticated device
                    if envelope_data["sender_user_id"] != user_id:
                        await websocket.send_json(_send_error("unauthorized", "Sender user ID mismatch"))
                        continue
                    if envelope_data["sender_device_id"] != device_id:
                        await websocket.send_json(_send_error("unauthorized", "Sender device ID mismatch"))
                        continue

                    # Submit envelope
                    with database.session() as session:
                        envelope_service = EnvelopeService(session)
                        envelope, duplicate = envelope_service.submit_envelope(
                            envelope_data=envelope_data,
                            sender_user_id=user_id,
                            sender_device_id=device_id,
                            conversation_id=conversation_id_text,
                        )

                    # Deliver only to the addressed device. A replayed client
                    # submission is acknowledged but never rebroadcast.
                    if not duplicate:
                        # Check if this is a group conversation - broadcast to
                        # all active group members if so.
                        group_obj = session.get(GroupConversation, conversation_id_text)
                        if group_obj is not None:
                            group_members = session.execute(
                                select(GroupMember).where(
                                    GroupMember.group_id == conversation_id_text,
                                    GroupMember.status == "active",
                                )
                            ).scalars().all()
                            for member in group_members:
                                member_devices = session.execute(
                                    select(Device).where(
                                        Device.user_id == member.user_id,
                                        Device.enabled == True,
                                    )
                                ).scalars().all()
                                for dev in member_devices:
                                    await manager.broadcast_to_device(
                                        conversation_id_text,
                                        member.user_id,
                                        dev.device_id,
                                        {
                                            "type": "new_envelope",
                                            "envelope": envelope_wire_payload(envelope),
                                        },
                                    )
                        else:
                            await manager.broadcast_to_device(
                                conversation_id_text,
                                envelope.target_user_id,
                                envelope.target_device_id,
                                {
                                    "type": "new_envelope",
                                    "envelope": envelope_wire_payload(envelope),
                                },
                            )

                    # Send acknowledgement
                    await websocket.send_json({
                        "type": "envelope_ack",
                        "client_message_id": envelope_data.get("client_message_id"),
                        "duplicate": duplicate,
                        "message_id": envelope.id,
                        "server_timestamp": int(envelope.server_timestamp.timestamp() * 1000),
                    })

                elif event_type == "mark_delivered":
                    payload = WSMarkDelivered.model_validate(decoded)
                    with database.session() as session:
                        envelope_service = EnvelopeService(session)
                        envelope_service.mark_delivered(payload.envelope_id, user_id, device_id)

                else:
                    await websocket.send_json(
                        _send_error("invalid_payload", f"Unknown event type: {event_type}")
                    )

            except (json.JSONDecodeError, ValidationError, TypeError, ValueError) as e:
                await websocket.send_json(
                    _send_error("invalid_payload", f"Invalid payload: {str(e)}")
                )
                continue
            except ChatError as exc:
                await websocket.send_json(_send_error(exc.code, exc.detail))
                continue
            except Exception:
                LOGGER.exception("Failed to process WebSocket message")
                await websocket.send_json(
                    _send_error("message_processing_failed", "Message could not be processed")
                )
                continue

    except WebSocketDisconnect:
        LOGGER.info(
            "Device %s disconnected from conversation %s",
            device_participant_id,
            conversation_id_text,
        )
    except Exception:
        LOGGER.exception("E2EE WebSocket session failed")
        try:
            await websocket.close(code=1011, reason="internal_error")
        except Exception:
            LOGGER.debug("WebSocket already closed after an error")
    finally:
        await manager.disconnect(websocket, conversation_id_text)
