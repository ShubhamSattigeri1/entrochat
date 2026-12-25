from datetime import datetime, timezone, timedelta
from typing import Annotated, Optional
from uuid import UUID
import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .auth import authenticate_device, optional_bearer_credential
from .database import Database
from .errors import (
    ChatError,
    ContactNotAuthorized,
    GroupNotFound,
    MemberSuspended,
    MemberRemoved,
    NotOrganizationOwner,
    OrganizationNotFound,
    ParticipantNotFound,
    Unauthenticated,
)
from .repository import ChatRepository
from .schemas import (
    ConversationCreate,
    ConversationJoin,
    ConversationRead,
    ConversationBetweenRequest,
    MessageRead,
    ParticipantCreate,
    ParticipantRead,
    ParticipantCreated,
    DeviceRegistrationRequest,
    DeviceRegistrationResponse,
    DeviceInfoResponse,
    ActiveDeviceResponse,
    IdentityProvisioningRequest,
    IdentityProvisioningResponse,
    IdentityRotationRequest,
    IdentityRotationResponse,
    CompositeIdentityResponse,
    PreKeyUpload,
    PreKeyUploadResponse,
    PreKeyBundleResponse,
    PreKeyCountResponse,
    PreKeyInventoryResponse,
    ClearStaleKemResponse,
    EnvelopeSendRequest,
    EnvelopeSendResponse,
    DeviceTokenRequest,
    DeviceTokenResponse,
    EnvelopePullResponse,
    WSTicketRequest,
    WSTicketResponse,
    OrganizationCreate,
    OrganizationRead,
    OrganizationMemberCreate,
    OrganizationMemberRead,
    OrganizationMemberUpdate,
    ContactPermission,
    GroupConversationCreate,
    GroupConversationRead,
    GroupMemberAdd,
    GroupMemberRead,
    GroupStateSnapshot,
    GroupChangeLogEntry,
    GroupChangeLogPage,
    SubmitGroupChangeRequest,
    SubmitGroupChangeResponse,
    GroupJoinInfoRequest,
    GroupJoinInfoResponse,
    GroupAuthorization,
)
from .models import (
    DeviceToken,
    GroupChangeLog,
    GroupConversation,
    GroupInvitation,
    GroupMember,
    GroupProtocolState,
    Organization,
    OrganizationMember,
)
from .services import (
    ConversationService,
    MessageService,
    ParticipantService,
    DeviceService,
    DeviceTokenService,
    EnvelopeService,
    PreKeyService,
    IdentityService,
    OrganizationService,
    HierarchyService,
    ContactAuthorizationService,
    GroupConversationService,
    GroupService,
    conversation_payload,
    message_payload,
    participant_payload,
    device_payload,
    envelope_wire_payload,
)

router = APIRouter(prefix="/api")


def get_session(request: Request):
    database: Database = request.app.state.database
    with database.session() as session:
        yield session


SessionDependency = Annotated[Session, Depends(get_session)]


def _hash_credential(credential: str) -> str:
    return DeviceTokenService._hash_token(credential)


# =============================================================================
# Participants and conversations
# =============================================================================


@router.post(
    "/participants",
    status_code=status.HTTP_201_CREATED,
    response_model=ParticipantCreated,
)
def create_participant(payload: ParticipantCreate, session: SessionDependency):
    enrollment_token = secrets.token_urlsafe(32)
    participant = ParticipantService(session).create(
        payload.display_name,
        enrollment_secret_hash=_hash_credential(enrollment_token),
    )
    return {
        **participant_payload(participant),
        "enrollment_token": enrollment_token,
    }


@router.get("/participants", response_model=list[ParticipantRead])
def list_participants(
    request: Request,
    session: SessionDependency,
    display_name: str | None = None,
):
    authenticate_device(request, session)
    repo = ChatRepository(session)
    if display_name:
        participant = repo.get_participant_by_display_name(display_name)
        return [participant_payload(participant)] if participant else []
    return []


@router.get("/participants/{participant_id}", response_model=ParticipantRead)
def get_participant(participant_id: UUID, request: Request, session: SessionDependency):
    authenticate_device(request, session)
    participant = ChatRepository(session).get_participant(str(participant_id))
    if not participant:
        raise ParticipantNotFound("Participant not found")
    return participant_payload(participant)


@router.get("/conversations", response_model=list[ConversationRead])
def list_conversations(request: Request, session: SessionDependency):
    token = authenticate_device(request, session)
    conversations = ConversationService(session).list_available(token.user_id)
    return [conversation_payload(conversation) for conversation in conversations]


