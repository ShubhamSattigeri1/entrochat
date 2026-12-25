# Hierarchical Messaging Architecture

**Date:** 2026-12-20  
**Status:** ✅ Phase 1-3 Complete  
**Scope:** EntroChat hierarchical organizational messaging extension

---

## 1. Overview

EntroChat extends its existing one-to-one E2EE messaging prototype with
organizational hierarchy support. Organizations form a tree structure where
each member has exactly one parent (except the root boss). Contact between
members is restricted to ancestor-descendant pairs only.

## 2. Existing Architecture (Preserved)

| Component | Technology | Role |
|-----------|-----------|------|
| Backend | FastAPI + SQLAlchemy + SQLite | REST API, WebSocket relay, device-token auth |
| Frontend | React 19 + TypeScript + Vite | SPA UI |
| E2EE SDK | @open-e2ee/signal-protocol-sdk v15.0.0 | Client-side PQXDH + Double Ratchet |
| Storage | IndexedDB (isolated per user) | Identity keys, prekeys, session state |
| Migrations | Alembic | Schema versioning |

No existing tables were modified. All changes are additive.

---

## 3. New Database Schema

### 3.1 organizations

| Column | Type | Constraints |
|--------|------|-------------|
| id | String(36) | PK, default new_id() |
| name | String(100) | NOT NULL |
| owner_user_id | String(36) | NOT NULL (root boss) |
| status | String(20) | NOT NULL, default "active" |
| created_at | DateTime(tz) | NOT NULL, default utc_now |

Indexes: `idx_organizations_owner`, `idx_organizations_status`

### 3.2 organization_members

| Column | Type | Constraints |
|--------|------|-------------|
| id | String(36) | PK, default new_id() |
| organization_id | String(36) | FK → organizations.id (CASCADE) |
| user_id | String(36) | NOT NULL |
| parent_member_id | String(36) | FK → organization_members.id (SET NULL) |
| status | String(20) | NOT NULL, default "active" |
| created_at | DateTime(tz) | NOT NULL |
| updated_at | DateTime(tz) | NOT NULL, onupdate utc_now |

Constraints:
- Unique (organization_id, user_id) — one membership per user per org
- Root member has `parent_member_id IS NULL`
- Non-root members must have a valid parent
- Parent must belong to same organization (service-level validation)
- No cycles (service-level validation in transaction)

Indexes: `idx_organization_members_org_user` (unique), `idx_organization_members_parent`, `idx_organization_members_status`

### 3.3 group_conversations

| Column | Type | Constraints |
|--------|------|-------------|
| id | String(36) | PK |
| organization_id | String(36) | FK → organizations.id (CASCADE) |
| name | String(100) | NOT NULL |
| created_by | String(36) | NOT NULL |
| crypto_protocol | String(50) | NOT NULL, default "signal-sdk-v15" |
| membership_version | Integer | NOT NULL, default 1 |
| created_at | DateTime(tz) | NOT NULL |
| status | String(20) | NOT NULL, default "active" |

### 3.4 group_members

| Column | Type | Constraints |
|--------|------|-------------|
| id | String(36) | PK |
| group_id | String(36) | FK → group_conversations.id (CASCADE) |
| user_id | String(36) | NOT NULL |
| membership_role | String(20) | NOT NULL, default "member" |
| status | String(20) | NOT NULL, default "active" |
| joined_at | DateTime(tz) | NOT NULL |
| removed_at | DateTime(tz) | NULLABLE |

---

## 4. Service Layer

### 4.1 OrganizationService

- `create_organization(name, owner_user_id)` — Creates org + root membership
- `get_organization(organization_id)` — Fetch by ID
- `add_member(organization_id, user_id, parent_user_id)` — Boss adds member with parent validation
- `list_organizations()` — List all orgs

### 4.2 HierarchyService

- `is_ancestor_of(org_id, ancestor_user_id, descendant_user_id)` — Tree traversal with cycle detection
- `validate_parent(org_id, child_user_id, parent_user_id, child_must_exist)` — Validates parent assignment
- `assign_parent(org_id, child_user_id, parent_user_id)` — Change a member's parent
- `suspend_member(org_id, user_id)` — Suspend (cannot suspend root)
- `reactivate_member(org_id, user_id)` — Reactivate
- `remove_member(org_id, user_id)` — Remove (blocked if active children exist)
- `get_organization_tree(org_id)` — Nested tree dict
- `list_members(org_id)` — List all members

### 4.3 ContactAuthorizationService

- `can_contact(actor_user_id, target_user_id)` — Bool: ancestor-descendant in same org, both active
- `require_can_contact(actor_user_id, target_user_id)` — Raises ContactNotAuthorized

Backward compatibility: users not in any organization can contact each other.

### 4.4 GroupConversationService

- `create_group(org_id, name, created_by)` — Create group + add creator as member
- `validate_group_membership_policy(org_id, user_ids)` — Pairwise ancestor-descendant check
- `add_members(group_id, org_id, user_ids)` — Add members with policy validation
- `remove_member(group_id, org_id, user_id)` — Remove + increment membership_version

---

## 5. API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| POST | `/api/v1/organizations` | Device token | Create org (caller = root boss) |
| GET | `/api/v1/organizations/{org_id}/tree` | Device token | Hierarchy tree |
| GET | `/api/v1/organizations/{org_id}/members` | Device token | List members |
| POST | `/api/v1/organizations/{org_id}/members` | Boss only | Add member |
| PATCH | `/api/v1/organizations/{org_id}/members/{member_id}` | Boss only | Update member |
| POST | `/api/v1/organizations/{org_id}/members/{member_id}/suspend` | Boss only | Suspend |
| POST | `/api/v1/organizations/{org_id}/members/{member_id}/reactivate` | Boss only | Reactivate |
| GET | `/api/v1/organizations/{org_id}/contacts` | Device token | Contactable users |
| GET | `/api/v1/organizations/{org_id}/contacts/{user_id}/permission` | Device token | Contact permission check |
| POST | `/api/v1/groups` | Device token | Create group |
| GET | `/api/v1/groups` | Device token | List caller's org groups |

Contact authorization is also enforced on `POST /api/conversations/between`.

---

## 6. Migration

New Alembic migration: `4a356666f6dc_add_organization_hierarchy_and_group_`

- Down-revision: `a4c2f8d91e07` (previous head)
- Additive only — no existing tables modified
- Fresh database upgrade and existing database upgrade both verified
- Downgrade supported (drops new tables in reverse order)

---

## 7. Frontend Integration Points

Existing frontend components preserved:
- `WelcomeScreen` — participant creation
- `DeviceRegistration` — device enrollment with enrollment token
- `ConversationHub` — conversation list
- `ChatScreen` — E2EE chat

New frontend components needed (Phase 4):
- Organization dashboard
- Hierarchy tree view
- Member profile
- Contact list with permission indicators
- Group creation and management

---

## 8. Trust Boundaries

| Component | Trust Level | Holds |
|-----------|------------|-------|
| Client Device | Trusted | Private keys, plaintext, group state |
| FastAPI Relay | Untrusted | Hashed tokens, org metadata, ciphertext |
| SQLite DB | Untrusted | Org hierarchy metadata, ciphertext envelopes |

The backend never sees private keys or message plaintext. Organization hierarchy
metadata (who reports to whom) is backend-visible by design.

---

## 9. Known Limitations

- Frontend hierarchy UI not yet implemented
- Group E2EE not yet implemented (feasibility confirmed via SDK v15)
- No audit log for management actions
- No rate limiting on org management endpoints
- Hierarchy traversal not benchmarked for very deep trees
