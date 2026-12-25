"""Group E2EE protocol tests (Phase 6).

Tests the backend GroupService for group protocol state management.
These tests verify that the backend:
- Stores and retrieves encrypted group protocol state (opaque blobs)
- Enforces version sequencing for change log entries
- Validates group membership for protocol operations
- Never decrypts group content
- Enforces hierarchy authorization for group membership
"""

from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from entrochat.messaging.main import create_app
from entrochat.messaging.models import GroupMember, GroupConversation
from entrochat.messaging.services import (
    OrganizationService,
    HierarchyService,
    GroupConversationService,
    GroupService,
    ParticipantService,
)
from entrochat.messaging.errors import (
    GroupNotFound,
    GroupMembershipNotActive,
    ContactNotAuthorized,
    MemberNotFound,
    OrganizationNotFound,
)


@pytest.fixture
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def setup_org_with_members(session):
    """Build an org with the test hierarchy and return (org_id, user_ids)."""
    names = ["Root Boss", "Manager A", "Manager B", "Employee C", "Employee D"]
    participants = {}
    for name in names:
        participants[name] = ParticipantService(session).create(name)

    org_service = OrganizationService(session)
    org = org_service.create_organization("Test Corp", participants["Root Boss"].id)

    hierarchy = HierarchyService(session)
    org_service.add_member(org.id, participants["Manager A"].id, participants["Root Boss"].id)
    org_service.add_member(org.id, participants["Manager B"].id, participants["Root Boss"].id)
    org_service.add_member(org.id, participants["Employee C"].id, participants["Manager A"].id)
    org_service.add_member(org.id, participants["Employee D"].id, participants["Manager B"].id)

    return org.id, participants


# =============================================================================
# Group creation tests
# =============================================================================


def test_group_creation_succeeds(client: TestClient) -> None:
    """An active organization member can create a group."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Engineering Team", boss_id)

        assert group.name == "Engineering Team"
        assert group.organization_id == org_id
        assert group.created_by == boss_id
        assert group.status == "active"
        assert group.membership_version == 1


# =============================================================================
# Group protocol state storage tests
# =============================================================================


def test_store_and_retrieve_protocol_state(client: TestClient) -> None:
    """Encrypted group protocol state can be stored and retrieved."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Test Group", boss_id)

        group_svc = GroupService(session)
        state = group_svc.store_protocol_state(
            group_id=group.id,
            version=1,
            encrypted_state="base64-encrypted-state",
            baseline_signature="base64-signature",
        )

        assert state.version == 1
        assert state.encrypted_state == "base64-encrypted-state"
        assert state.baseline_signature == "base64-signature"

        # Retrieve latest
        retrieved = group_svc.get_protocol_state(group.id)
        assert retrieved is not None
        assert retrieved.version == 1
        assert retrieved.encrypted_state == "base64-encrypted-state"

        # Retrieve specific version
        retrieved_v1 = group_svc.get_protocol_state(group.id, version=1)
        assert retrieved_v1 is not None
        assert retrieved_v1.version == 1


def test_protocol_state_version_uniqueness(client: TestClient) -> None:
    """Each group can have only one protocol state per version."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Test Group", boss_id)

        group_svc = GroupService(session)
        group_svc.store_protocol_state(
            group_id=group.id,
            version=1,
            encrypted_state="state-v1",
        )

        # Overwrite version 1
        group_svc.store_protocol_state(
            group_id=group.id,
            version=1,
            encrypted_state="state-v1-updated",
        )

        retrieved = group_svc.get_protocol_state(group.id)
        assert retrieved is not None
        assert retrieved.encrypted_state == "state-v1-updated"


# =============================================================================
# Group change log tests
# =============================================================================


def test_append_and_retrieve_change_log(client: TestClient) -> None:
    """Group change log entries can be appended and retrieved."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Test Group", boss_id)

        group_svc = GroupService(session)
        entry1 = group_svc.append_change_log(
            group_id=group.id,
            version=1,
            actions="base64-actions-1",
            server_signature="base64-sig-1",
            change_epoch=1,
            timestamp_ms=1000,
        )
        entry2 = group_svc.append_change_log(
            group_id=group.id,
            version=2,
            actions="base64-actions-2",
            server_signature="base64-sig-2",
            change_epoch=1,
            timestamp_ms=2000,
        )

        entries, has_more = group_svc.get_change_log_page(group.id, from_version=0)
        assert len(entries) == 2
        assert entries[0].version == 1
        assert entries[1].version == 2
        assert has_more is False


