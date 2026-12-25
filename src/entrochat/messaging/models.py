from datetime import datetime, timezone
import uuid
from typing import Optional

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    Integer,
    Boolean,
    CheckConstraint,
    Index,
    LargeBinary,
    ForeignKeyConstraint,
    JSON,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def new_id() -> str:
    return str(uuid.uuid4())


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Participant(Base):
    __tablename__ = "participants"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    display_name: Mapped[str] = mapped_column(String(40), nullable=False)
    enrollment_secret_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    memberships: Mapped[list["ConversationParticipant"]] = relationship(
        back_populates="participant",
        cascade="all, delete-orphan",
    )
    messages: Mapped[list["Message"]] = relationship(back_populates="sender")
    devices: Mapped[list["Device"]] = relationship(
        back_populates="participant",
        cascade="all, delete-orphan",
    )


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    join_token_hash: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    memberships: Mapped[list["ConversationParticipant"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )
    envelopes: Mapped[list["Envelope"]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
    )


class ConversationParticipant(Base):
    __tablename__ = "conversation_participants"

    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        primary_key=True,
    )
    participant_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("participants.id", ondelete="CASCADE"),
        primary_key=True,
    )
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    conversation: Mapped[Conversation] = relationship(back_populates="memberships")
    participant: Mapped[Participant] = relationship(back_populates="memberships")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint(
            "conversation_id",
            "sender_id",
            "client_message_id",
            name="uq_message_client_submission",
        ),
        Index("idx_messages_conv_recipient_device", "conversation_id", "recipient_device_id"),
        Index("idx_messages_client_msg_id", "client_message_id"),
        Index("idx_messages_sender_device", "sender_device_id"),
        Index("idx_messages_is_e2ee", "is_e2ee"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    sender_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("participants.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    client_message_id: Mapped[str] = mapped_column(String(36), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    # E2EE extensions (nullable for backward compatibility)
    sender_device_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    recipient_device_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    envelope: Mapped[Optional[bytes]] = mapped_column(LargeBinary, nullable=True)
    is_e2ee: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    message_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    server_timestamp: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    delivery_class: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    content_kind: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    declared_device_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    recipient_registration_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
    sender: Mapped[Participant] = relationship(back_populates="messages")


class Device(Base):
    __tablename__ = "devices"

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("participants.id", ondelete="CASCADE"),
        primary_key=True,
    )
    device_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    registration_id: Mapped[int] = mapped_column(Integer, nullable=False)
    identity_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    device_type: Mapped[str] = mapped_column(String(20), default="web", nullable=False)
    encrypted_device_name_b64: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    last_seen_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    # Relationships
    participant: Mapped[Participant] = relationship(back_populates="devices")
    prekeys: Mapped[list["PreKey"]] = relationship(
        back_populates="device",
        cascade="all, delete-orphan",
    )
    # Note: tokens relationship removed due to no foreign key constraint
    # DeviceToken does not have FK to Device to allow pre-registration tokens

    __table_args__ = (
        CheckConstraint("device_id BETWEEN 1 AND 5", name="ck_device_id_range"),
        CheckConstraint("registration_id BETWEEN 1 AND 16383", name="ck_registration_id_range"),
        Index("idx_devices_user", "user_id"),
        Index("idx_devices_enabled", "user_id", "enabled"),
        Index("idx_devices_last_seen", "last_seen_at"),
    )


class PreKey(Base):
    __tablename__ = "prekeys"

    user_id: Mapped[str] = mapped_column(
        String(36),
        primary_key=True,
    )
    device_id: Mapped[int] = mapped_column(
        Integer,
        primary_key=True,
    )
    key_type: Mapped[str] = mapped_column(String(30), primary_key=True)
    key_id: Mapped[int] = mapped_column(Integer, primary_key=True)
    public_key_b64: Mapped[str] = mapped_column(Text, nullable=False)
    signature_b64: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    consumed_by_fetcher_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)

    # Relationship
    device: Mapped[Device] = relationship(back_populates="prekeys")

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "device_id"],
            ["devices.user_id", "devices.device_id"],
            ondelete="CASCADE",
        ),
        Index("idx_prekeys_device_type", "user_id", "device_id", "key_type"),
        Index("idx_prekeys_unconsumed", "user_id", "device_id", "key_type", "consumed"),
        Index("idx_prekeys_expires", "expires_at"),
    )


class Envelope(Base):
    __tablename__ = "envelopes"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
    )
    sender_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    sender_device_id: Mapped[int] = mapped_column(Integer, nullable=False)
    target_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    target_device_id: Mapped[int] = mapped_column(Integer, nullable=False)

    # Opaque envelope payload (SDK Envelope serialized as JSON)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False,
    )  # pending | delivered | acknowledged | expired | failed
    delivery_class: Mapped[str] = mapped_column(
        String(30),
        default="user-visible",
        nullable=False,
    )
    content_kind: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)  # message | receipt
    message_type: Mapped[str] = mapped_column(String(30), nullable=False)
    client_message_id: Mapped[Optional[str]] = mapped_column(String(36), nullable=True)
    declared_device_ids: Mapped[Optional[str]] = mapped_column(Text, nullable=True)  # JSON array
    recipient_registration_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    server_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    delivered_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    acknowledged_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships (for navigation, not FK since multi-device)
    conversation: Mapped[Conversation] = relationship(back_populates="envelopes")

    __table_args__ = (
        Index("idx_envelopes_target", "target_user_id", "target_device_id", "status"),
        Index("idx_envelopes_conversation", "conversation_id", "target_device_id", "status"),
        Index("idx_envelopes_client_msg_id", "client_message_id"),
        Index("idx_envelopes_expires", "expires_at"),
    )


