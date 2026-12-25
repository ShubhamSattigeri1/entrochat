from datetime import datetime, timezone
from typing import Literal, Optional
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


MAX_MESSAGE_LENGTH = 4000


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ParticipantCreate(StrictModel):
    display_name: str = Field(min_length=1, max_length=40)

    @field_validator("display_name")
    @classmethod
    def trim_display_name(cls, value: str) -> str:
        clean = value.strip()
        if not clean:
            raise ValueError("display_name cannot be blank")
        return clean


class ParticipantRead(StrictModel):
    id: UUID
    display_name: str
    created_at: datetime


class ParticipantCreated(ParticipantRead):
    enrollment_token: str

    @field_validator("created_at")
    @classmethod
    def created_at_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class ConversationCreate(StrictModel):
    participant_id: UUID


class ConversationJoin(StrictModel):
    participant_id: UUID
    join_token: Optional[str] = None


class ConversationBetweenRequest(StrictModel):
    participant_ids: list[UUID]


class ParticipantSummary(StrictModel):
    id: UUID
    display_name: str


class ConversationRead(StrictModel):
    id: UUID
    created_at: datetime
    participants: list[ParticipantSummary]
    join_token: Optional[str] = None

    @field_validator("created_at")
    @classmethod
    def created_at_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


class MessageSend(StrictModel):
    type: Literal["send_message"]
    client_message_id: UUID
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)

    @field_validator("content")
    @classmethod
    def reject_blank_content(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("message content cannot be blank")
        return value


class MessageRead(StrictModel):
    id: UUID
    conversation_id: UUID
    sender_id: UUID
    sender_display_name: str
    client_message_id: UUID
    content: str
    created_at: datetime

    @field_validator("created_at")
    @classmethod
    def created_at_utc(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)


# =============================================================================
# E2EE Schemas (Phase 11B.3+)
# =============================================================================

class DeviceRegistrationRequest(StrictModel):
    device_id: Optional[int] = Field(default=None, ge=1, le=5)
    device_type: Literal["web", "mobile", "desktop", "tablet"] = "web"
    encrypted_device_name_b64: Optional[str] = None


class DeviceRegistrationResponse(StrictModel):
    device_id: int
    registered: bool


class DeviceInfoResponse(StrictModel):
    device_id: int
    device_type: Literal["web", "mobile", "desktop", "tablet"]
    registered: bool
    linked: bool
    enabled: bool
    created_at: str
    registration_id: int


class ActiveDeviceResponse(StrictModel):
    user_id: str
    device_id: int
    registration_id: int


class IdentityKey(StrictModel):
    version: int = 1
    x25519_public_key: str
    ed25519_public_key: str


class IdentityProvisioningRequest(StrictModel):
    identity: IdentityKey
    registration_id: int = Field(ge=1, le=16383)
    identity_type: Literal["aci", "pni"] = "aci"


class IdentityProvisioningResponse(StrictModel):
    provisioned: bool
    registration_id_changed: Optional[bool] = None


class IdentityRotationRequest(StrictModel):
    identity: IdentityKey
    registration_id: int = Field(ge=1, le=16383)
    identity_type: Literal["aci", "pni"] = "aci"
    expected_current_commitment: str


class IdentityRotationResponse(StrictModel):
    rotated: bool


class CompositeIdentityResponse(StrictModel):
    version: int = 1
    x25519_public_key: str
    ed25519_public_key: str


class PreKeyUpload(StrictModel):
    type: Literal["ecPreKey", "ecSignedPreKey", "kemOneTimePreKey", "kemLastResortPreKey"]
    key_id: int = Field(ge=1)
    public_key: str
    signature: Optional[str] = None


class PreKeyUploadResponse(StrictModel):
    uploaded: int


class PreKeyBundleResponse(StrictModel):
    registration_id: int
    device_id: int
    identity: IdentityKey
    ec_signed_pre_key: Optional[dict] = None
    one_time_pre_keys: list[dict] = []
    kem_one_time_pre_key: Optional[dict] = None
    kem_last_resort_pre_key: Optional[dict] = None


class PreKeyCountResponse(StrictModel):
    count: int


class PreKeyInventoryResponse(StrictModel):
    ec_signed_pre_key: Optional[dict] = None
    kem_last_resort_pre_key: Optional[dict] = None
    ec_one_time_pre_key_count: int
    kem_one_time_pre_key_count: int


class ClearStaleKemResponse(StrictModel):
    cleared: int


class EnvelopeSendRequest(StrictModel):
    conversation_id: Optional[UUID] = None
    group_conversation_id: Optional[UUID] = None
    target_user_id: str
    target_device_id: int = Field(ge=1, le=5)
    sender_user_id: str
    sender_device_id: int = Field(ge=1, le=5)
    ciphertext: str
    message_type: Literal["ciphertext", "prekey_bundle", "sender_key", "unidentified_sender", "retry_request"]
    delivery_class: Literal["user-visible", "background-sync", "ephemeral"] = "user-visible"
    content_kind: Optional[Literal["message", "receipt"]] = None
    timestamp: int
    client_message_id: Optional[str] = None
    operation_epoch_milliseconds: Optional[int] = None
    declared_device_ids: Optional[list[int]] = None
    recipient_registration_id: Optional[int] = None
    content_hint: Optional[Literal[0, 1, 2]] = None


class EnvelopeSendResponse(StrictModel):
    message_id: str
    server_timestamp: int
    duplicate: bool
    expires_at: int
    device_set_checked: bool
    needs_sync: bool


class WSSendEnvelope(StrictModel):
    type: Literal["send_envelope"]
    envelope: EnvelopeSendRequest


class WSNewEnvelope(StrictModel):
    type: Literal["new_envelope"]
    envelope: dict


class WSMarkDelivered(StrictModel):
    type: Literal["mark_delivered"]
    envelope_id: str


class WSConnectionState(StrictModel):
    type: Literal["connection_state"]
    state: Literal["connected", "reconnecting", "stopped"]
    reason: Optional[Literal["handshake", "protocol", "closed", "error", "frame", "authentication", "silent"]] = None


class EnvelopePullRequest(StrictModel):
    since: int
    device_id: int = Field(ge=1, le=5)
    limit: Optional[int] = Field(default=100, ge=1, le=500)


class EnvelopePullResponse(StrictModel):
    envelopes: list[dict]
    next_since: Optional[int] = None


class DeviceTokenRequest(StrictModel):
    user_id: str
    device_id: int = Field(ge=1, le=5)
    credentials: dict = Field(default_factory=dict)


class DeviceTokenResponse(StrictModel):
    device_token: str
    expires_in_seconds: int


class WSTicketRequest(StrictModel):
    conversation_id: str
    device_token: str


class WSTicketResponse(StrictModel):
    ws_ticket: str
    expires_in_seconds: int


class APIError(StrictModel):
    error: dict


class ErrorDetail(StrictModel):
    code: str
    detail: str


# =============================================================================
# Organization and Hierarchy Schemas (Phase 2+)
# =============================================================================


class OrganizationCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)