def test_change_log_pagination(client: TestClient) -> None:
    """Change log pagination works correctly."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Test Group", boss_id)

        group_svc = GroupService(session)
        for i in range(5):
            group_svc.append_change_log(
                group_id=group.id,
                version=i + 1,
                actions=f"actions-{i}",
                server_signature=f"sig-{i}",
                change_epoch=1,
                timestamp_ms=1000 + i,
            )

        # Page 1: versions 1-3
        entries, has_more = group_svc.get_change_log_page(group.id, from_version=0, page_size=3)
        assert len(entries) == 3
        assert has_more is True
        assert entries[0].version == 1
        assert entries[2].version == 3

        # Page 2: versions 4-5
        entries, has_more = group_svc.get_change_log_page(group.id, from_version=3, page_size=3)
        assert len(entries) == 2
        assert has_more is False
        assert entries[0].version == 4
        assert entries[1].version == 5


# =============================================================================
# Group membership hierarchy validation tests
# =============================================================================


def test_group_membership_ancestor_descendant_required(client: TestClient) -> None:
    """Group members must satisfy the ancestor-descendant relationship."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id
        mgr_a_id = participants["Manager A"].id
        mgr_b_id = participants["Manager B"].id
        emp_c_id = participants["Employee C"].id
        emp_d_id = participants["Employee D"].id

        group_service = GroupConversationService(session)

        # ALLOWED: Boss + Manager A (ancestor-descendant)
        group = group_service.create_group(org_id, "Allowed Group", boss_id)
        group_service.add_members(group.id, org_id, [mgr_a_id])

        # ALLOWED: Manager A + Employee C (ancestor-descendant)
        group2 = group_service.create_group(org_id, "Allowed Group 2", mgr_a_id)
        group_service.add_members(group2.id, org_id, [emp_c_id])

        # DENIED: Manager A + Manager B (siblings)
        group3 = group_service.create_group(org_id, "Denied Group", mgr_a_id)
        try:
            group_service.add_members(group3.id, org_id, [mgr_b_id])
            assert False, "Should have raised ContactNotAuthorized"
        except ContactNotAuthorized:
            pass

        # DENIED: Employee C + Employee D (separate branches)
        group4 = group_service.create_group(org_id, "Denied Group 2", emp_c_id)
        try:
            group_service.add_members(group4.id, org_id, [emp_d_id])
            assert False, "Should have raised ContactNotAuthorized"
        except ContactNotAuthorized:
            pass


def test_group_add_member_validates_active_membership(client: TestClient) -> None:
    """Suspended members cannot be added to groups."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id
        emp_c_id = participants["Employee C"].id

        group_service = GroupConversationService(session)
        hierarchy = HierarchyService(session)

        group = group_service.create_group(org_id, "Test Group", boss_id)

        # Suspend Employee C
        hierarchy.suspend_member(org_id, emp_c_id)

        # Cannot add suspended member
        try:
            group_service.add_members(group.id, org_id, [emp_c_id])
            assert False, "Should have raised MemberNotFound"
        except MemberNotFound:
            pass


# =============================================================================
# Group member removal tests
# =============================================================================


def test_group_member_removal(client: TestClient) -> None:
    """A member can be removed from a group."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id
        emp_c_id = participants["Employee C"].id

        group_service = GroupConversationService(session)
        group = group_service.create_group(org_id, "Test Group", boss_id)
        group_service.add_members(group.id, org_id, [emp_c_id])

        # Verify both are members
        members = session.execute(
            select(GroupMember).where(GroupMember.group_id == group.id)
        ).scalars().all()
        assert len(members) == 2

        # Remove Employee C
        group_service.remove_member(group.id, org_id, emp_c_id)

        # Verify Employee C is removed
        removed = session.execute(
            select(GroupMember).where(
                GroupMember.group_id == group.id,
                GroupMember.user_id == emp_c_id,
            )
        ).scalar_one_or_none()
        assert removed is not None
        assert removed.status == "removed"
        assert removed.removed_at is not None

        # Verify membership version incremented (create=1, add=2, remove=3)
        group_after = session.get(GroupConversation, group.id)
        assert group_after.membership_version == 3


# =============================================================================
# Group invitation tests
# =============================================================================


