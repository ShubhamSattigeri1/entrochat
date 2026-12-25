from datetime import datetime, timezone, timedelta
import hashlib
import secrets
import threading
from typing import Optional, Literal

from sqlalchemy import select, func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from .errors import (
    ContactNotAuthorized,
    ConversationNotFound,
    CrossOrganizationParent,
    DeviceAlreadyRegistered,
    DeviceIdConflict,
    DeviceLimitExceeded,
    DeviceNotFound,
    DeviceTokenInvalid,
    GroupMemberNotFound,
    GroupMembershipNotActive,
    GroupNotFound,
    HierarchyCycle,
    InvalidChatInput,
    InvalidParent,
    InvalidRegistrationId,
    MemberAlreadyExists,
    MemberNotFound,
    MemberRemoved,
    MemberSuspended,
    NotConversationMember,
    NotOrganizationOwner,
    OrganizationAlreadyExists,
    OrganizationNotFound,
    ParticipantNotFound,
    SelfParenting,
    TokenExpired,
    TokenRevoked,
    Unauthenticated,
)
from .models import (
    Conversation,
    ConversationParticipant,
    Device,
    DeviceToken,
    Envelope,
    GroupChangeLog,
    GroupConversation,
    GroupInvitation,
    GroupMember,
    GroupProtocolState,
    Message,
    Organization,
    OrganizationMember,
    Participant,
    PreKey,
)
from .repository import ChatRepository
from .schemas import MAX_MESSAGE_LENGTH


class ParticipantService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ChatRepository(session)

    def create(self, display_name: str, enrollment_secret_hash: Optional[str] = None) -> Participant:
        clean_name = display_name.strip()
        if not clean_name or len(clean_name) > 40:
            raise InvalidChatInput("display_name must contain 1 to 40 characters")
        participant = Participant(
            display_name=clean_name,
            enrollment_secret_hash=enrollment_secret_hash,
        )
        self.session.add(participant)
        self.session.commit()
        self.session.refresh(participant)
        return participant


class DeviceTokenService:
    TTL_MINUTES = 15

    def __init__(self, session: Session) -> None:
        self.session = session

    @staticmethod
    def _hash_token(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def create_token(self, user_id: str, device_id: int) -> tuple[str, DeviceToken]:
        opaque = secrets.token_urlsafe(32)
        token_hash = self._hash_token(opaque)
        expires_at = datetime.now(timezone.utc) + timedelta(minutes=self.TTL_MINUTES)

        db_token = DeviceToken(
            token_hash=token_hash,
            user_id=user_id,
            device_id=device_id,
            issued_at=datetime.now(timezone.utc),
            expires_at=expires_at,
            revoked=False,
        )
        self.session.add(db_token)
        self.session.commit()
        return opaque, db_token

    def verify_token(self, opaque_token: str) -> DeviceToken:
        token_hash = self._hash_token(opaque_token)
        token = self.session.get(DeviceToken, token_hash)

        if not token:
            raise DeviceTokenInvalid("Token not found")

        if token.revoked:
            raise TokenRevoked("Token revoked")

        # Handle timezone-naive datetimes from database
        now = datetime.now(timezone.utc)
        expires_at = token.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)
        if expires_at < now:
            raise TokenExpired("Token expired")

        return token

    def revoke_tokens_for_device(self, user_id: str, device_id: int) -> None:
        tokens = self.session.execute(
            select(DeviceToken).where(
                DeviceToken.user_id == user_id,
                DeviceToken.device_id == device_id,
            )
        ).scalars().all()
        for token in tokens:
            token.revoked = True
        self.session.commit()

    def cleanup_expired(self) -> int:
        now = datetime.now(timezone.utc)
        deleted = self.session.execute(
            DeviceToken.__table__.delete().where(
                DeviceToken.expires_at < now
            )
        )
        self.session.commit()
        return deleted.rowcount


class DeviceService:
    MAX_DEVICES = 5

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ChatRepository(session)

    def register_device(
        self,
        user_id: str,
        device_id: Optional[int],
        device_type: str,
        encrypted_device_name_b64: Optional[str],
    ) -> Device:
        participant = self.repository.get_participant(user_id)
        if not participant:
            raise ParticipantNotFound("Participant does not exist")

        existing_devices = self.session.execute(
            select(Device).where(Device.user_id == user_id)
        ).scalars().all()

        if device_id is not None:
            if device_id < 1 or device_id > self.MAX_DEVICES:
                raise InvalidRegistrationId("device_id must be between 1 and 5")
            
            # Check if device with this ID already exists
            existing_device = next((d for d in existing_devices if d.device_id == device_id), None)
            if existing_device:
                # If it's a placeholder (from migration), update it instead of failing
                is_placeholder = not existing_device.identity_key_b64 or existing_device.identity_key_b64 == ""
                if is_placeholder:
                    # Update the placeholder device with new info
                    existing_device.device_type = device_type
                    existing_device.encrypted_device_name_b64 = encrypted_device_name_b64
                    existing_device.enabled = True
                    self.session.commit()
                    self.session.refresh(existing_device)
                    return existing_device
                else:
                    raise DeviceIdConflict(f"Device ID {device_id} already registered")
            assigned_device_id = device_id
        else:
            used_ids = {d.device_id for d in existing_devices}
            available = [i for i in range(1, self.MAX_DEVICES + 1) if i not in used_ids]
            if not available:
                raise DeviceLimitExceeded(f"Maximum {self.MAX_DEVICES} devices per participant")
            assigned_device_id = available[0]

        if len(existing_devices) >= self.MAX_DEVICES:
            raise DeviceLimitExceeded(f"Maximum {self.MAX_DEVICES} devices per participant")

        device = Device(
            user_id=user_id,
            device_id=assigned_device_id,
            registration_id=1,  # Placeholder (valid per CHECK constraint), will be set by provisionIdentityKey
            identity_key_b64="",  # Placeholder, will be set by provisionIdentityKey
            device_type=device_type,
            encrypted_device_name_b64=encrypted_device_name_b64,
            enabled=True,
        )
        self.session.add(device)
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            raise DeviceAlreadyRegistered("Device registration failed")
        self.session.refresh(device)
        return device

    def remove_device(self, user_id: str, device_id: int) -> None:
        device = self.session.get(Device, (user_id, device_id))
        if not device:
            raise DeviceNotFound("Device not found")
        device.enabled = False
        self.session.commit()

    def get_devices(self, user_id: str) -> list[Device]:
        return self.session.execute(
            select(Device).where(Device.user_id == user_id).order_by(Device.device_id)
        ).scalars().all()

    def get_active_devices(self, user_id: str) -> list[Device]:
        return self.session.execute(
            select(Device).where(Device.user_id == user_id, Device.enabled == True).order_by(Device.device_id)
        ).scalars().all()

    def get_device(self, user_id: str, device_id: int) -> Optional[Device]:
        return self.session.get(Device, (user_id, device_id))

    def validate_device_ownership(self, user_id: str, device_id: int) -> Device:
        device = self.get_device(user_id, device_id)
        if not device:
            raise DeviceNotFound("Device not found")
        if not device.enabled:
            raise DeviceNotFound("Device is disabled")
        return device