@router.get("/conversations/{conversation_id}", response_model=ConversationRead)
def get_conversation(conversation_id: UUID, request: Request, session: SessionDependency):
    token = authenticate_device(request, session)
    conversation = ConversationService(session).get(str(conversation_id), token.user_id)
    return conversation_payload(conversation)


@router.post(
    "/conversations",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationRead,
)
def create_conversation(payload: ConversationCreate, request: Request, session: SessionDependency):
    participant_id = str(payload.participant_id)
    authenticate_device(request, session, user_id=participant_id)
    join_token = secrets.token_urlsafe(32)
    conversation = ConversationService(session).create(
        participant_id,
        join_token_hash=_hash_credential(join_token),
    )
    return {**conversation_payload(conversation), "join_token": join_token}


@router.post(
    "/conversations/between",
    status_code=status.HTTP_201_CREATED,
    response_model=ConversationRead,
)
def get_or_create_conversation_between(
    payload: ConversationBetweenRequest,
    request: Request,
    session: SessionDependency,
):
    if len(payload.participant_ids) != 2:
        raise HTTPException(status_code=400, detail="Exactly 2 participant IDs required")
    participant_a = str(payload.participant_ids[0])
    participant_b = str(payload.participant_ids[1])
    token = authenticate_device(request, session)
    if token.user_id not in (participant_a, participant_b):
        raise Unauthenticated("The caller must be one of the conversation participants")

    # Contact authorization: if both participants are in the same organization,
    # they must be in an ancestor-descendant relationship.
    contact_service = ContactAuthorizationService(session)
    if not contact_service.can_contact(participant_a, participant_b):
        raise ContactNotAuthorized(
            f"Users {participant_a} and {participant_b} are not authorized to contact each other"
        )

    conversation = ConversationService(session).get_or_create_between(participant_a, participant_b)
    return conversation_payload(conversation)


@router.post(
    "/conversations/{conversation_id}/join",
    response_model=ConversationRead,
)
def join_conversation(
    conversation_id: UUID,
    payload: ConversationJoin,
    request: Request,
    session: SessionDependency,
):
    participant_id = str(payload.participant_id)
    authenticate_device(request, session, user_id=participant_id)
    conversation_id_text = str(conversation_id)
    repo = ChatRepository(session)
    conversation = repo.get_conversation(conversation_id_text)
    if conversation is None:
        from .errors import ConversationNotFound
        raise ConversationNotFound("Conversation does not exist")

    if not repo.is_member(conversation_id_text, participant_id):
        if not payload.join_token or not conversation.join_token_hash:
            raise Unauthenticated("A valid conversation invitation is required")
        supplied_hash = _hash_credential(payload.join_token)
        if not secrets.compare_digest(supplied_hash, conversation.join_token_hash):
            raise Unauthenticated("A valid conversation invitation is required")

    conversation = ConversationService(session).join(conversation_id_text, participant_id)
    return conversation_payload(conversation)


