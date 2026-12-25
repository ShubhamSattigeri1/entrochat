class ChatError(Exception):
    status_code = 400
    code = "chat_error"

    def __init__(self, detail: str) -> None:
        super().__init__(detail)
        self.detail = detail


class ChatNotFound(ChatError):
    status_code = 404
    code = "not_found"


class ParticipantNotFound(ChatNotFound):
    code = "participant_not_found"


class ConversationNotFound(ChatNotFound):
    code = "conversation_not_found"


class NotConversationMember(ChatError):
    status_code = 403
    code = "not_conversation_member"


class InvalidChatInput(ChatError):
    status_code = 422
    code = "invalid_input"


class MembershipRequired(ChatError):
    status_code = 409
    code = "membership_required"


# =============================================================================
# E2EE Error Codes (Phase 11B.3+)
# =============================================================================

# Authentication
class Unauthenticated(ChatError):
    status_code = 401
    code = "unauthenticated"


class TokenExpired(ChatError):
    status_code = 401
    code = "token_expired"


class TokenRevoked(ChatError):
    status_code = 401
    code = "token_revoked"


class DeviceTokenInvalid(ChatError):
    status_code = 401
    code = "device_token_invalid"


# Device
class DeviceNotFound(ChatNotFound):
    code = "device_not_found"


class DeviceAlreadyRegistered(ChatError):
    status_code = 409
    code = "device_already_registered"


class DeviceLimitExceeded(ChatError):
    status_code = 409
    code = "device_limit_exceeded"


class DeviceIdConflict(ChatError):
    status_code = 409
    code = "device_id_conflict"


class InvalidRegistrationId(ChatError):
    status_code = 422
    code = "invalid_registration_id"


# Identity
class IdentityTupleMismatch(ChatError):
    status_code = 409
    code = "identity_tuple_mismatch"


class IdentityRotationFailed(ChatError):
    status_code = 409
    code = "identity_rotation_failed"


class InvalidCommitment(ChatError):
    status_code = 422
    code = "invalid_commitment"


# Prekeys
class PreKeyNotFound(ChatNotFound):
    code = "prekey_not_found"


class PreKeyExhausted(ChatError):
    status_code = 409
    code = "prekey_exhausted"


class InvalidPreKeySignature(ChatError):
    status_code = 422
    code = "invalid_prekey_signature"


class InvalidPreKeyType(ChatError):
    status_code = 422
    code = "invalid_prekey_type"


# Envelope
class StaleDevice(ChatError):
    status_code = 410
    code = "stale_device"


class DeviceSetMismatch(ChatError):
    status_code = 409
    code = "device_set_mismatch"


class EnvelopeTooLarge(ChatError):
    status_code = 413
    code = "envelope_too_large"


class DuplicateMessageId(ChatError):
    status_code = 409
    code = "duplicate_message_id"


class RecipientNotFound(ChatNotFound):
    code = "recipient_not_found"


class RecipientDeviceDisabled(ChatError):
    status_code = 410
    code = "recipient_device_disabled"


# WebSocket
class WSAuthFailed(ChatError):
    status_code = 1008
    code = "ws_auth_failed"


class WSPayloadTooLarge(ChatError):
    status_code = 1009
    code = "ws_payload_too_large"


class WSProtocolError(ChatError):
    status_code = 1002
    code = "ws_protocol_error"


# =============================================================================
# Organization and Hierarchy Errors (Phase 2+)
# =============================================================================


class OrganizationNotFound(ChatNotFound):
    code = "organization_not_found"


class OrganizationAlreadyExists(ChatError):
    status_code = 409
    code = "organization_already_exists"


class NotOrganizationOwner(ChatError):
    status_code = 403
    code = "not_organization_owner"


class MemberNotFound(ChatNotFound):
    code = "member_not_found"


class MemberAlreadyExists(ChatError):
    status_code = 409
    code = "member_already_exists"


class InvalidParent(ChatError):
    status_code = 422
    code = "invalid_parent"


class HierarchyCycle(ChatError):
    status_code = 422
    code = "hierarchy_cycle"


class SelfParenting(ChatError):
    status_code = 422
    code = "self_parenting"


class CrossOrganizationParent(ChatError):
    status_code = 422
    code = "cross_organization_parent"


class ContactNotAuthorized(ChatError):
    status_code = 403
    code = "contact_not_authorized"


class MemberSuspended(ChatError):
    status_code = 403
    code = "member_suspended"


class MemberRemoved(ChatError):
    status_code = 410
    code = "member_removed"


class GroupNotFound(ChatNotFound):
    code = "group_not_found"


class GroupMemberNotFound(ChatNotFound):
    code = "group_member_not_found"


class GroupMembershipNotActive(ChatError):
    status_code = 403
    code = "group_membership_not_active"


# Error code mapping for easy reference
ERROR_CODES = {
    # Auth
    "UNAUTHENTICATED": 401,
    "TOKEN_EXPIRED": 401,
    "TOKEN_REVOKED": 401,
    "DEVICE_TOKEN_INVALID": 401,
    # Organization
    "ORGANIZATION_NOT_FOUND": 404,
    "ORGANIZATION_ALREADY_EXISTS": 409,
    "NOT_ORGANIZATION_OWNER": 403,
    # Member
    "MEMBER_NOT_FOUND": 404,
    "MEMBER_ALREADY_EXISTS": 409,
    "INVALID_PARENT": 422,
    "HIERARCHY_CYCLE": 422,
    "SELF_PARENTING": 422,
    "CROSS_ORGANIZATION_PARENT": 422,
    "MEMBER_SUSPENDED": 403,
    "MEMBER_REMOVED": 410,
    # Contact
    "CONTACT_NOT_AUTHORIZED": 403,
    # Group
    "GROUP_NOT_FOUND": 404,
    "GROUP_MEMBER_NOT_FOUND": 404,
    "GROUP_MEMBERSHIP_NOT_ACTIVE": 403,
    # Device
    "DEVICE_NOT_FOUND": 404,
    "DEVICE_ALREADY_REGISTERED": 409,
    "DEVICE_LIMIT_EXCEEDED": 409,
    "DEVICE_ID_CONFLICT": 409,
    "INVALID_REGISTRATION_ID": 422,
    # Identity
    "IDENTITY_TUPLE_MISMATCH": 409,
    "IDENTITY_ROTATION_FAILED": 409,
    "INVALID_COMMITMENT": 422,
    # Prekeys
    "PREKEY_NOT_FOUND": 404,
    "PREKEY_EXHAUSTED": 409,
    "INVALID_PREKEY_SIGNATURE": 422,
    "INVALID_PREKEY_TYPE": 422,
    # Envelope
    "STALE_DEVICE": 410,
    "DEVICE_SET_MISMATCH": 409,
    "ENVELOPE_TOO_LARGE": 413,
    "DUPLICATE_MESSAGE_ID": 409,
    "RECIPIENT_NOT_FOUND": 404,
    "RECIPIENT_DEVICE_DISABLED": 410,
    # WebSocket
    "WS_AUTH_FAILED": 1008,
    "WS_PAYLOAD_TOO_LARGE": 1009,
    "WS_PROTOCOL_ERROR": 1002,
}