class ConversationService:
    _pair_lock = threading.Lock()

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ChatRepository(session)

    def list_available(self, participant_id: str) -> list[Conversation]:
        self._require_participant(participant_id)
        return self.repository.list_conversations_for_participant(participant_id)

    def get(self, conversation_id: str, participant_id: str) -> Conversation:
        self.assert_member(conversation_id, participant_id)
        conversation = self.repository.get_conversation(conversation_id)
        if conversation is None:
            raise ConversationNotFound("Conversation does not exist")
        return conversation

    def get_or_create_between(self, participant_id_a: str, participant_id_b: str) -> Conversation:
        """Find or create a conversation between exactly two participants."""
        self._require_participant(participant_id_a)
        self._require_participant(participant_id_b)
        # Serialize pair creation within the single supported backend process.
        with self._pair_lock:
            return self.repository.get_or_create_conversation_between(participant_id_a, participant_id_b)

    def create(self, participant_id: str, join_token_hash: Optional[str] = None) -> Conversation:
        self._require_participant(participant_id)
        conversation = Conversation(join_token_hash=join_token_hash)
        self.session.add(conversation)
        try:
            self.session.flush()
            self.repository.add_membership(conversation.id, participant_id)
            self.session.commit()
        except Exception:
            self.session.rollback()
            raise
        result = self.repository.get_conversation(conversation.id)
        if result is None:
            raise ConversationNotFound("Conversation could not be loaded after creation")
        return result

    def join(self, conversation_id: str, participant_id: str) -> Conversation:
        self._require_participant(participant_id)
        conversation = self.repository.get_conversation(conversation_id)
        if conversation is None:
            raise ConversationNotFound("Conversation does not exist")
        if not self.repository.is_member(conversation_id, participant_id):
            self.repository.add_membership(conversation_id, participant_id)
            try:
                self.session.commit()
                self.session.expire(conversation, ["memberships"])
            except IntegrityError:
                self.session.rollback()
                if not self.repository.is_member(conversation_id, participant_id):
                    raise
        result = self.repository.get_conversation(conversation_id)
        if result is None:
            raise ConversationNotFound("Conversation no longer exists")
        return result

    def leave(self, conversation_id: str, participant_id: str) -> None:
        if self.repository.get_participant(participant_id) is None:
            raise ParticipantNotFound("Participant does not exist")
        if self.repository.get_conversation(conversation_id) is None:
            raise ConversationNotFound("Conversation does not exist")
        membership = self.repository.get_membership(conversation_id, participant_id)
        if membership is None:
            raise NotConversationMember("Participant is not a member of this conversation")
        self.repository.remove_membership(membership)
        self.session.commit()

    def assert_member(self, conversation_id: str, participant_id: str) -> None:
        if self.repository.get_conversation(conversation_id) is None:
            raise ConversationNotFound("Conversation does not exist")
        self._require_participant(participant_id)
        if not self.repository.is_member(conversation_id, participant_id):
            raise NotConversationMember("Participant is not a member of this conversation")

    def _require_participant(self, participant_id: str) -> Participant:
        participant = self.repository.get_participant(participant_id)
        if participant is None:
            raise ParticipantNotFound("Participant does not exist")
        return participant


class MessageService:
    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ChatRepository(session)

    def create(
        self,
        conversation_id: str,
        sender_id: str,
        client_message_id: str,
        content: str,
    ) -> tuple[Message, bool]:
        ConversationService(self.session).assert_member(conversation_id, sender_id)
        if not content.strip() or len(content) > MAX_MESSAGE_LENGTH:
            raise InvalidChatInput(
                f"message content must contain 1 to {MAX_MESSAGE_LENGTH} characters"
            )
        existing = self.repository.find_message_by_client_id(
            conversation_id,
            sender_id,
            client_message_id,
        )
        if existing is not None:
            return existing, False

        message = Message(
            conversation_id=conversation_id,
            sender_id=sender_id,
            client_message_id=client_message_id,
            content=content,
        )
        self.repository.add_message(message)
        try:
            self.session.commit()
        except IntegrityError:
            self.session.rollback()
            existing = self.repository.find_message_by_client_id(
                conversation_id,
                sender_id,
                client_message_id,
            )
            if existing is None:
                raise
            return existing, False
        self.session.refresh(message)
        return message, True

    def history(
        self,
        conversation_id: str,
        participant_id: str,
        limit: int,
    ) -> list[Message]:
        ConversationService(self.session).assert_member(conversation_id, participant_id)
        return self.repository.history(conversation_id, limit)


