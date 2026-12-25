"""Organization hierarchy and contact authorization tests (Phase 2+).

Tests cover:
- Organization creation and root boss assignment
- Boss-only member creation with parent assignment
- Unauthorized account creation rejection
- Valid parent assignment
- Cross-organization parent rejection
- Self-parenting rejection
- Cycle prevention
- Deep hierarchy traversal
- Suspension and reactivation
- Reporting relationship changes
- Contact authorization (ancestor-descendant)
"""

from uuid import uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import select

from entrochat.messaging.main import create_app
from entrochat.messaging.models import OrganizationMember
from entrochat.messaging.services import (
    OrganizationService,
    HierarchyService,
    ContactAuthorizationService,
    ParticipantService,
)
from entrochat.messaging.errors import (
    SelfParenting,
    CrossOrganizationParent,
    HierarchyCycle,
    MemberNotFound,
    MemberAlreadyExists,
    MemberSuspended,
    MemberRemoved,
    Unauthenticated,
)


@pytest.fixture
def client():
    app = create_app("sqlite://")
    with TestClient(app) as test_client:
        yield test_client


def setup_hierarchy(session):
    """Build the example hierarchy and return (org_service, hierarchy, contact, ids).

    Hierarchy:
      Root Boss
      ├── Manager A
      │   ├── Employee C
      │   │   └── Employee E
      │   └── Employee F
      └── Manager B
          ├── Employee D
          └── Employee G
    """
    names = ["Root Boss", "Manager A", "Manager B", "Employee C",
             "Employee D", "Employee E", "Employee F", "Employee G"]
    participants = {}
    for name in names:
        participants[name] = ParticipantService(session).create(name)

    org_service = OrganizationService(session)
    org = org_service.create_organization("Example Corp", participants["Root Boss"].id)

    hierarchy = HierarchyService(session)
    contact = ContactAuthorizationService(session)

    # Add members with parents (boss is root, already added by create_organization)
    org_service.add_member(org.id, participants["Manager A"].id, participants["Root Boss"].id)
    org_service.add_member(org.id, participants["Manager B"].id, participants["Root Boss"].id)
    org_service.add_member(org.id, participants["Employee C"].id, participants["Manager A"].id)
    org_service.add_member(org.id, participants["Employee D"].id, participants["Manager B"].id)
    org_service.add_member(org.id, participants["Employee E"].id, participants["Employee C"].id)
    org_service.add_member(org.id, participants["Employee F"].id, participants["Manager A"].id)
    org_service.add_member(org.id, participants["Employee G"].id, participants["Manager B"].id)

    return org_service, hierarchy, contact, org, participants


# =============================================================================
# Organization creation tests
# =============================================================================


def test_organization_creation_and_root_boss(client: TestClient) -> None:
    """Creating an organization makes the owner the root boss."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        assert org.name == "Acme Corp"
        assert org.owner_user_id == alice.id
        assert org.status == "active"

        # Root member exists with no parent
        root = session.execute(
            select(OrganizationMember).where(
                OrganizationMember.organization_id == org.id,
                OrganizationMember.parent_member_id.is_(None),
            )
        ).scalar_one()
        assert root.user_id == alice.id
        assert root.status == "active"


def test_add_member_and_assign_parent(client: TestClient) -> None:
    """Boss can add members and assign reporting managers."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")
        carol = ParticipantService(session).create("Carol Employee")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)

        # Alice adds Bob as her direct report
        org_service.add_member(org.id, bob.id, alice.id)
        # Alice adds Carol under Bob
        org_service.add_member(org.id, carol.id, bob.id)

        tree = hierarchy.get_organization_tree(org.id)
        assert tree["root_user_id"] == alice.id
        assert len(tree["tree"]["children"]) == 1  # Bob
        assert tree["tree"]["children"][0]["user_id"] == bob.id
        assert len(tree["tree"]["children"][0]["children"]) == 1  # Carol


def test_self_parenting_rejected(client: TestClient) -> None:
    """A member cannot be their own parent."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        with pytest.raises(SelfParenting):
            hierarchy.assign_parent(org.id, alice.id, alice.id)


def test_cross_organization_parent_rejected(client: TestClient) -> None:
    """A member cannot have a parent from a different organization."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Boss")

        org_service = OrganizationService(session)
        org_a = org_service.create_organization("Org A", alice.id)
        org_b = org_service.create_organization("Org B", bob.id)

        hierarchy = HierarchyService(session)
        # Bob is in Org B, cannot be parent of Alice in Org A
        with pytest.raises(CrossOrganizationParent):
            hierarchy.validate_parent(org_a.id, alice.id, bob.id)