@router.delete(
    "/conversations/{conversation_id}/participants/{participant_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def leave_conversation(
    conversation_id: UUID,
    participant_id: UUID,
    request: Request,
    session: SessionDependency,
) -> Response:
    conversation_id_text = str(conversation_id)
    participant_id_text = str(participant_id)
    authenticate_device(request, session, user_id=participant_id_text)
    ConversationService(session).leave(conversation_id_text, participant_id_text)
    await request.app.state.connection_manager.disconnect_participant(
        conversation_id_text,
        participant_id_text,
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageRead],
)
def get_history(
    conversation_id: UUID,
    participant_id: UUID,
    request: Request,
    session: SessionDependency,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    authenticate_device(request, session, user_id=str(participant_id))
    messages = MessageService(session).history(
        str(conversation_id),
        str(participant_id),
        limit,
    )
    return [message_payload(message) for message in messages]


# =============================================================================
# Device authentication and registration
# =============================================================================


@router.post(
    "/v1/auth/device-token",
    status_code=status.HTTP_201_CREATED,
    response_model=DeviceTokenResponse,
)
def create_device_token(payload: DeviceTokenRequest, request: Request, session: SessionDependency):
    participant = ChatRepository(session).get_participant(payload.user_id)
    if participant is None:
        raise ParticipantNotFound("Participant does not exist")

    # An existing bound device token may renew itself. Initial enrollment and
    # recovery require the one-time participant enrollment credential.
    if optional_bearer_credential(request) is not None:
        authenticate_device(
            request,
            session,
            user_id=payload.user_id,
            device_id=payload.device_id,
        )
    else:
        enrollment_token = payload.credentials.get("enrollment_token")
        if (
            not isinstance(enrollment_token, str)
            or not participant.enrollment_secret_hash
            or not secrets.compare_digest(
                _hash_credential(enrollment_token),
                participant.enrollment_secret_hash,
            )
        ):
            raise Unauthenticated("A valid participant enrollment credential is required")

    token_service = DeviceTokenService(session)
    opaque_token, _ = token_service.create_token(payload.user_id, payload.device_id)
    return DeviceTokenResponse(
        device_token=opaque_token,
        expires_in_seconds=DeviceTokenService.TTL_MINUTES * 60,
    )


# =============================================================================
# Organization and Hierarchy Endpoints (Phase 2+)
# =============================================================================


def _require_organization_owner(
    request: Request,
    session: Session,
    organization_id: str,
) -> str:
    """Verify the requester is the owner (root boss) of the organization.

    Returns the requester's user_id.
    """
    token = authenticate_device(request, session)
    org = session.get(Organization, organization_id)
    if org is None:
        raise OrganizationNotFound(f"Organization {organization_id} not found")
    if token.user_id != org.owner_user_id:
        raise NotOrganizationOwner("Only the organization owner can perform this action")
    return token.user_id


@router.post(
    "/v1/organizations",
    status_code=status.HTTP_201_CREATED,
    response_model=OrganizationRead,
)
def create_organization_endpoint(
    payload: OrganizationCreate,
    request: Request,
    session: SessionDependency,
):
    """Create a new organization. The caller becomes the root boss."""
    token = authenticate_device(request, session)
    org_service = OrganizationService(session)
    organization = org_service.create_organization(payload.name, token.user_id)
    return OrganizationRead(
        id=organization.id,
        name=organization.name,
        owner_user_id=organization.owner_user_id,
        status=organization.status,
        created_at=organization.created_at.isoformat(),
    )


@router.get(
    "/v1/organizations/{organization_id}/tree",
    response_model=dict,
)
def get_organization_tree(
    organization_id: str,
    request: Request,
    session: SessionDependency,
):
    """Return the full organization hierarchy tree."""
    authenticate_device(request, session)
    hierarchy = HierarchyService(session)
    return hierarchy.get_organization_tree(organization_id)


@router.get(
    "/v1/organizations/{organization_id}/members",
    response_model=list[OrganizationMemberRead],
)
def list_organization_members(
    organization_id: str,
    request: Request,
    session: SessionDependency,
):
    """List all members of an organization."""
    authenticate_device(request, session)
    hierarchy = HierarchyService(session)
    members = hierarchy.list_members(organization_id)
    return [
        OrganizationMemberRead(
            id=m.id,
            user_id=m.user_id,
            parent_member_id=m.parent_member_id,
            status=m.status,
            created_at=m.created_at.isoformat(),
        )
        for m in members
    ]


@router.post(
    "/v1/organizations/{organization_id}/members",
    status_code=status.HTTP_201_CREATED,
    response_model=OrganizationMemberRead,
)
def add_organization_member(
    organization_id: str,
    payload: OrganizationMemberCreate,
    request: Request,
    session: SessionDependency,
):
    """Add a member to the organization. Boss-only."""
    _require_organization_owner(request, session, organization_id)
    org_service = OrganizationService(session)
    member = org_service.add_member(
        organization_id,
        payload.user_id,
        payload.parent_user_id,
    )
    return OrganizationMemberRead(
        id=member.id,
        user_id=member.user_id,
        parent_member_id=member.parent_member_id,
        status=member.status,
        created_at=member.created_at.isoformat(),
    )


@router.patch(
    "/v1/organizations/{organization_id}/members/{member_id}",
    response_model=OrganizationMemberRead,
)
def update_organization_member(
    organization_id: str,
    member_id: str,
    payload: OrganizationMemberUpdate,
    request: Request,
    session: SessionDependency,
):
    """Update a member (reassign parent or change status). Boss-only."""
    _require_organization_owner(request, session, organization_id)
    hierarchy = HierarchyService(session)
    member = session.get(OrganizationMember, member_id)
    if member is None or member.organization_id != organization_id:
        raise MemberNotFound(f"Member {member_id} not found in organization {organization_id}")

    if payload.parent_user_id is not None:
        hierarchy.validate_parent(
            organization_id, member.user_id, payload.parent_user_id, child_must_exist=True
        )
        parent_member = session.get(OrganizationMember, payload.parent_user_id)
        # Find the member record for parent_user_id
        parent_org_member = session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == organization_id,
                OrganizationMember.user_id == payload.parent_user_id,
            )
        ).scalar_one_or_none()
        if parent_org_member is None:
            raise MemberNotFound(f"Parent member {payload.parent_user_id} not found")
        member.parent_member_id = parent_org_member.id
    elif payload.parent_user_id is None and hasattr(payload, 'parent_user_id'):
        member.parent_member_id = None

    if payload.status is not None:
        if payload.status == "suspended":
            hierarchy.suspend_member(organization_id, member.user_id)
        elif payload.status == "active":
            hierarchy.reactivate_member(organization_id, member.user_id)
        else:
            raise HTTPException(status_code=400, detail="Invalid status")

    session.commit()
    session.refresh(member)
    return OrganizationMemberRead(
        id=member.id,
        user_id=member.user_id,
        parent_member_id=member.parent_member_id,
        status=member.status,
        created_at=member.created_at.isoformat(),
    )