class EnvelopeService:
    ENVELOPE_RETENTION_DAYS = 30

    def __init__(self, session: Session) -> None:
        self.session = session
        self.repository = ChatRepository(session)

    def submit_envelope(
        self,
        envelope_data: dict,
        sender_user_id: str,
        sender_device_id: int,
        conversation_id: str,
        group_conversation_id: str | None = None,
    ) -> tuple[Envelope, bool]:
        target_user_id = envelope_data["target_user_id"]
        target_device_id = envelope_data["target_device_id"]
        client_message_id = envelope_data.get("client_message_id")
        message_type = envelope_data["message_type"]

        # Determine conversation type: group conversation takes priority
        # if group_conversation_id is provided; otherwise fall back to
        # conversation_id for direct conversations.
        if group_conversation_id is not None:
            # Group conversation path
            group_conversation = self.session.get(GroupConversation, group_conversation_id)
            if group_conversation is None:
                from .errors import ConversationNotFound
                raise ConversationNotFound("Group conversation does not exist")
            # Check membership in GroupConversation
            sender_member = self.session.execute(
                select(GroupMember).where(
                    GroupMember.group_id == group_conversation_id,
                    GroupMember.user_id == sender_user_id,
                    GroupMember.status == "active",
                )
            ).scalar_one_or_none()
            target_member = self.session.execute(
                select(GroupMember).where(
                    GroupMember.group_id == group_conversation_id,
                    GroupMember.user_id == target_user_id,
                    GroupMember.status == "active",
                )
            ).scalar_one_or_none()
            if sender_member is None:
                from .errors import GroupMemberNotFound
                raise GroupMemberNotFound(
                    f"Sender {sender_user_id} is not an active member of group {group_conversation_id}"
                )
            if target_member is None:
                from .errors import GroupMemberNotFound
                raise GroupMemberNotFound(
                    f"Target {target_user_id} is not an active member of group {group_conversation_id}"
                )
            # Use group_conversation_id as the conversation_id for the Envelope
            insert_conversation_id = group_conversation_id
        else:
            # Direct conversation path (backward compatible)
            conversation = self.session.get(Conversation, conversation_id)
            if conversation is None:
                raise ConversationNotFound("Conversation does not exist")
            conversation_service = ConversationService(self.session)
            conversation_service.assert_member(conversation_id, sender_user_id)
            conversation_service.assert_member(conversation_id, target_user_id)
            insert_conversation_id = conversation_id

        DeviceService(self.session).validate_device_ownership(sender_user_id, sender_device_id)

        # Idempotency belongs to one sender device, not a global client ID.
        if client_message_id:
            existing = self.session.execute(
                select(Envelope).where(
                    Envelope.conversation_id == conversation_id,
                    Envelope.sender_user_id == sender_user_id,
                    Envelope.sender_device_id == sender_device_id,
                    Envelope.client_message_id == client_message_id,
                )
            ).scalar_one_or_none()
            if existing:
                return existing, True

        # Validate recipient device
        recipient_device = self.session.get(Device, (target_user_id, target_device_id))
        if not recipient_device:
            from .errors import RecipientNotFound
            raise RecipientNotFound("Recipient device not found")
        if not recipient_device.enabled:
            from .errors import RecipientDeviceDisabled
            raise RecipientDeviceDisabled("Recipient device is disabled")

        # STALE_DEVICE check
        recipient_registration_id = envelope_data.get("recipient_registration_id")
        if recipient_registration_id is not None:
            if recipient_device.registration_id != recipient_registration_id:
                from .errors import StaleDevice
                raise StaleDevice(
                    f"Recipient registration ID mismatch: expected {recipient_device.registration_id}, received {recipient_registration_id}"
                )

        # Device-set comparison
        declared_device_ids = envelope_data.get("declared_device_ids")
        if declared_device_ids:
            active_devices = self.session.execute(
                select(Device.device_id).where(
                    Device.user_id == sender_user_id,
                    Device.enabled == True,
                )
            ).scalars().all()
            declared_sorted = sorted(declared_device_ids)
            active_sorted = sorted(active_devices)
            if declared_sorted != active_sorted:
                from .errors import DeviceSetMismatch
                raise DeviceSetMismatch(
                    f"Device set mismatch: declared {declared_sorted}, actual {active_sorted}"
                )

        expires_at = datetime.now(timezone.utc) + timedelta(days=self.ENVELOPE_RETENTION_DAYS)
        server_timestamp = datetime.now(timezone.utc)

        import json
        envelope_data = {**envelope_data, "conversation_id": conversation_id}
        declared_device_ids = envelope_data.get("declared_device_ids")
        envelope = Envelope(
            conversation_id=conversation_id,
            sender_user_id=sender_user_id,
            sender_device_id=sender_device_id,
            target_user_id=target_user_id,
            target_device_id=target_device_id,
            payload=envelope_data,
            status="pending",
            delivery_class=envelope_data.get("delivery_class", "user-visible"),
            content_kind=envelope_data.get("content_kind"),
            message_type=message_type,
            client_message_id=client_message_id,
            declared_device_ids=(
                json.dumps(declared_device_ids) if declared_device_ids is not None else None
            ),
            recipient_registration_id=recipient_registration_id,
            created_at=server_timestamp,
            server_timestamp=server_timestamp,
            expires_at=expires_at,
        )
        self.session.add(envelope)
        self.session.commit()
        self.session.refresh(envelope)
        return envelope, False

    def mark_delivered(self, envelope_id: str, target_user_id: str, target_device_id: int) -> bool:
        envelope = self.session.get(Envelope, envelope_id)
        if not envelope:
            return False
        if envelope.target_user_id != target_user_id or envelope.target_device_id != target_device_id:
            from .errors import Unauthenticated
            raise Unauthenticated("Only the target device may acknowledge this envelope")
        if envelope.status != "acknowledged":
            envelope.status = "acknowledged"
            envelope.acknowledged_at = datetime.now(timezone.utc)
            self.session.commit()
        return True

    def pull_envelopes(
        self,
        target_user_id: str,
        target_device_id: int,
        since: datetime,
        limit: int = 100,
    ) -> list[Envelope]:
        return self.session.execute(
            select(Envelope).where(
                Envelope.target_user_id == target_user_id,
                Envelope.target_device_id == target_device_id,
                Envelope.created_at > since,
                Envelope.status.in_(["pending", "delivered"]),
            ).order_by(Envelope.created_at).limit(limit)
        ).scalars().all()

    def get_envelope(self, envelope_id: str) -> Optional[Envelope]:
        return self.session.get(Envelope, envelope_id)