class OrganizationRead(StrictModel):
    id: str
    name: str
    owner_user_id: str
    status: str
    created_at: str


class OrganizationMemberCreate(StrictModel):
    user_id: str
    parent_user_id: Optional[str] = None


class OrganizationMemberRead(StrictModel):
    id: str
    user_id: str
    parent_member_id: Optional[str]
    status: str
    created_at: str


class OrganizationMemberUpdate(StrictModel):
    parent_user_id: Optional[str] = None
    status: Optional[str] = None


class ContactPermission(StrictModel):
    can_contact: bool


class GroupConversationCreate(StrictModel):
    name: str = Field(min_length=1, max_length=100)


class GroupConversationRead(StrictModel):
    id: str
    organization_id: str
    name: str
    created_by: str
    crypto_protocol: str
    membership_version: int
    status: str
    created_at: str


class GroupMemberAdd(StrictModel):
    user_ids: list[str]


class GroupMemberRead(StrictModel):
    id: str
    user_id: str
    membership_role: str
    status: str
    joined_at: str
    removed_at: Optional[str] = None


# =============================================================================
# Group Server Protocol Schemas (Phase 6)
# =============================================================================


class GroupStateSnapshot(StrictModel):
    """Group protocol state snapshot for GroupServer.getGroup."""
    encrypted_state: str  # base64-encoded EncryptedGroup
    version: int
    baseline_signature: Optional[str] = None  # base64-encoded S14 signature


class GroupChangeLogEntry(StrictModel):
    """Group protocol change log entry for GroupServer.getGroupChanges."""
    version: int
    actions: str  # base64-encoded encrypted actions
    server_signature: str  # base64-encoded signature
    change_epoch: int
    timestamp_ms: int


class GroupChangeLogPage(StrictModel):
    """One page of the group change log."""
    entries: list[GroupChangeLogEntry]
    has_more: bool


class SubmitGroupChangeRequest(StrictModel):
    """GroupServer.submitGroupChange request."""
    expected_version: int
    actions: str  # base64-encoded encrypted actions
    server_signature: str  # base64-encoded
    invite_link_password: Optional[str] = None  # base64-encoded


class SubmitGroupChangeResponse(StrictModel):
    """GroupServer.submitGroupChange response."""
    version: int
    actions: str  # base64-encoded
    server_signature: str  # base64-encoded
    change_epoch: int
    timestamp_ms: int


class GroupJoinInfoRequest(StrictModel):
    """GroupServer.getGroupJoinInfo request."""
    invite_link_password: str  # base64-encoded


class GroupJoinInfoResponse(StrictModel):
    """GroupServer.getGroupJoinInfo response."""
    encrypted_join_info: str  # base64-encoded
    version: int


class GroupAuthorization(StrictModel):
    """GroupAuthorization for server verification."""
    authority_key_id: Optional[str] = None
    presentation: str  # base64-encoded
    group_public_params: str  # base64-encoded