def test_group_invitation_flow(client: TestClient) -> None:
    """Group invitations can be created, retrieved, and accepted."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id
        emp_c_id = participants["Employee C"].id

        group_service = GroupConversationService(session)
        group_svc = GroupService(session)

        group = group_service.create_group(org_id, "Test Group", boss_id)

        # Create invitation
        invitation = group_svc.create_invitation(
            group_id=group.id,
            invitee_user_id=emp_c_id,
            inviter_user_id=boss_id,
        )
        assert invitation.status == "pending"

        # Retrieve pending invitation
        pending = group_svc.get_pending_invitation(group.id, emp_c_id)
        assert pending is not None
        assert pending.status == "pending"

        # Accept invitation
        group_svc.accept_invitation(group.id, emp_c_id)

        # Verify no longer pending
        pending_after = group_svc.get_pending_invitation(group.id, emp_c_id)
        assert pending_after is None


# =============================================================================
# Group active member verification tests
# =============================================================================


def test_verify_active_member(client: TestClient) -> None:
    """verify_active_member returns the member for active users."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_id, participants = setup_org_with_members(session)
        boss_id = participants["Root Boss"].id
        emp_c_id = participants["Employee C"].id

        group_service = GroupConversationService(session)
        group_svc = GroupService(session)

        group = group_service.create_group(org_id, "Test Group", boss_id)
        group_service.add_members(group.id, org_id, [emp_c_id])

        # Active member verification
        member = group_svc.verify_active_member(group.id, boss_id)
        assert member is not None
        assert member.user_id == boss_id

        member_c = group_svc.verify_active_member(group.id, emp_c_id)
        assert member_c is not None
        assert member_c.user_id == emp_c_id

        # Non-member raises GroupMembershipNotActive
        stranger = ParticipantService(session).create("Stranger")
        try:
            group_svc.verify_active_member(group.id, stranger.id)
            assert False, "Should have raised GroupMembershipNotActive"
        except GroupMembershipNotActive:
            pass


# =============================================================================
# API-level integration tests
# =============================================================================

def _enroll_participant_via_api(client: TestClient, name: str) -> dict:
    """Create a participant via the API and return the participant with enrollment token."""
    response = client.post("/api/participants", json={"display_name": name})
    assert response.status_code == 201, response.text
    return response.json()


def _enroll_device(client: TestClient, user_id: str, enrollment_token: str, device_id: int = 1) -> str:
    """Enroll a device and return the device token."""
    response = client.post(
        "/api/v1/auth/device-token",
        json={"user_id": user_id, "device_id": device_id, "credentials": {"enrollment_token": enrollment_token}},
    )
    assert response.status_code == 201, response.text
    return response.json()["device_token"]


def _api_create_org_and_members(client: TestClient) -> dict:
    """Create an organization with boss and members via API. Returns context dict."""
    # Create boss participant
    boss = _enroll_participant_via_api(client, "Root Boss")
    boss_token = _enroll_device(client, boss["id"], boss["enrollment_token"])

    # Create organization (boss becomes owner)
    resp = client.post(
        "/api/v1/organizations",
        json={"name": "Test Org"},
        headers={"Authorization": f"Bearer {boss_token}"},
    )
    assert resp.status_code == 201, resp.text
    org = resp.json()

    # Create manager A participant
    mgr_a = _enroll_participant_via_api(client, "Manager A")
    mgr_a_token = _enroll_device(client, mgr_a["id"], mgr_a["enrollment_token"])

    # Create manager B participant (sibling of manager A)
    mgr_b = _enroll_participant_via_api(client, "Manager B")
    mgr_b_token = _enroll_device(client, mgr_b["id"], mgr_b["enrollment_token"])

    # Boss adds Manager A as member
    resp = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_id": mgr_a["id"], "parent_user_id": boss["id"]},
        headers={"Authorization": f"Bearer {boss_token}"},
    )
    assert resp.status_code == 201, resp.text

    # Boss adds Manager B as member (sibling of Manager A)
    resp = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_id": mgr_b["id"], "parent_user_id": boss["id"]},
        headers={"Authorization": f"Bearer {boss_token}"},
    )
    assert resp.status_code == 201, resp.text

    # Create employee C participant
    emp_c = _enroll_participant_via_api(client, "Employee C")
    emp_c_token = _enroll_device(client, emp_c["id"], emp_c["enrollment_token"])

    # Boss adds Employee C under Manager A
    resp = client.post(
        f"/api/v1/organizations/{org['id']}/members",
        json={"user_id": emp_c["id"], "parent_user_id": mgr_a["id"]},
        headers={"Authorization": f"Bearer {boss_token}"},
    )
    assert resp.status_code == 201, resp.text

    return {
        "org": org,
        "boss": boss,
        "boss_token": boss_token,
        "mgr_a": mgr_a,
        "mgr_a_token": mgr_a_token,
        "mgr_b": mgr_b,
        "mgr_b_token": mgr_b_token,
        "emp_c": emp_c,
        "emp_c_token": emp_c_token,
    }

    return {
        "org": org,
        "boss": boss,
        "boss_token": boss_token,
        "mgr_a": mgr_a,
        "mgr_a_token": mgr_a_token,
        "emp_c": emp_c,
        "emp_c_token": emp_c_token,
    }


def test_api_create_group_endpoint(client: TestClient) -> None:
    """POST /api/v1/groups creates a group for an authenticated user."""
    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test API Group"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["name"] == "Test API Group"
    assert data["created_by"] == ctx["boss"]["id"]
    assert data["status"] == "active"