class PreKeyService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def upload_prekeys(
        self,
        user_id: str,
        device_id: int,
        keys: list[dict],
    ) -> int:
        import logging
        logging.getLogger("entrochat.messaging").info(f"Upload prekeys called with {len(keys)} keys")
        device = self.session.get(Device, (user_id, device_id))
        if not device:
            from .errors import DeviceNotFound
            raise DeviceNotFound("Device not found")

        uploaded = 0
        for key_data in keys:
            key_type = key_data["type"]
            key_id = key_data["key_id"]
            public_key_b64 = key_data["public_key"]
            signature_b64 = key_data.get("signature")

            logging.getLogger("entrochat.messaging").info(f"Processing prekey: type={key_type}, key_id={key_id}, has_sig={bool(signature_b64)}, pub_len={len(public_key_b64) if public_key_b64 else 0}")

            if key_type not in ("ecPreKey", "ecSignedPreKey", "kemOneTimePreKey", "kemLastResortPreKey"):
                logging.getLogger("entrochat.messaging").error(f"Invalid prekey type: {key_type}")
                from .errors import InvalidPreKeyType
                raise InvalidPreKeyType(f"Invalid prekey type: {key_type}")

            if key_type in ("ecSignedPreKey", "kemLastResortPreKey") and not signature_b64:
                logging.getLogger("entrochat.messaging").error(f"Signature required for {key_type} but not provided")
                from .errors import InvalidPreKeySignature
                raise InvalidPreKeySignature(f"Signature required for {key_type}")

            # kemOneTimePreKey also requires signature
            if key_type == "kemOneTimePreKey" and not signature_b64:
                logging.getLogger("entrochat.messaging").error(f"Signature required for {key_type} but not provided")
                from .errors import InvalidPreKeySignature
                raise InvalidPreKeySignature(f"Signature required for {key_type}")

            if not public_key_b64 or len(public_key_b64) < 10:
                logging.getLogger("entrochat.messaging").error(f"Invalid public key for {key_type}: too short or missing, len={len(public_key_b64) if public_key_b64 else 0}")
                from .errors import InvalidPreKeySignature
                raise InvalidPreKeySignature(f"Invalid public key for {key_type}: too short or missing")

            if key_type in ("ecSignedPreKey", "kemLastResortPreKey", "kemOneTimePreKey") and (not signature_b64 or len(signature_b64) < 10):
                logging.getLogger("entrochat.messaging").error(f"Signature too short or missing for {key_type}: len={len(signature_b64) if signature_b64 else 0}")
                from .errors import InvalidPreKeySignature
                raise InvalidPreKeySignature(f"Signature too short or missing for {key_type}")

            # Check if prekey already exists (idempotent upload)
            logging.getLogger("entrochat.messaging").info(f"Checking for existing prekey: {key_type}:{key_id}")
            existing = self.session.execute(
                select(PreKey).where(
                    PreKey.user_id == user_id,
                    PreKey.device_id == device_id,
                    PreKey.key_type == key_type,
                    PreKey.key_id == key_id,
                )
            ).scalar_one_or_none()
            
            if existing:
                logging.getLogger("entrochat.messaging").info(f"Prekey {key_type}:{key_id} already exists, skipping")
                # Prekey already exists, skip it (idempotent)
                continue

            expires_at = datetime.now(timezone.utc) + timedelta(days=30)

            prekey = PreKey(
                user_id=user_id,
                device_id=device_id,
                key_type=key_type,
                key_id=key_id,
                public_key_b64=public_key_b64,
                signature_b64=signature_b64,
                created_at=datetime.now(timezone.utc),
                expires_at=expires_at,
                consumed=False,
            )
            self.session.add(prekey)
            uploaded += 1

        self.session.commit()
        return uploaded

    def fetch_prekey_bundle(
        self,
        user_id: str,
        device_id: int,
        fetcher_user_id: Optional[str] = None,
    ) -> Optional[dict]:
        device = self.session.get(Device, (user_id, device_id))
        if not device or not device.enabled or not device.identity_key_b64:
            return None

        # Lock and deterministically consume the oldest unexpired one-time keys.
        now = datetime.now(timezone.utc)
        prekeys = self.session.execute(
            select(PreKey)
            .where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id,
                PreKey.expires_at > now,
            )
            .order_by(PreKey.key_type, PreKey.key_id)
            .with_for_update()
        ).scalars().all()

        # Find and consume one EC one-time prekey
        ec_one_time = next(
            (pk for pk in prekeys if pk.key_type == "ecPreKey" and not pk.consumed),
            None,
        )
        if ec_one_time:
            ec_one_time.consumed = True
            ec_one_time.consumed_at = datetime.now(timezone.utc)
            ec_one_time.consumed_by_fetcher_id = fetcher_user_id

        # Find and consume one KEM one-time prekey
        kem_one_time = next(
            (pk for pk in prekeys if pk.key_type == "kemOneTimePreKey" and not pk.consumed),
            None,
        )
        if kem_one_time:
            kem_one_time.consumed = True
            kem_one_time.consumed_at = datetime.now(timezone.utc)
            kem_one_time.consumed_by_fetcher_id = fetcher_user_id

        # Get signed prekey (not consumed)
        ec_signed = next(
            (pk for pk in prekeys if pk.key_type == "ecSignedPreKey"),
            None,
        )

        # Get KEM last-resort prekey (not consumed)
        kem_last_resort = next(
            (pk for pk in prekeys if pk.key_type == "kemLastResortPreKey"),
            None,
        )

        if not ec_signed or not kem_last_resort:
            # Never consume one-time keys when a usable bundle cannot be built.
            self.session.rollback()
            return None

        self.session.commit()

        return {
            "registration_id": device.registration_id,
            "device_id": device.device_id,
            "identity": {
                "version": 1,
                "x25519_public_key": "",
                "ed25519_public_key": "",
            },
            "ec_signed_pre_key": (
                {
                    "key_id": ec_signed.key_id,
                    "public_key": ec_signed.public_key_b64,
                    "signature": ec_signed.signature_b64,
                }
                if ec_signed
                else None
            ),
            "one_time_pre_keys": (
                [{"key_id": ec_one_time.key_id, "public_key": ec_one_time.public_key_b64}]
                if ec_one_time
                else []
            ),
            "kem_one_time_pre_key": (
                {
                    "key_id": kem_one_time.key_id,
                    "public_key": kem_one_time.public_key_b64,
                    "signature": kem_one_time.signature_b64,
                }
                if kem_one_time
                else None
            ),
            "kem_last_resort_pre_key": (
                {
                    "key_id": kem_last_resort.key_id,
                    "public_key": kem_last_resort.public_key_b64,
                    "signature": kem_last_resort.signature_b64,
                }
                if kem_last_resort
                else None
            ),
        }

    def get_prekey_count(
        self,
        user_id: str,
        device_id: int,
        key_type: Literal["ec", "kem"],
    ) -> int:
        type_prefix = "ecPreKey" if key_type == "ec" else "kemOneTimePreKey"
        return self.session.execute(
            select(func.count(PreKey.key_id)).where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id,
                PreKey.key_type == type_prefix,
                PreKey.consumed == False,
                PreKey.expires_at > datetime.now(timezone.utc),
            )
        ).scalar() or 0

    def get_prekey_inventory(
        self,
        user_id: str,
        device_id: int,
    ) -> dict:
        prekeys = self.session.execute(
            select(PreKey).where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id,
                PreKey.expires_at > datetime.now(timezone.utc),
            )
        ).scalars().all()

        ec_signed = next((pk for pk in prekeys if pk.key_type == "ecSignedPreKey"), None)
        kem_last_resort = next((pk for pk in prekeys if pk.key_type == "kemLastResortPreKey"), None)
        ec_one_time_count = sum(1 for pk in prekeys if pk.key_type == "ecPreKey" and not pk.consumed)
        kem_one_time_count = sum(1 for pk in prekeys if pk.key_type == "kemOneTimePreKey" and not pk.consumed)

        return {
            "ec_signed_pre_key": (
                {
                    "key_id": ec_signed.key_id,
                    "created_at": ec_signed.created_at.isoformat(),
                    "expires_at": ec_signed.expires_at.isoformat(),
                    "public_key": ec_signed.public_key_b64,
                }
                if ec_signed
                else None
            ),
            "kem_last_resort_pre_key": (
                {
                    "key_id": kem_last_resort.key_id,
                    "created_at": kem_last_resort.created_at.isoformat(),
                    "expires_at": kem_last_resort.expires_at.isoformat(),
                    "public_key": kem_last_resort.public_key_b64,
                }
                if kem_last_resort
                else None
            ),
            "ec_one_time_pre_key_count": ec_one_time_count,
            "kem_one_time_pre_key_count": kem_one_time_count,
        }

    def clear_stale_kem_prekeys(self, user_id: str, device_id: int) -> int:
        prekeys = self.session.execute(
            select(PreKey).where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id,
                PreKey.key_type == "kemOneTimePreKey",
                PreKey.consumed == True,
            )
        ).scalars().all()

        count = len(prekeys)
        for pk in prekeys:
            self.session.delete(pk)
        self.session.commit()
        return count