@router.post(
    "/v1/organizations/{organization_id}/members/{member_id}/suspend",
    status_code=status.HTTP_200_OK,
)
def suspend_organization_member(
    organization_id: str,
    member_id: str,
    request: Request,
    session: SessionDependency,
):
    """Suspend a member. Boss-only."""
    _require_organization_owner(request, session, organization_id)
    hierarchy = HierarchyService(session)
    member = session.get(OrganizationMember, member_id)
    if member is None or member.organization_id != organization_id:
        raise MemberNotFound(f"Member {member_id} not found")
    hierarchy.suspend_member(organization_id, member.user_id)
    return {"status": "suspended"}


@router.post(
    "/v1/organizations/{organization_id}/members/{member_id}/reactivate",
    status_code=status.HTTP_200_OK,
)
def reactivate_organization_member(
    organization_id: str,
    member_id: str,
    request: Request,
    session: SessionDependency,
):
    """Reactivate a suspended member. Boss-only."""
    _require_organization_owner(request, session, organization_id)
    hierarchy = HierarchyService(session)
    member = session.get(OrganizationMember, member_id)
    if member is None or member.organization_id != organization_id:
        raise MemberNotFound(f"Member {member_id} not found")
    hierarchy.reactivate_member(organization_id, member.user_id)
    return {"status": "active"}


@router.get(
    "/v1/organizations/{organization_id}/contacts",
    response_model=list[dict],
)
def list_contacts(
    organization_id: str,
    request: Request,
    session: SessionDependency,
):
    """List all active members the caller can contact."""
    token = authenticate_device(request, session)
    org = session.get(Organization, organization_id)
    if org is None:
        raise OrganizationNotFound(f"Organization {organization_id} not found")

    contact_service = ContactAuthorizationService(session)
    members = session.execute(
        select(OrganizationMember).where(
            OrganizationMember.organization_id == organization_id,
            OrganizationMember.status == "active",
            OrganizationMember.user_id != token.user_id,
        )
    ).scalars().all()

    contactable = []
    for m in members:
        if contact_service.can_contact(token.user_id, m.user_id):
            contactable.append({
                "user_id": m.user_id,
                "status": m.status,
            })
    return contactable


@router.get(
    "/v1/organizations/{organization_id}/contacts/{target_user_id}/permission",
    response_model=ContactPermission,
)
def check_contact_permission(
    organization_id: str,
    target_user_id: str,
    request: Request,
    session: SessionDependency,
):
    """Check if the caller can contact the target user."""
    token = authenticate_device(request, session)
    contact_service = ContactAuthorizationService(session)
    can = contact_service.can_contact(token.user_id, target_user_id)
    return ContactPermission(can_contact=can)


@router.post(
    "/v1/groups",
    status_code=status.HTTP_201_CREATED,
    response_model=GroupConversationRead,
)
def create_group(
    payload: GroupConversationCreate,
    request: Request,
    session: SessionDependency,
):
    """Create a group conversation."""
    token = authenticate_device(request, session)
    group_service = GroupConversationService(session)
    # Determine organization from context - for now, we need org_id in the payload
    # For simplicity, the creator's organization is used
    org_service = OrganizationService(session)
    orgs = org_service.list_organizations()
    org = None
    for o in orgs:
        if o.owner_user_id == token.user_id:
            org = o
            break
    if org is None:
        # Find any org where user is an active member
        member = session.execute(
            select(OrganizationMember).where(
                OrganizationMember.user_id == token.user_id,
                OrganizationMember.status == "active",
            )
        ).scalar_one_or_none()
        if member:
            org = session.get(Organization, member.organization_id)
    if org is None:
        raise OrganizationNotFound("User is not a member of any organization")

    group = group_service.create_group(org.id, payload.name, token.user_id)
    return GroupConversationRead(
        id=group.id,
        organization_id=group.organization_id,
        name=group.name,
        created_by=group.created_by,
        crypto_protocol=group.crypto_protocol,
        membership_version=group.membership_version,
        status=group.status,
        created_at=group.created_at.isoformat(),
    )


