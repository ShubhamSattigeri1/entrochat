# Hierarchical Messaging API Specification

**Date:** 2026-12-20  
**Status:** ✅ Backend routes implemented  
**Base path:** `/api/v1` (organization/group endpoints), `/api` (existing endpoints)

---

## 1. Authentication

All organization and group endpoints require device-token authentication via
`Authorization: Bearer <device_token>` header, obtained from
`POST /api/v1/auth/device-token`.

Boss-only endpoints additionally verify that the authenticated user is the
`owner_user_id` of the target organization.

---

## 2. Organization Endpoints

### 2.1 Create Organization

```
POST /api/v1/organizations
```

**Auth:** Device token (any authenticated device)

**Request:**
```json
{
  "name": "Acme Corp"
}
```

**Response (201):**
```json
{
  "id": "org-uuid",
  "name": "Acme Corp",
  "owner_user_id": "user-uuid",
  "status": "active",
  "created_at": "2026-12-20T00:00:00Z"
}
```

The caller becomes the root boss and a root membership is created automatically.

---

### 2.2 Get Organization Tree

```
GET /api/v1/organizations/{organization_id}/tree
```

**Auth:** Device token

**Response (200):**
```json
{
  "organization_id": "org-uuid",
  "organization_name": "Acme Corp",
  "root_user_id": "boss-uuid",
  "tree": {
    "member_id": "member-uuid",
    "user_id": "boss-uuid",
    "status": "active",
    "parent_member_id": null,
    "children": [
      {
        "member_id": "member-uuid",
        "user_id": "manager-uuid",
        "status": "active",
        "parent_member_id": "root-member-uuid",
        "children": [...]
      }
    ]
  }
}
```

---

### 2.3 List Members

```
GET /api/v1/organizations/{organization_id}/members
```

**Auth:** Device token

**Response (200):**
```json
[
  {
    "id": "member-uuid",
    "user_id": "user-uuid",
    "parent_member_id": "parent-member-uuid",
    "status": "active",
    "created_at": "2026-12-20T00:00:00Z"
  }
]
```

---

### 2.4 Add Member (Boss Only)

```
POST /api/v1/organizations/{organization_id}/members
```

**Auth:** Device token, must be organization owner

**Request:**
```json
{
  "user_id": "new-user-uuid",
  "parent_user_id": "parent-member-uuid"
}
```

**Response (201):** OrganizationMemberRead object

**Errors:**
- 403 NotOrganizationOwner — caller is not the boss
- 404 MemberNotFound — user or parent not found
- 409 MemberAlreadyExists — user already in org
- 422 SelfParenting / HierarchyCycle / CrossOrganizationParent / InvalidParent

---

### 2.5 Update Member (Boss Only)

```
PATCH /api/v1/organizations/{organization_id}/members/{member_id}
```

**Auth:** Device token, must be organization owner

**Request:**
```json
{
  "parent_user_id": "new-parent-uuid",
  "status": "active"
}
```

**Response (200):** OrganizationMemberRead object

---

### 2.6 Suspend Member (Boss Only)

```
POST /api/v1/organizations/{organization_id}/members/{member_id}/suspend
```

**Auth:** Device token, must be organization owner

**Response (200):** `{"status": "suspended"}`

Cannot suspend the root boss.

---

### 2.7 Reactivate Member (Boss Only)

```
POST /api/v1/organizations/{organization_id}/members/{member_id}/reactivate
```

**Auth:** Device token, must be organization owner

**Response (200):** `{"status": "active"}`

---

## 3. Contact Discovery

### 3.1 List Contactable Users

```
GET /api/v1/organizations/{organization_id}/contacts
```

**Auth:** Device token

**Response (200):**
```json
[
  {"user_id": "target-uuid", "status": "active"}
]
```

Returns members the caller is authorized to contact (ancestor-descendant,
both active).

---

### 3.2 Check Contact Permission

```
GET /api/v1/organizations/{organization_id}/contacts/{target_user_id}/permission
```

**Auth:** Device token

**Response (200):**
```json
{
  "can_contact": true
}
```

---

## 4. Group Endpoints

### 4.1 Create Group

```
POST /api/v1/groups
```

**Auth:** Device token

**Request:**
```json
{
  "name": "Engineering Team"
}
```

**Response (201):** GroupConversationRead object

The caller's organization is determined from their membership. The caller
becomes the group creator and first member.

---

### 4.2 List Groups

```
GET /api/v1/groups
```

**Auth:** Device token

**Response (200):** List of GroupConversationRead objects

---

### 4.3 Add Group Members (planned)

```
POST /api/v1/groups/{group_id}/members
```

Validates pairwise ancestor-descendant policy for all members.

### 4.4 Remove Group Member (planned)

```
DELETE /api/v1/groups/{group_id}/members/{user_id}
```

Increments membership_version; triggers group state rekeying.

---

## 5. Conversation Authorization

### 5.1 Create Conversation Between Two Users

```
POST /api/conversations/between
```

**Auth:** Device token

Contact authorization is enforced: if both participants are in the same
organization, they must be in an ancestor-descendant relationship.
Users not in any organization can converse freely (backward compatibility).

**Errors:**
- 403 ContactNotAuthorized — participants not authorized to contact each other

---

## 6. Error Responses

All errors follow the existing format:
```json
{
  "error": {
    "code": "contact_not_authorized",
    "detail": "..."
  }
}
```

| Code | HTTP Status | Meaning |
|------|-------------|---------|
| organization_not_found | 404 | Organization does not exist |
| not_organization_owner | 403 | Caller is not the org boss |
| member_not_found | 404 | Member not found in org |
| member_already_exists | 409 | User already in org |
| invalid_parent | 422 | Invalid parent assignment |
| hierarchy_cycle | 422 | Would create a cycle |
| self_parenting | 422 | User cannot be their own parent |
| cross_organization_parent | 422 | Parent in different org |
| contact_not_authorized | 403 | Ancestor-descendant rule violated |
| member_suspended | 403 | Member is suspended |
| member_removed | 410 | Member is removed |
| group_not_found | 404 | Group does not exist |
| group_membership_not_active | 403 | Group membership not active |