class IdentityService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def provision_identity_key(
        self,
        user_id: str,
        device_id: int,
        identity: dict,
        registration_id: int,
    ) -> bool:
        if not (1 <= registration_id <= 16383):
            raise InvalidRegistrationId("registration_id must be between 1 and 16383")

        device = self.session.get(Device, (user_id, device_id))
        if not device:
            from .errors import DeviceNotFound
            raise DeviceNotFound("Device not found")

        import json
        canonical_identity = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        # Check identity tuple
        existing_identity = device.identity_key_b64
        if existing_identity and existing_identity != "":
            if existing_identity != canonical_identity:
                from .errors import IdentityTupleMismatch
                raise IdentityTupleMismatch("Identity tuple mismatch for existing device")

        device.identity_key_b64 = canonical_identity
        device.registration_id = registration_id
        device.updated_at = datetime.now(timezone.utc)
        self.session.commit()
        return True

    def rotate_identity_key(
        self,
        user_id: str,
        device_id: int,
        identity: dict,
        registration_id: int,
        expected_current_commitment: str,
    ) -> bool:
        if not (1 <= registration_id <= 16383):
            raise InvalidRegistrationId("registration_id must be between 1 and 16383")

        device = self.session.get(Device, (user_id, device_id))
        if not device:
            from .errors import DeviceNotFound
            raise DeviceNotFound("Device not found")

        import json
        # Verify commitment
        current_commitment = hashlib.sha256(device.identity_key_b64.encode()).hexdigest()
        if current_commitment != expected_current_commitment:
            from .errors import IdentityRotationFailed
            raise IdentityRotationFailed("Identity rotation failed: commitment mismatch")

        device.identity_key_b64 = json.dumps(identity, sort_keys=True, separators=(",", ":"))
        device.registration_id = registration_id
        device.updated_at = datetime.now(timezone.utc)

        # Invalidate all prekeys on identity rotation
        self.session.execute(
            PreKey.__table__.delete().where(
                PreKey.user_id == user_id,
                PreKey.device_id == device_id,
            )
        )
        self.session.commit()
        return True

    def get_identity_key(self, user_id: str) -> Optional[dict]:
        device = self.session.execute(
            select(Device).where(Device.user_id == user_id, Device.device_id == 1, Device.enabled == True)
        ).scalar_one_or_none()
        if not device or not device.identity_key_b64:
            return None
        # Parse the stored composite identity (stored as JSON string)
        import json
        try:
            return json.loads(device.identity_key_b64)
        except Exception:
            # Fallback for legacy format or corruption
            return {"version": 1, "x25519_public_key": "", "ed25519_public_key": ""}


def envelope_wire_payload(envelope: Envelope) -> dict:
    """Serialize only routing metadata and opaque ciphertext for WebSocket delivery."""
    return {
        "id": envelope.id,
        "conversation_id": envelope.conversation_id,
        "server_timestamp": int(envelope.server_timestamp.timestamp() * 1000),
        "target_user_id": envelope.target_user_id,
        "target_device_id": envelope.target_device_id,
        "sender_user_id": envelope.sender_user_id,
        "sender_device_id": envelope.sender_device_id,
        "ciphertext": envelope.payload.get("ciphertext"),
        "message_type": envelope.message_type,
        "delivery_class": envelope.delivery_class,
        "content_kind": envelope.content_kind,
        "timestamp": envelope.payload.get("timestamp"),
        "client_message_id": envelope.client_message_id,
        "recipient_registration_id": envelope.recipient_registration_id,
        "declared_device_ids": envelope.payload.get("declared_device_ids"),
        "operation_epoch_milliseconds": envelope.payload.get("operation_epoch_milliseconds"),
        "content_hint": envelope.payload.get("content_hint"),
    }


def message_payload(message: Message) -> dict:
    return {
        "id": message.id,
        "conversation_id": message.conversation_id,
        "sender_id": message.sender_id,
        "sender_display_name": message.sender.display_name,
        "client_message_id": message.client_message_id,
        "content": message.content,
        "created_at": _utc_isoformat(message.created_at),
    }


def conversation_payload(conversation: Conversation) -> dict:
    return {
        "id": conversation.id,
        "created_at": _utc_isoformat(conversation.created_at),
        "participants": [
            {
                "id": membership.participant.id,
                "display_name": membership.participant.display_name,
            }
            for membership in conversation.memberships
        ],
    }


def participant_payload(participant: Participant) -> dict:
    return {
        "id": participant.id,
        "display_name": participant.display_name,
        "created_at": _utc_isoformat(participant.created_at),
    }


def device_payload(device: Device) -> dict:
    return {
        "device_id": device.device_id,
        "device_type": device.device_type,
        "registered": device.identity_key_b64 != "",
        "linked": device.device_id != 1,
        "enabled": device.enabled,
        "created_at": _utc_isoformat(device.created_at),
        "registration_id": device.registration_id,
    }


def _utc_isoformat(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


# =============================================================================
# Organization and Hierarchy Services (Phase 2+)
# =============================================================================


class OrganizationService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_organization(
        self,
        name: str,
        owner_user_id: str,
    ) -> Organization:
        """Create a new organization with the given owner as root boss."""
        existing = self.session.execute(
            select(Organization).where(Organization.name == name)
        ).scalar_one_or_none()
        if existing:
            raise OrganizationAlreadyExists(f"Organization '{name}' already exists")

        owner = self.session.get(Participant, owner_user_id)
        if owner is None:
            raise ParticipantNotFound("Owner participant does not exist")

        organization = Organization(
            name=name,
            owner_user_id=owner_user_id,
            status="active",
        )
        self.session.add(organization)
        self.session.flush()

        # Create root membership for the boss (no parent)
        root_member = OrganizationMember(
            organization_id=organization.id,
            user_id=owner_user_id,
            parent_member_id=None,
            status="active",
        )
        self.session.add(root_member)
        self.session.commit()
        self.session.refresh(organization)
        return organization

    def get_organization(self, organization_id: str) -> Organization | None:
        return self.session.get(Organization, organization_id)

    def get_organization_by_owner(self, owner_user_id: str) -> Organization | None:
        return self.session.execute(
            select(Organization).where(Organization.owner_user_id == owner_user_id)
        ).scalar_one_or_none()

    def list_organizations(self) -> list[Organization]:
        return list(
            self.session.execute(select(Organization)).scalars().all()
        )

    def add_member(
        self,
        organization_id: str,
        user_id: str,
        parent_user_id: str | None,
    ) -> OrganizationMember:
        """Add a user as a member of the organization.

        Boss-only operation. Creates the OrganizationMember record; parent
        assignment is validated by HierarchyService.validate_parent.
        """
        org = self.session.get(Organization, organization_id)
        if org is None:
            raise OrganizationNotFound(f"Organization {organization_id} not found")

        user = self.session.get(Participant, user_id)
        if user is None:
            raise ParticipantNotFound(f"Participant {user_id} does not exist")

        # Check for duplicate membership
        existing = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        ).scalar_one_or_none()
        if existing:
            raise MemberAlreadyExists(
                f"User {user_id} is already a member of organization {organization_id}"
            )

        # Validate parent assignment (child does not exist yet as a member)
        hierarchy = HierarchyService(self.session)
        hierarchy.validate_parent(
            organization_id, user_id, parent_user_id, child_must_exist=False
        )

        parent_member_id = None
        if parent_user_id is not None:
            parent_member = self._get_member_for_add(organization_id, parent_user_id)
            parent_member_id = parent_member.id

        member = OrganizationMember(
            organization_id=organization_id,
            user_id=user_id,
            parent_member_id=parent_member_id,
            status="active",
        )
        self.session.add(member)
        self.session.commit()
        self.session.refresh(member)
        return member

    def _get_member_for_add(
        self, organization_id: str, user_id: str
    ) -> OrganizationMember:
        member = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        ).scalar_one_or_none()
        if member is None:
            raise MemberNotFound(f"Parent member {user_id} not found in organization")
        return member