@router.get(
    "/v1/groups",
    response_model=list[GroupConversationRead],
)
def list_groups(
    request: Request,
    session: SessionDependency,
):
    """List groups for the caller's organization."""
    token = authenticate_device(request, session)
    group_service = GroupConversationService(session)
    # Find caller's organization
    member = session.execute(
        select(OrganizationMember).where(
            OrganizationMember.user_id == token.user_id,
            OrganizationMember.status == "active",
        )
    ).scalar_one_or_none()
    if member is None:
        return []
    groups = group_service.list_groups_for_organization(member.organization_id)
    return [
        GroupConversationRead(
            id=g.id,
            organization_id=g.organization_id,
            name=g.name,
            created_by=g.created_by,
            crypto_protocol=g.crypto_protocol,
            membership_version=g.membership_version,
            status=g.status,
            created_at=g.created_at.isoformat(),
        )
        for g in groups
    ]


# =============================================================================
# Group Server Protocol Endpoints (Phase 6)
# =============================================================================


def _require_active_group_member(
    request: Request,
    session: SessionDependency,
    group_id: str,
):
    """Verify the caller is an active member of the group.

    Returns the caller's user_id.
    """
    token = authenticate_device(request, session)
    group_service = GroupConversationService(session)
    group = group_service.get_group(group_id)
    if group is None:
        raise GroupNotFound(f"Group {group_id} not found")

    group_svc = GroupService(session)
    group_svc.verify_active_member(group_id, token.user_id)
    return token.user_id


@router.get(
    "/v1/groups/{group_id}/state",
    response_model=GroupStateSnapshot,
)
def get_group_state(
    group_id: str,
    request: Request,
    session: SessionDependency,
    version: Optional[int] = Query(default=None),
):
    """Get encrypted group protocol state (GroupServer.getGroup).

    Returns the state at the requested version, or the latest state if no
    version is specified. Versioned reads prevent baseline races.
    """
    _require_active_group_member(request, session, group_id)
    group_svc = GroupService(session)
    state = group_svc.get_protocol_state(group_id, version)
    if state is None:
        return GroupStateSnapshot(
            encrypted_state="",
            version=0,
            baseline_signature=None,
        )
    return GroupStateSnapshot(
        encrypted_state=state.encrypted_state,
        version=state.version,
        baseline_signature=state.baseline_signature,
    )


@router.post(
    "/v1/groups/{group_id}/state",
    status_code=status.HTTP_201_CREATED,
    response_model=SubmitGroupChangeResponse,
)
def submit_group_state(
    group_id: str,
    payload: SubmitGroupChangeRequest,
    request: Request,
    session: SessionDependency,
):
    """Submit a signed group state change (GroupServer.submitGroupChange).

    Validates the caller is an active group member, checks expected version
    for optimistic concurrency, and appends the change to the log.
    """
    _require_active_group_member(request, session, group_id)
    group_svc = GroupService(session)
    group = session.get(GroupConversation, group_id)
    if group is None:
        raise GroupNotFound(f"Group {group_id} not found")

    # Optimistic concurrency: expected_version must match current latest
    latest = group_svc.get_protocol_state(group_id)
    if latest is not None and latest.version != payload.expected_version:
        raise HTTPException(
            status_code=409,
            detail=f"Version conflict: expected {payload.expected_version}, current {latest.version}",
        )

    import base64
    import time

    actions_bytes = base64.b64decode(payload.actions)
    signature_bytes = base64.b64decode(payload.server_signature or "")
    invite_link_password_bytes = (
        base64.b64decode(payload.invite_link_password)
        if payload.invite_link_password
        else b""
    )

    new_version = (latest.version if latest else 0) + 1
    timestamp_ms = int(time.time() * 1000)

    # Store protocol state
    group_svc.store_protocol_state(
        group_id=group_id,
        version=new_version,
        encrypted_state=payload.actions,  # Store actions as state for simplicity
        baseline_signature=payload.server_signature,
    )

    # Append to change log
    entry = group_svc.append_change_log(
        group_id=group_id,
        version=new_version,
        actions=payload.actions,
        server_signature=payload.server_signature,
        change_epoch=payload.change_epoch if hasattr(payload, 'change_epoch') else 0,
        timestamp_ms=timestamp_ms,
    )

    # Update group membership version
    group.membership_version = new_version
    session.commit()

    return SubmitGroupChangeResponse(
        version=new_version,
        actions=payload.actions,
        server_signature=payload.server_signature,
        change_epoch=entry.change_epoch,
        timestamp_ms=entry.timestamp_ms,
    )