class DeviceToken(Base):
    __tablename__ = "device_tokens"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    device_id: Mapped[int] = mapped_column(Integer, nullable=False)
    issued_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Note: No foreign key to Device to allow token creation before device registration
    # The device_id is used for authorization but the device may not exist yet

    __table_args__ = (
        Index("idx_device_tokens_user", "user_id", "device_id"),
        Index("idx_device_tokens_expires", "expires_at"),
    )


# =============================================================================
# Organization and hierarchy models (Phase 2+)
# =============================================================================


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    owner_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    members: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="organization",
        cascade="all, delete-orphan",
    )
    groups: Mapped[list["GroupConversation"]] = relationship(
        back_populates="organization",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_organizations_owner", "owner_user_id"),
        Index("idx_organizations_status", "status"),
    )


class OrganizationMember(Base):
    __tablename__ = "organization_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    parent_member_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("organization_members.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )

    organization: Mapped[Organization] = relationship(back_populates="members")
    parent: Mapped[Optional["OrganizationMember"]] = relationship(
        remote_side=[id],
        back_populates="children",
    )
    children: Mapped[list["OrganizationMember"]] = relationship(
        back_populates="parent",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_organization_members_org_user", "organization_id", "user_id", unique=True),
        Index("idx_organization_members_parent", "parent_member_id"),
        Index("idx_organization_members_status", "status"),
    )


class GroupConversation(Base):
    __tablename__ = "group_conversations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    organization_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("organizations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_by: Mapped[str] = mapped_column(String(36), nullable=False)
    crypto_protocol: Mapped[str] = mapped_column(String(50), nullable=False, default="signal-sdk-v15")
    membership_version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")

    organization: Mapped[Organization] = relationship(back_populates="groups")
    members: Mapped[list["GroupMember"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
    )
    protocol_states: Mapped[list["GroupProtocolState"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
    )
    change_log: Mapped[list["GroupChangeLog"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
    )
    invitations: Mapped[list["GroupInvitation"]] = relationship(
        back_populates="group",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index("idx_group_conversations_org_status", "organization_id", "status"),
        Index("idx_group_conversations_created_by", "created_by"),
    )


class GroupMember(Base):
    __tablename__ = "group_members"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("group_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    membership_role: Mapped[str] = mapped_column(String(20), nullable=False, default="member")
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="active")
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
    removed_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    group: Mapped[GroupConversation] = relationship(back_populates="members")

    __table_args__ = (
        Index("idx_group_members_group_user", "group_id", "user_id", unique=True),
        Index("idx_group_members_status", "status"),
    )


# =============================================================================
# Group E2EE protocol state models (Phase 6)
# =============================================================================


class GroupProtocolState(Base):
    """Encrypted group protocol state stored server-side as opaque blobs.

    The backend never decrypts these; clients own the group keys.
    """

    __tablename__ = "group_protocol_states"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("group_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    encrypted_state: Mapped[str] = mapped_column(Text, nullable=False)
    baseline_signature: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    group: Mapped[GroupConversation] = relationship(back_populates="protocol_states")

    __table_args__ = (
        Index("idx_group_protocol_states_group_version", "group_id", "version", unique=True),
    )


class GroupChangeLog(Base):
    """Group protocol change log entries for version sequencing and replay protection.

    Each entry records a signed group state transition.
    """

    __tablename__ = "group_change_log"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("group_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    actions: Mapped[str] = mapped_column(Text, nullable=False)  # base64-encoded encrypted actions
    server_signature: Mapped[str] = mapped_column(Text, nullable=False)  # base64-encoded
    change_epoch: Mapped[int] = mapped_column(Integer, nullable=False)
    timestamp_ms: Mapped[int] = mapped_column(Integer, nullable=False)

    group: Mapped[GroupConversation] = relationship(back_populates="change_log")

    __table_args__ = (
        Index("idx_group_change_log_group_version", "group_id", "version", unique=True),
    )


class GroupInvitation(Base):
    """Pending group invitations for authenticated group joining."""

    __tablename__ = "group_invitations"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=new_id)
    group_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("group_conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    invitee_user_id: Mapped[str] = mapped_column(String(36), nullable=False, index=True)
    inviter_user_id: Mapped[str] = mapped_column(String(36), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )

    group: Mapped[GroupConversation] = relationship(back_populates="invitations")

    __table_args__ = (
        Index("idx_group_invitations_group_invitee", "group_id", "invitee_user_id", unique=True),
    )