class HierarchyService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def _get_member(
        self, organization_id: str, user_id: str
    ) -> OrganizationMember | None:
        return self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == user_id,
            )
        ).scalar_one_or_none()

    def _get_member_by_id(self, member_id: str) -> OrganizationMember | None:
        return self.session.get(OrganizationMember, member_id)

    def is_ancestor_of(
        self,
        organization_id: str,
        ancestor_user_id: str,
        descendant_user_id: str,
    ) -> bool:
        """Return True if ancestor_user_id is an ancestor of descendant_user_id.

        Traverses parent links from descendant up to the root. Detects cycles
        and returns False if a cycle is encountered.
        """
        if ancestor_user_id == descendant_user_id:
            return False

        visited: set[str] = set()
        current_user_id = descendant_user_id
        max_depth = 1000  # Prevent infinite traversal on malformed data

        for _ in range(max_depth):
            if current_user_id in visited:
                return False  # Cycle detected
            visited.add(current_user_id)

            member = self._get_member(organization_id, current_user_id)
            if member is None:
                return False

            if member.parent_member_id is None:
                return False  # Reached root without finding ancestor

            parent = self._get_member_by_id(member.parent_member_id)
            if parent is None:
                return False  # Malformed: parent membership missing

            if parent.user_id == ancestor_user_id:
                return True

            current_user_id = parent.user_id

        return False  # Exceeded max depth

    def validate_parent(
        self,
        organization_id: str,
        child_user_id: str,
        parent_user_id: str | None,
        child_must_exist: bool = True,
    ) -> None:
        """Validate a proposed parent assignment.

        Raises the appropriate error if the assignment is invalid.
        When child_must_exist is False (used for add_member), the child
        need not already be an organization member.
        """
        if parent_user_id is None:
            return

        if parent_user_id == child_user_id:
            raise SelfParenting("A member cannot be their own parent")

        if child_must_exist:
            child_member = self._get_member(organization_id, child_user_id)
            if child_member is None:
                raise MemberNotFound(f"Child member {child_user_id} not found in organization")
            if child_member.status not in ("active", "suspended"):
                raise MemberRemoved(f"Child member {child_user_id} is not in a valid status")

        parent_member = self._get_member(organization_id, parent_user_id)
        if parent_member is None:
            # Parent may exist as a participant but in a different organization,
            # or may not exist at all. Check which case it is.
            parent_exists = self.session.get(Participant, parent_user_id) is not None
            if parent_exists:
                raise CrossOrganizationParent(
                    f"Parent member {parent_user_id} is not in the same organization"
                )
            raise MemberNotFound(f"Parent member {parent_user_id} not found")

        if parent_member.status != "active":
            raise MemberSuspended(f"Parent member {parent_user_id} is not active")

        # Check for cycles: assigning parent to child would create a cycle
        # if parent is a descendant of child (or child itself).
        if self.is_ancestor_of(organization_id, child_user_id, parent_user_id):
            raise HierarchyCycle(
                f"Assigning {parent_user_id} as parent of {child_user_id} would create a cycle"
            )

    def assign_parent(
        self,
        organization_id: str,
        child_user_id: str,
        parent_user_id: str | None,
    ) -> OrganizationMember:
        """Assign or change a member's parent. Boss-only operation."""
        self.validate_parent(organization_id, child_user_id, parent_user_id)

        member = self._get_member(organization_id, child_user_id)
        if member is None:
            raise MemberNotFound(f"Member {child_user_id} not found in organization")

        member.parent_member_id = None
        if parent_user_id is not None:
            parent_member = self._get_member(organization_id, parent_user_id)
            member.parent_member_id = parent_member.id

        self.session.commit()
        self.session.refresh(member)
        return member

    def suspend_member(
        self,
        organization_id: str,
        user_id: str,
    ) -> OrganizationMember:
        """Suspend a member. Boss-only operation."""
        member = self._get_member(organization_id, user_id)
        if member is None:
            raise MemberNotFound(f"Member {user_id} not found in organization")

        if user_id == self._get_root_user_id(organization_id):
            raise Unauthenticated("Cannot suspend the root boss")

        member.status = "suspended"
        self.session.commit()
        self.session.refresh(member)
        return member

    def reactivate_member(
        self,
        organization_id: str,
        user_id: str,
    ) -> OrganizationMember:
        """Reactivate a suspended member. Boss-only operation."""
        member = self._get_member(organization_id, user_id)
        if member is None:
            raise MemberNotFound(f"Member {user_id} not found in organization")

        member.status = "active"
        self.session.commit()
        self.session.refresh(member)
        return member

    def remove_member(
        self,
        organization_id: str,
        user_id: str,
    ) -> None:
        """Remove a member. Boss-only operation.

        Prevents removal if the member has active children (would orphan them).
        """
        member = self._get_member(organization_id, user_id)
        if member is None:
            raise MemberNotFound(f"Member {user_id} not found in organization")

        if user_id == self._get_root_user_id(organization_id):
            raise Unauthenticated("Cannot remove the root boss")

        # Check for children - removing would orphan them
        children = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.parent_member_id == member.id,
                OrganizationMember.status == "active",
            )
        ).scalars().all()
        if children:
            raise Unauthenticated(
                "Cannot remove a member with active children. Reassign children first."
            )

        member.status = "removed"
        self.session.commit()

    def _get_root_user_id(self, organization_id: str) -> str:
        root = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.parent_member_id.is_(None),
                OrganizationMember.status == "active",
            )
        ).scalar_one_or_none()
        if root is None:
            raise OrganizationNotFound(f"Organization {organization_id} has no root member")
        return root.user_id

    def get_organization_tree(
        self,
        organization_id: str,
    ) -> dict:
        """Return the full organization hierarchy as a nested dict."""
        org = self.session.get(Organization, organization_id)
        if org is None:
            raise OrganizationNotFound(f"Organization {organization_id} not found")

        root_member = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.parent_member_id.is_(None),
            )
        ).scalar_one_or_none()
        if root_member is None:
            raise OrganizationNotFound(f"Organization {organization_id} has no root member")

        # Load all members
        members = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id
            )
        ).scalars().all()

        member_map: dict[str, OrganizationMember] = {m.id: m for m in members}
        children_map: dict[str, list[OrganizationMember]] = {}
        for m in members:
            if m.parent_member_id is not None:
                children_map.setdefault(m.parent_member_id, []).append(m)

        def build_node(member: OrganizationMember) -> dict:
            return {
                "member_id": member.id,
                "user_id": member.user_id,
                "status": member.status,
                "parent_member_id": member.parent_member_id,
                "children": [
                    build_node(member_map[child.id]) for child in children_map.get(member.id, [])
                ],
            }

        return {
            "organization_id": org.id,
            "organization_name": org.name,
            "root_user_id": root_member.user_id,
            "tree": build_node(root_member),
        }

    def list_members(
        self,
        organization_id: str,
    ) -> list[OrganizationMember]:
        return list(
            self.session.execute(
                select(OrganizationMember).where(
                    OrganizationMember.organization_id == organization_id
                ).order_by(OrganizationMember.created_at)
            ).scalars().all()
        )