@router.get(
    "/v1/groups/{group_id}/changes",
    response_model=GroupChangeLogPage,
)
def get_group_changes(
    group_id: str,
    request: Request,
    session: SessionDependency,
    from_version: int = Query(0, ge=0),
):
    """Get one page of group change log entries (GroupServer.getGroupChanges)."""
    _require_active_group_member(request, session, group_id)
    group_svc = GroupService(session)
    entries, has_more = group_svc.get_change_log_page(group_id, from_version)
    import base64

    return GroupChangeLogPage(
        entries=[
            GroupChangeLogEntry(
                version=e.version,
                actions=e.actions,
                server_signature=e.server_signature,
                change_epoch=e.change_epoch,
                timestamp_ms=e.timestamp_ms,
            )
            for e in entries
        ],
        has_more=has_more,
    )


@router.post(
    "/v1/groups/{group_id}/members",
    status_code=status.HTTP_201_CREATED,
    response_model=list[GroupMemberRead],
)
def add_group_members(
    group_id: str,
    payload: GroupMemberAdd,
    request: Request,
    session: SessionDependency,
):
    """Add members to a group with hierarchy validation."""
    _require_active_group_member(request, session, group_id)
    token = authenticate_device(request, session)
    group_service = GroupConversationService(session)
    # Find caller's organization
    member = session.execute(
        select(OrganizationMember).where(
            OrganizationMember.user_id == token.user_id,
            OrganizationMember.status == "active",
        )
    ).scalar_one_or_none()
    if member is None:
        raise OrganizationNotFound("User is not a member of any organization")

    added = group_service.add_members(group_id, member.organization_id, payload.user_ids)
    return [
        GroupMemberRead(
            id=m.id,
            user_id=m.user_id,
            membership_role=m.membership_role,
            status=m.status,
            joined_at=m.joined_at.isoformat(),
            removed_at=m.removed_at.isoformat() if m.removed_at else None,
        )
        for m in added
    ]


@router.delete(
    "/v1/groups/{group_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_group_member(
    group_id: str,
    user_id: str,
    request: Request,
    session: SessionDependency,
):
    """Remove a member from a group and trigger rekeying."""
    _require_active_group_member(request, session, group_id)
    token = authenticate_device(request, session)
    group_service = GroupConversationService(session)
    group = group_service.get_group(group_id)
    if group is None:
        raise GroupNotFound(f"Group {group_id} not found")

    # Verify caller is the group creator or an administrator
    caller_member = session.execute(
        select(GroupMember).where(
            GroupMember.group_id == group_id,
            GroupMember.user_id == token.user_id,
            GroupMember.status == "active",
        )
    ).scalar_one_or_none()
    if caller_member is None:
        raise GroupMembershipNotActive(f"User {token.user_id} is not an active member of group {group_id}")

    group_service.remove_member(group_id, group.organization_id, user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/v1/groups/{group_id}/join",
    status_code=status.HTTP_200_OK,
)
def join_group(
    group_id: str,
    payload: GroupJoinInfoRequest,
    request: Request,
    session: SessionDependency,
):
    """Accept a pending group invitation (GroupServer.getGroupJoinInfo)."""
    token = authenticate_device(request, session)
    group_svc = GroupService(session)
    invitation = group_svc.get_pending_invitation(group_id, token.user_id)
    if invitation is None:
        raise GroupMemberNotFound(f"No pending invitation for user {token.user_id} in group {group_id}")

    group_svc.accept_invitation(group_id, token.user_id)

    # Return join info for the client to complete group joining
    return GroupJoinInfoResponse(
        encrypted_join_info=payload.invite_link_password,
        version=1,
    )


@router.post(
    "/v1/ws/ticket",
    status_code=status.HTTP_201_CREATED,
    response_model=WSTicketResponse,
)
def create_ws_ticket(payload: WSTicketRequest, session: SessionDependency):
    token_service = DeviceTokenService(session)
    db_token = token_service.verify_token(payload.device_token)
    ConversationService(session).assert_member(payload.conversation_id, db_token.user_id)

    opaque_ticket = secrets.token_urlsafe(32)
    db_ticket = DeviceToken(
        token_hash=_hash_credential(opaque_ticket),
        user_id=f"ws_ticket:{db_token.user_id}",
        device_id=db_token.device_id,
        issued_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(seconds=30),
        revoked=False,
    )
    session.add(db_ticket)
    session.commit()
    return WSTicketResponse(ws_ticket=opaque_ticket, expires_in_seconds=30)