def test_api_list_groups(client: TestClient) -> None:
    """GET /api/v1/groups lists groups for the caller's organization."""
    ctx = _api_create_org_and_members(client)

    # Create two groups
    client.post("/api/v1/groups", json={"name": "Group 1"}, headers={"Authorization": f"Bearer {ctx['boss_token']}"})
    client.post("/api/v1/groups", json={"name": "Group 2"}, headers={"Authorization": f"Bearer {ctx['boss_token']}"})

    response = client.get("/api/v1/groups", headers={"Authorization": f"Bearer {ctx['boss_token']}"})
    assert response.status_code == 200, response.text
    groups = response.json()
    assert len(groups) == 2
    group_names = {g["name"] for g in groups}
    assert "Group 1" in group_names
    assert "Group 2" in group_names


def test_api_get_group_state_empty(client: TestClient) -> None:
    """GET /api/v1/groups/{group_id}/state returns empty when no protocol state."""
    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Group State"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    response = client.get(
        f"/api/v1/groups/{group_id}/state",
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] == 0
    assert data["encrypted_state"] == ""


def test_api_submit_group_state(client: TestClient) -> None:
    """POST /api/v1/groups/{group_id}/state submits protocol state."""
    import base64

    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Group State"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    # Submit protocol state
    fake_state = base64.b64encode(b"fake-encrypted-state").decode()
    fake_sig = base64.b64encode(b"fake-signature").decode()

    response = client.post(
        f"/api/v1/groups/{group_id}/state",
        json={
            "expected_version": 0,
            "actions": fake_state,
            "server_signature": fake_sig,
        },
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["version"] == 1
    assert data["actions"] == fake_state
    assert data["server_signature"] == fake_sig

    # Retrieve the stored state
    response = client.get(
        f"/api/v1/groups/{group_id}/state",
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["version"] == 1
    assert data["encrypted_state"] == fake_state


def test_api_get_group_changes(client: TestClient) -> None:
    """GET /api/v1/groups/{group_id}/changes returns change log."""
    import base64

    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Group Changes"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    # Submit multiple changes
    for i in range(3):
        fake_state = base64.b64encode(f"state-{i}".encode()).decode()
        fake_sig = base64.b64encode(f"sig-{i}".encode()).decode()
        client.post(
            f"/api/v1/groups/{group_id}/state",
            json={
                "expected_version": i,
                "actions": fake_state,
                "server_signature": fake_sig,
            },
            headers={"Authorization": f"Bearer {ctx['boss_token']}"},
        )

    # Get all changes
    response = client.get(
        f"/api/v1/groups/{group_id}/changes?from_version=0",
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 200, response.text
    data = response.json()
    assert len(data["entries"]) == 3
    assert data["entries"][0]["version"] == 1
    assert data["entries"][1]["version"] == 2
    assert data["entries"][2]["version"] == 3
    assert data["has_more"] is False


def test_api_add_group_members(client: TestClient) -> None:
    """POST /api/v1/groups/{group_id}/members adds members."""
    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Add Members"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    # Add Employee C as member
    response = client.post(
        f"/api/v1/groups/{group_id}/members",
        json={"user_ids": [ctx["emp_c"]["id"]]},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert len(data) == 1
    assert data[0]["user_id"] == ctx["emp_c"]["id"]


def test_api_add_group_members_sibling_rejected(client: TestClient) -> None:
    """POST /api/v1/groups/{group_id}/members rejects siblings."""
    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Sibling Reject"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    # First add Manager A (child of boss) - succeeds because boss and Manager A are ancestor-descendant
    client.post(
        f"/api/v1/groups/{group_id}/members",
        json={"user_ids": [ctx["mgr_a"]["id"]]},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )

    # Now try to add Manager B (sibling of Manager A) - should fail because
    # Manager A and Manager B are siblings (both children of boss)
    response = client.post(
        f"/api/v1/groups/{group_id}/members",
        json={"user_ids": [ctx["mgr_b"]["id"]]},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 403, response.text


def test_api_remove_group_member(client: TestClient) -> None:
    """DELETE /api/v1/groups/{group_id}/members/{user_id} removes member."""
    ctx = _api_create_org_and_members(client)

    response = client.post(
        "/api/v1/groups",
        json={"name": "Test Remove Member"},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 201, response.text
    group_id = response.json()["id"]

    # Add Employee C first
    client.post(
        f"/api/v1/groups/{group_id}/members",
        json={"user_ids": [ctx["emp_c"]["id"]]},
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )

    # Remove Employee C
    response = client.delete(
        f"/api/v1/groups/{group_id}/members/{ctx['emp_c']['id']}",
        headers={"Authorization": f"Bearer {ctx['boss_token']}"},
    )
    assert response.status_code == 204, response.text