class ContactAuthorizationService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def can_contact(
        self,
        actor_user_id: str,
        target_user_id: str,
    ) -> bool:
        """Return True if actor can initiate contact with target.

        Strict ancestor-descendant rule applies only when both users belong
        to the same organization. Users not in any organization can contact
        each other (backward compatibility). Siblings, separate branches, and
        unrelated organization members are denied.
        """
        if actor_user_id == target_user_id:
            return False

        # Find the organization for the actor
        actor_member = self.session.execute(
            select(OrganizationMember).where(OrganizationMember.user_id == actor_user_id)
        ).scalar_one_or_none()

        # If actor is not in any organization, allow contact (backward compat)
        if actor_member is None:
            return True

        # Target must be in the same organization
        target_member = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.user_id == target_user_id,
                OrganizationMember.organization_id == actor_member.organization_id,
            )
        ).scalar_one_or_none()

        # If target is not in any organization, or in a different organization,
        # allow contact (backward compatibility for cross-org / non-org users)
        if target_member is None:
            return True

        # Both must be active
        if actor_member.status != "active" or target_member.status != "active":
            return False

        # One must be an ancestor of the other
        hierarchy = HierarchyService(self.session)
        if hierarchy.is_ancestor_of(actor_member.organization_id, actor_user_id, target_user_id):
            return True
        if hierarchy.is_ancestor_of(actor_member.organization_id, target_user_id, actor_user_id):
            return True

        return False

    def require_can_contact(
        self,
        actor_user_id: str,
        target_user_id: str,
    ) -> None:
        """Raise ContactNotAuthorized if actor cannot contact target."""
        if not self.can_contact(actor_user_id, target_user_id):
            raise ContactNotAuthorized(
                f"User {actor_user_id} is not authorized to contact user {target_user_id}"
            )


class GroupConversationService:
    def __init__(self, session: Session) -> None:
        self.session = session

    def create_group(
        self,
        organization_id: str,
        name: str,
        created_by: str,
    ) -> GroupConversation:
        """Create a group conversation."""
        org = self.session.get(Organization, organization_id)
        if org is None:
            raise OrganizationNotFound(f"Organization {organization_id} not found")

        # Verify creator is an active member
        creator_member = self.session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == created_by,
                OrganizationMember.status == "active",
            )
        ).scalar_one_or_none()
        if creator_member is None:
            raise MemberNotFound(f"Creator {created_by} is not an active member of organization {organization_id}")

        group = GroupConversation(
            organization_id=organization_id,
            name=name,
            created_by=created_by,
            crypto_protocol="signal-sdk-v15",
            membership_version=1,
            status="active",
        )
        self.session.add(group)
        self.session.flush()

        # Add creator as first member
        creator_group_member = GroupMember(
            group_id=group.id,
            user_id=created_by,
            membership_role="creator",
            status="active",
        )
        self.session.add(creator_group_member)
        self.session.commit()
        self.session.refresh(group)
        return group

    def get_group(self, group_id: str) -> GroupConversation | None:
        return self.session.get(GroupConversation, group_id)

    def list_groups_for_organization(
        self,
        organization_id: str,
    ) -> list[GroupConversation]:
        return list(
            self.session.execute(
                select(GroupConversation).where(
                    GroupConversation.organization_id == organization_id,
                    GroupConversation.status == "active",
                )
            ).scalars().all()
        )

    def validate_group_membership_policy(
        self,
        organization_id: str,
        user_ids: list[str],
    ) -> None:
        """Validate that every pair of users satisfies the ancestor-descendant rule.

        All members of a group must be pairwise contactable: for every pair
        (u1, u2), one must be an ancestor of the other in the organization.
        """
        if not user_ids:
            return

        # All users must be in the same organization and active
        members = {}
        for user_id in user_ids:
            member = self.session.execute(
                select(OrganizationMember).where(
                    OrganizationMember.user_id == user_id,
                    OrganizationMember.organization_id == organization_id,
                    OrganizationMember.status == "active",
                )
            ).scalar_one_or_none()
            if member is None:
                raise MemberNotFound(
                    f"User {user_id} is not an active member of organization {organization_id}"
                )
            members[user_id] = member

        # Pairwise ancestor-descendant check
        hierarchy = HierarchyService(self.session)
        for i, u1 in enumerate(user_ids):
            for u2 in user_ids[i + 1:]:
                if not (
                    hierarchy.is_ancestor_of(organization_id, u1, u2)
                    or hierarchy.is_ancestor_of(organization_id, u2, u1)
                ):
                    raise ContactNotAuthorized(
                        f"Users {u1} and {u2} are not in an ancestor-descendant relationship; "
                        "they cannot be in the same group"
                    )

    def add_members(
        self,
        group_id: str,
        organization_id: str,
        user_ids: list[str],
    ) -> list[GroupMember]:
        """Add members to a group, validating the hierarchy policy."""
        group = self.session.get(GroupConversation, group_id)
        if group is None or group.organization_id != organization_id:
            raise GroupNotFound(f"Group {group_id} not found in organization {organization_id}")

        if group.status != "active":
            raise GroupNotFound(f"Group {group_id} is not active")

        # Validate hierarchy policy for the new combined membership set
        existing_members = self.session.execute(
            select(GroupMember.user_id).where(
                GroupMember.group_id == group_id,
                GroupMember.status == "active",
            )
        ).scalars().all()

        all_user_ids = list(existing_members) + user_ids
        self.validate_group_membership_policy(organization_id, all_user_ids)

        added: list[GroupMember] = []
        for user_id in user_ids:
            existing = self.session.execute(
                select(GroupMember).where(
                    GroupMember.group_id == group_id,
                    GroupMember.user_id == user_id,
                )
            ).scalar_one_or_none()
            if existing:
                if existing.status == "active":
                    raise MemberAlreadyExists(f"User {user_id} is already a member of group {group_id}")
                # Reactivate removed member
                existing.status = "active"
                existing.removed_at = None
                self.session.add(existing)
                added.append(existing)
            else:
                new_member = GroupMember(
                    group_id=group_id,
                    user_id=user_id,
                    membership_role="member",
                    status="active",
                )
                self.session.add(new_member)
                added.append(new_member)

        group.membership_version += 1
        self.session.commit()
        for member in added:
            self.session.refresh(member)
        return added

    def remove_member(
        self,
        group_id: str,
        organization_id: str,
        user_id: str,
    ) -> None:
        """Remove a member from a group. Increments membership version."""
        group = self.session.get(GroupConversation, group_id)
        if group is None or group.organization_id != organization_id:
            raise GroupNotFound(f"Group {group_id} not found in organization {organization_id}")

        member = self.session.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
            )
        ).scalar_one_or_none()
        if member is None:
            raise GroupMemberNotFound(f"User {user_id} is not a member of group {group_id}")

        member.status = "removed"
        member.removed_at = datetime.now(timezone.utc)
        group.membership_version += 1
        self.session.commit()