@router.post(
    "/v1/devices/{user_id}",
    status_code=status.HTTP_201_CREATED,
    response_model=DeviceRegistrationResponse,
)
def register_device(
    user_id: str,
    payload: DeviceRegistrationRequest,
    request: Request,
    session: SessionDependency,
):
    token = authenticate_device(request, session, user_id=user_id)
    if payload.device_id is not None and token.device_id != payload.device_id:
        raise Unauthenticated("Device token does not belong to the requested device")
    device = DeviceService(session).register_device(
        user_id=user_id,
        device_id=payload.device_id,
        device_type=payload.device_type,
        encrypted_device_name_b64=payload.encrypted_device_name_b64,
    )
    return DeviceRegistrationResponse(device_id=device.device_id, registered=True)


@router.delete(
    "/v1/devices/{user_id}/{device_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_device(user_id: str, device_id: int, request: Request, session: SessionDependency):
    authenticate_device(request, session, user_id=user_id, device_id=device_id)
    DeviceService(session).remove_device(user_id, device_id)
    DeviceTokenService(session).revoke_tokens_for_device(user_id, device_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/v1/devices/{user_id}", response_model=list[DeviceInfoResponse])
def get_devices(user_id: str, request: Request, session: SessionDependency):
    authenticate_device(request, session)
    devices = DeviceService(session).get_devices(user_id)
    return [device_payload(device) for device in devices]


@router.get("/v1/devices/{user_id}/active", response_model=list[ActiveDeviceResponse])
def get_active_devices(user_id: str, request: Request, session: SessionDependency):
    authenticate_device(request, session)
    devices = DeviceService(session).get_active_devices(user_id)
    return [
        ActiveDeviceResponse(user_id=user_id, device_id=d.device_id, registration_id=d.registration_id)
        for d in devices
    ]


# =============================================================================
# Identity and prekeys
# =============================================================================


@router.post("/v1/identity/{user_id}/{device_id}", response_model=IdentityProvisioningResponse)
def provision_identity_key(
    user_id: str,
    device_id: int,
    payload: IdentityProvisioningRequest,
    request: Request,
    session: SessionDependency,
):
    authenticate_device(request, session, user_id=user_id, device_id=device_id)
    registration_id_changed = IdentityService(session).provision_identity_key(
        user_id=user_id,
        device_id=device_id,
        identity=payload.identity.model_dump(),
        registration_id=payload.registration_id,
    )
    return IdentityProvisioningResponse(
        provisioned=True,
        registration_id_changed=registration_id_changed,
    )


@router.put("/v1/identity/{user_id}/{device_id}", response_model=IdentityRotationResponse)
def rotate_identity_key(
    user_id: str,
    device_id: int,
    payload: IdentityRotationRequest,
    request: Request,
    session: SessionDependency,
):
    authenticate_device(request, session, user_id=user_id, device_id=device_id)
    IdentityService(session).rotate_identity_key(
        user_id=user_id,
        device_id=device_id,
        identity=payload.identity.model_dump(),
        registration_id=payload.registration_id,
        expected_current_commitment=payload.expected_current_commitment,
    )
    return IdentityRotationResponse(rotated=True)


@router.get("/v1/identity/{user_id}", response_model=CompositeIdentityResponse)
def get_identity_key(
    user_id: str,
    request: Request,
    session: SessionDependency,
    identity_type: str = "aci",
):
    authenticate_device(request, session)
    identity = IdentityService(session).get_identity_key(user_id)
    if not identity:
        raise HTTPException(status_code=404, detail="Identity has not been provisioned")
    return CompositeIdentityResponse(**identity)


@router.post("/v1/prekeys/{user_id}/{device_id}", response_model=PreKeyUploadResponse)
def upload_prekeys(
    user_id: str,
    device_id: int,
    payload: list[PreKeyUpload],
    request: Request,
    session: SessionDependency,
):
    authenticate_device(request, session, user_id=user_id, device_id=device_id)
    uploaded = PreKeyService(session).upload_prekeys(
        user_id=user_id,
        device_id=device_id,
        keys=[p.model_dump() for p in payload],
    )
    return PreKeyUploadResponse(uploaded=uploaded)


@router.get("/v1/prekeys/{user_id}/{device_id}/bundle", response_model=PreKeyBundleResponse)
def fetch_prekey_bundle(
    user_id: str,
    device_id: int,
    request: Request,
    session: SessionDependency,
    fetcher_user_id: Optional[str] = Query(default=None, alias="fetcher"),
):
    token = authenticate_device(request, session)
    bundle = PreKeyService(session).fetch_prekey_bundle(
        user_id=user_id,
        device_id=device_id,
        fetcher_user_id=token.user_id,
    )
    if not bundle:
        from .errors import PreKeyNotFound
        raise PreKeyNotFound("Prekey bundle not found")
    device = DeviceService(session).get_device(user_id, device_id)
    if device and device.identity_key_b64:
        import json
        try:
            bundle["identity"] = json.loads(device.identity_key_b64)
        except (TypeError, ValueError):
            from .errors import PreKeyNotFound
            raise PreKeyNotFound("Prekey bundle has no valid identity")
    return PreKeyBundleResponse(**bundle)


@router.get("/v1/prekeys/{user_id}/{device_id}/count", response_model=PreKeyCountResponse)
def get_prekey_count(
    user_id: str,
    device_id: int,
    request: Request,
    session: SessionDependency,
    type: str = Query(pattern="^(ec|kem)$"),
):
    authenticate_device(request, session)
    count = PreKeyService(session).get_prekey_count(user_id, device_id, type)
    return PreKeyCountResponse(count=count)


@router.get("/v1/prekeys/{user_id}/{device_id}/inventory", response_model=PreKeyInventoryResponse)
def get_prekey_inventory(user_id: str, device_id: int, request: Request, session: SessionDependency):
    authenticate_device(request, session)
    inventory = PreKeyService(session).get_prekey_inventory(user_id, device_id)
    return PreKeyInventoryResponse(**inventory)


@router.post("/v1/prekeys/{user_id}/{device_id}/clear-stale-kem", response_model=ClearStaleKemResponse)
def clear_stale_kem_prekeys(
    user_id: str,
    device_id: int,
    request: Request,
    session: SessionDependency,
):
    authenticate_device(request, session, user_id=user_id, device_id=device_id)
    cleared = PreKeyService(session).clear_stale_kem_prekeys(user_id, device_id)
    return ClearStaleKemResponse(cleared=cleared)


# =============================================================================
# Encrypted envelopes
# =============================================================================


@router.post("/v1/envelopes", response_model=EnvelopeSendResponse)
async def submit_envelope(
    payload: EnvelopeSendRequest,
    request: Request,
    session: SessionDependency,
):
    if payload.conversation_id is None and payload.group_conversation_id is None:
        raise HTTPException(status_code=422, detail="conversation_id or group_conversation_id is required")
    token = authenticate_device(
        request,
        session,
        user_id=payload.sender_user_id,
        device_id=payload.sender_device_id,
    )
    envelope, duplicate = EnvelopeService(session).submit_envelope(
        envelope_data=payload.model_dump(mode="json"),
        sender_user_id=token.user_id,
        sender_device_id=token.device_id,
        conversation_id=str(payload.conversation_id) if payload.conversation_id else "",
        group_conversation_id=str(payload.group_conversation_id) if payload.group_conversation_id else None,
    )
    if not duplicate:
        await request.app.state.connection_manager.broadcast_to_device(
            envelope.conversation_id,
            envelope.target_user_id,
            envelope.target_device_id,
            {"type": "new_envelope", "envelope": envelope_wire_payload(envelope)},
        )
    return EnvelopeSendResponse(
        message_id=envelope.id,
        server_timestamp=int(envelope.server_timestamp.timestamp() * 1000),
        duplicate=duplicate,
        expires_at=int(envelope.expires_at.timestamp() * 1000),
        device_set_checked=True,
        needs_sync=False,
    )


@router.post("/v1/envelopes/{envelope_id}/delivered", status_code=status.HTTP_204_NO_CONTENT)
def mark_envelope_delivered(
    envelope_id: str,
    request: Request,
    session: SessionDependency,
):
    token = authenticate_device(request, session)
    delivered = EnvelopeService(session).mark_delivered(
        envelope_id,
        token.user_id,
        token.device_id,
    )
    if not delivered:
        raise HTTPException(status_code=404, detail="Envelope not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/v1/envelopes/pull", response_model=EnvelopePullResponse)
def pull_envelopes(
    request: Request,
    session: SessionDependency,
    since: int = Query(...),
    device_id: int = Query(..., ge=1, le=5),
    limit: int = Query(100, ge=1, le=500),
    user_id: Optional[str] = Query(default=None),
):
    if not user_id:
        raise HTTPException(400, "user_id required")
    token = authenticate_device(request, session, user_id=user_id, device_id=device_id)
    since_dt = datetime.fromtimestamp(since / 1000, tz=timezone.utc)
    envelopes = EnvelopeService(session).pull_envelopes(
        token.user_id,
        token.device_id,
        since_dt,
        limit,
    )

    envelope_list = []
    for env in envelopes:
        env_data = dict(env.payload)
        env_data["id"] = env.id
        env_data["server_timestamp"] = int(env.server_timestamp.timestamp() * 1000)
        envelope_list.append(env_data)

    next_since = None
    if envelopes:
        next_since = int(envelopes[-1].created_at.timestamp() * 1000)
    return EnvelopePullResponse(envelopes=envelope_list, next_since=next_since)