def test_cycle_prevention(client: TestClient) -> None:
    """Assigning a descendant as parent creates a cycle and is rejected."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")
        carol = ParticipantService(session).create("Carol Employee")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        org_service.add_member(org.id, bob.id, alice.id)
        org_service.add_member(org.id, carol.id, bob.id)

        # Trying to make Alice a child of Carol would create a cycle
        with pytest.raises(HierarchyCycle):
            hierarchy.assign_parent(org.id, alice.id, carol.id)


def test_deep_hierarchy_traversal(client: TestClient) -> None:
    """Ancestor-descendant check works for deep hierarchies with siblings."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        # Build: Boss -> M1 -> E1 -> E2 -> E3 -> E4 (chain)
        # Plus M2 -> E5 (sibling branch under Boss)
        names = ["Boss", "M1", "M2", "E1", "E2", "E3", "E4", "E5"]
        participants = {}
        for name in names:
            participants[name] = ParticipantService(session).create(name)

        org_service = OrganizationService(session)
        org = org_service.create_organization("Deep Corp", participants["Boss"].id)

        hierarchy = HierarchyService(session)
        # Main chain: Boss -> M1 -> E1 -> E2 -> E3 -> E4
        org_service.add_member(org.id, participants["M1"].id, participants["Boss"].id)
        org_service.add_member(org.id, participants["E1"].id, participants["M1"].id)
        org_service.add_member(org.id, participants["E2"].id, participants["E1"].id)
        org_service.add_member(org.id, participants["E3"].id, participants["E2"].id)
        org_service.add_member(org.id, participants["E4"].id, participants["E3"].id)
        # Sibling branch: Boss -> M2 -> E5
        org_service.add_member(org.id, participants["M2"].id, participants["Boss"].id)
        org_service.add_member(org.id, participants["E5"].id, participants["M2"].id)

        contact = ContactAuthorizationService(session)

        # Boss can contact E4 (ancestor of distant descendant)
        assert contact.can_contact(participants["Boss"].id, participants["E4"].id)

        # E4 can contact Boss (descendant contacting ancestor)
        assert contact.can_contact(participants["E4"].id, participants["Boss"].id)

        # E1 can contact E2 (direct subordinate)
        assert contact.can_contact(participants["E1"].id, participants["E2"].id)

        # Siblings (M1 and M2 are both children of Boss) cannot contact each other
        assert not contact.can_contact(participants["M1"].id, participants["M2"].id)

        # Separate branches (E4 under M1, E5 under M2) cannot contact each other
        assert not contact.can_contact(participants["E4"].id, participants["E5"].id)

        # Self contact denied
        assert not contact.can_contact(participants["Boss"].id, participants["Boss"].id)


def test_suspend_and_reactivate(client: TestClient) -> None:
    """Boss can suspend and reactivate members."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        org_service.add_member(org.id, bob.id, alice.id)

        contact = ContactAuthorizationService(session)

        # Bob can contact Alice before suspension
        assert contact.can_contact(bob.id, alice.id)

        # Alice suspends Bob
        hierarchy.suspend_member(org.id, bob.id)

        # Bob can no longer contact anyone
        assert not contact.can_contact(bob.id, alice.id)
        assert not contact.can_contact(alice.id, bob.id)

        # Alice reactivates Bob
        hierarchy.reactivate_member(org.id, bob.id)

        # Bob can contact again
        assert contact.can_contact(bob.id, alice.id)


def test_cannot_suspend_root_boss(client: TestClient) -> None:
    """Root boss cannot be suspended."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        with pytest.raises(Unauthenticated):
            hierarchy.suspend_member(org.id, alice.id)


def test_cannot_remove_member_with_children(client: TestClient) -> None:
    """Cannot remove a manager with active children (would orphan them)."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")
        carol = ParticipantService(session).create("Carol Employee")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        org_service.add_member(org.id, bob.id, alice.id)
        org_service.add_member(org.id, carol.id, bob.id)

        # Cannot remove Bob because Carol is his child
        with pytest.raises(Unauthenticated):
            hierarchy.remove_member(org.id, bob.id)


def test_contact_authorization_all_relationships(client: TestClient) -> None:
    """Comprehensive contact authorization test for all relationship types."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        _, hierarchy, contact, org, participants = setup_hierarchy(session)

        # ALLOWED
        assert contact.can_contact(participants["Root Boss"].id, participants["Manager A"].id)
        assert contact.can_contact(participants["Root Boss"].id, participants["Employee E"].id)
        assert contact.can_contact(participants["Manager A"].id, participants["Employee C"].id)
        assert contact.can_contact(participants["Employee C"].id, participants["Employee E"].id)
        assert contact.can_contact(participants["Employee E"].id, participants["Employee C"].id)
        assert contact.can_contact(participants["Manager A"].id, participants["Root Boss"].id)

        # DENIED - siblings
        assert not contact.can_contact(participants["Manager A"].id, participants["Manager B"].id)
        assert not contact.can_contact(participants["Employee C"].id, participants["Employee D"].id)
        assert not contact.can_contact(participants["Employee F"].id, participants["Employee G"].id)

        # DENIED - separate branches
        assert not contact.can_contact(participants["Employee C"].id, participants["Employee D"].id)
        assert not contact.can_contact(participants["Employee E"].id, participants["Employee G"].id)

        # DENIED - self
        assert not contact.can_contact(participants["Root Boss"].id, participants["Root Boss"].id)


def test_cannot_contact_suspended_member(client: TestClient) -> None:
    """Suspended members cannot be contacted."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        hierarchy = HierarchyService(session)
        org_service.add_member(org.id, bob.id, alice.id)

        contact = ContactAuthorizationService(session)
        assert contact.can_contact(alice.id, bob.id)

        hierarchy.suspend_member(org.id, bob.id)

        assert not contact.can_contact(alice.id, bob.id)
        assert not contact.can_contact(bob.id, alice.id)


def test_duplicate_membership_rejected(client: TestClient) -> None:
    """Adding the same user to an organization twice is rejected."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        alice = ParticipantService(session).create("Alice Boss")
        bob = ParticipantService(session).create("Bob Manager")

        org_service = OrganizationService(session)
        org = org_service.create_organization("Acme Corp", alice.id)

        org_service.add_member(org.id, bob.id, alice.id)

        # Bob is already a member; adding again should fail
        with pytest.raises(MemberAlreadyExists):
            org_service.add_member(org.id, bob.id, alice.id)


def test_hierarchy_service_instantiation(client: TestClient) -> None:
    """Smoke test: hierarchy services can be instantiated and used."""
    app = client.app
    database = app.state.database

    with database.session() as session:
        org_service = OrganizationService(session)
        hierarchy = HierarchyService(session)
        contact = ContactAuthorizationService(session)

        assert org_service is not None
        assert hierarchy is not None
        assert contact is not None

        orgs = org_service.list_organizations()
        assert orgs == []