class GroupService:
    """Backend service for group E2EE protocol state management.

    Stores and retrieves encrypted group protocol state blobs, change log
    entries, and invitations. Never decrypts group content; clients own the
    group keys.
    """

    def __init__(self, session: Session) -> None:
        self.session = session

    # ------------------------------------------------------------------
    # Protocol state storage
    # ------------------------------------------------------------------

    def store_protocol_state(
        self,
        group_id: str,
        version: int,
        encrypted_state: str,  # base64
        baseline_signature: str | None = None,  # base64
    ) -> GroupProtocolState:
        """Store a group protocol state snapshot."""
        group = self.session.get(GroupConversation, group_id)
        if group is None:
            raise GroupNotFound(f"Group {group_id} not found")

        # Replace any existing state at this version
        existing = self.session.execute(
            select(GroupProtocolState).where(
                GroupProtocolState.group_id == group_id,
                GroupProtocolState.version == version,
            )
        ).scalar_one_or_none()
        if existing:
            existing.encrypted_state = encrypted_state
            existing.baseline_signature = baseline_signature
            self.session.commit()
            self.session.refresh(existing)
            return existing

        state = GroupProtocolState(
            group_id=group_id,
            version=version,
            encrypted_state=encrypted_state,
            baseline_signature=baseline_signature,
        )
        self.session.add(state)
        self.session.commit()
        self.session.refresh(state)
        return state

    def get_protocol_state(
        self,
        group_id: str,
        version: int | None = None,
    ) -> GroupProtocolState | None:
        """Get group protocol state at a specific version, or latest if None."""
        if version is not None:
            return self.session.execute(
                select(GroupProtocolState).where(
                    GroupProtocolState.group_id == group_id,
                    GroupProtocolState.version == version,
                )
            ).scalar_one_or_none()

        return self.session.execute(
            select(GroupProtocolState)
            .where(GroupProtocolState.group_id == group_id)
            .order_by(GroupProtocolState.version.desc())
            .limit(1)
        ).scalar_one_or_none()

    # ------------------------------------------------------------------
    # Change log
    # ------------------------------------------------------------------

    def append_change_log(
        self,
        group_id: str,
        version: int,
        actions: str,  # base64
        server_signature: str,  # base64
        change_epoch: int,
        timestamp_ms: int,
    ) -> GroupChangeLog:
        """Append a signed group change log entry."""
        group = self.session.get(GroupConversation, group_id)
        if group is None:
            raise GroupNotFound(f"Group {group_id} not found")

        entry = GroupChangeLog(
            group_id=group_id,
            version=version,
            actions=actions,
            server_signature=server_signature,
            change_epoch=change_epoch,
            timestamp_ms=timestamp_ms,
        )
        self.session.add(entry)
        self.session.commit()
        self.session.refresh(entry)
        return entry

    def get_change_log_page(
        self,
        group_id: str,
        from_version: int,
        page_size: int = 100,
    ) -> tuple[list[GroupChangeLog], bool]:
        """Get one page of change log entries after from_version."""
        group = self.session.get(GroupConversation, group_id)
        if group is None:
            raise GroupNotFound(f"Group {group_id} not found")

        entries = self.session.execute(
            select(GroupChangeLog)
            .where(
                GroupChangeLog.group_id == group_id,
                GroupChangeLog.version > from_version,
            )
            .order_by(GroupChangeLog.version.asc())
            .limit(page_size + 1)
        ).scalars().all()

        has_more = len(entries) > page_size
        if has_more:
            entries = entries[:page_size]

        return entries, has_more

    # ------------------------------------------------------------------
    # Invitations
    # ------------------------------------------------------------------

    def create_invitation(
        self,
        group_id: str,
        invitee_user_id: str,
        inviter_user_id: str,
    ) -> GroupInvitation:
        """Create a pending group invitation."""
        group = self.session.get(GroupConversation, group_id)
        if group is None:
            raise GroupNotFound(f"Group {group_id} not found")

        existing = self.session.execute(
            select(GroupInvitation).where(
                GroupInvitation.group_id == group_id,
                GroupInvitation.invitee_user_id == invitee_user_id,
                GroupInvitation.status == "pending",
            )
        ).scalar_one_or_none()
        if existing:
            return existing

        invitation = GroupInvitation(
            group_id=group_id,
            invitee_user_id=invitee_user_id,
            inviter_user_id=inviter_user_id,
            status="pending",
        )
        self.session.add(invitation)
        self.session.commit()
        self.session.refresh(invitation)
        return invitation

    def get_pending_invitation(
        self,
        group_id: str,
        invitee_user_id: str,
    ) -> GroupInvitation | None:
        """Get a pending invitation for a user."""
        return self.session.execute(
            select(GroupInvitation).where(
                GroupInvitation.group_id == group_id,
                GroupInvitation.invitee_user_id == invitee_user_id,
                GroupInvitation.status == "pending",
            )
        ).scalar_one_or_none()

    def accept_invitation(
        self,
        group_id: str,
        invitee_user_id: str,
    ) -> None:
        """Mark an invitation as accepted."""
        invitation = self.get_pending_invitation(group_id, invitee_user_id)
        if invitation is None:
            raise GroupMemberNotFound(f"No pending invitation for user {invitee_user_id} in group {group_id}")
        invitation.status = "accepted"
        self.session.commit()

    # ------------------------------------------------------------------
    # Membership verification for protocol operations
    # ------------------------------------------------------------------

    def verify_active_member(
        self,
        group_id: str,
        user_id: str,
    ) -> GroupMember:
        """Verify a user is an active member of a group."""
        group = self.session.get(GroupConversation, group_id)
        if group is None:
            raise GroupNotFound(f"Group {group_id} not found")

        member = self.session.execute(
            select(GroupMember).where(
                GroupMember.group_id == group_id,
                GroupMember.user_id == user_id,
                GroupMember.status == "active",
            )
        ).scalar_one_or_none()
        if member is None:
            raise GroupMembershipNotActive(f"User {user_id} is not an active member of group {group_id}")
        return member




