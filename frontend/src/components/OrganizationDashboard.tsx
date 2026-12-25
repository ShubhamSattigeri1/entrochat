import { useState, useEffect, useCallback } from 'react'
import {
  getOrganizationTree,
  listOrganizationMembers,
  listContacts,
  checkContactPermission,
  addOrganizationMember,
  suspendOrganizationMember,
  reactivateOrganizationMember,
} from '../api'
import type { OrganizationMember, OrganizationTree, ContactPermission } from '../api'

interface HierarchyTreeProps {
  organizationId: string
  deviceToken: string
  onMemberAction?: (userId: string, action: string) => void
}

export function HierarchyTree({ organizationId, deviceToken, onMemberAction }: HierarchyTreeProps) {
  const [tree, setTree] = useState<OrganizationTree | null>(null)
  const [members, setMembers] = useState<OrganizationMember[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  const loadData = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      const [treeData, memberList] = await Promise.all([
        getOrganizationTree(organizationId, deviceToken),
        listOrganizationMembers(organizationId, deviceToken),
      ])
      setTree(treeData)
      setMembers(memberList)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load organization data')
    } finally {
      setLoading(false)
    }
  }, [organizationId, deviceToken])

  useEffect(() => {
    loadData()
  }, [loadData])

  const handleSuspend = async (userId: string) => {
    try {
      const member = members.find(m => m.user_id === userId)
      if (!member) return
      await suspendOrganizationMember(organizationId, member.id, deviceToken)
      await loadData()
      onMemberAction?.(userId, 'suspended')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to suspend member')
    }
  }

  const handleReactivate = async (userId: string) => {
    try {
      const member = members.find(m => m.user_id === userId)
      if (!member) return
      await reactivateOrganizationMember(organizationId, member.id, deviceToken)
      await loadData()
      onMemberAction?.(userId, 'reactivated')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to reactivate member')
    }
  }

  if (loading) {
    return <div className="org-loading">Loading organization…</div>
  }
  if (error) {
    return <div className="org-error">{error}</div>
  }
  if (!tree) return null

  return (
    <div className="org-hierarchy">
      <div className="org-header">
        <h2>{tree.organization_name}</h2>
        <span className={`org-status org-status--${tree.tree.status}`}>{tree.tree.status}</span>
      </div>

      {error && <p className="org-error">{error}</p>}

      <div className="org-tree-container">
        <div className="org-node org-node--root">
          <span className="org-avatar">{tree.root_user_id[0]?.toUpperCase()}</span>
          <span className="org-user-id">{tree.root_user_id}</span>
          <span className="org-role">ROOT BOSS</span>
        </div>
        {renderTreeNode(tree.tree)}
      </div>

      <div className="org-members">
        <h3>Members ({members.length})</h3>
        <ul className="org-member-list">
          {members.map((m) => (
            <li key={m.id} className="org-member-item">
              <span className="org-member-avatar">{m.user_id[0]?.toUpperCase()}</span>
              <span className="org-member-id">{m.user_id}</span>
              <span className={`org-member-status org-member-status--${m.status}`}>{m.status}</span>
              <div className="org-member-actions">
                {m.status === 'active' && (
                  <button
                    className="org-btn org-btn--suspend"
                    onClick={() => handleSuspend(m.user_id)}
                    disabled={m.user_id === tree.root_user_id}
                    title={m.user_id === tree.root_user_id ? 'Cannot suspend root boss' : 'Suspend member'}
                  >
                    Suspend
                  </button>
                )}
                {m.status === 'suspended' && (
                  <button
                    className="org-btn org-btn--reactivate"
                    onClick={() => handleReactivate(m.user_id)}
                    title="Reactivate member"
                  >
                    Reactivate
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

function renderTreeNode(node: OrganizationTree['tree']): React.ReactNode {
  if (!node.children || node.children.length === 0) return null

  return (
    <ul className="org-children">
      {node.children.map((child) => (
        <li key={child.member_id} className="org-node">
          <span className="org-avatar">{child.user_id[0]?.toUpperCase()}</span>
          <span className="org-user-id">{child.user_id}</span>
          <span className={`org-node-status org-node-status--${child.status}`}>{child.status}</span>
          {renderTreeNode(child)}
        </li>
      ))}
    </ul>
  )
}

interface ContactListProps {
  organizationId: string
  deviceToken: string
  onContactSelect?: (userId: string) => void
}

export function ContactList({ organizationId, deviceToken, onContactSelect }: ContactListProps) {
  const [contacts, setContacts] = useState<Array<{ user_id: string; status: string }>>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    listContacts(organizationId, deviceToken)
      .then((c) => setContacts(c))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load contacts'))
      .finally(() => setLoading(false))
  }, [organizationId, deviceToken])

  if (loading) return <div className="org-loading">Loading contacts…</div>
  if (error) return <div className="org-error">{error}</div>

  return (
    <div className="org-contact-list">
      <h3>Permitted Contacts ({contacts.length})</h3>
      <ul className="org-contact-items">
        {contacts.map((c) => (
          <li
            key={c.user_id}
            className={`org-contact-item org-contact--${c.status}`}
            onClick={() => onContactSelect?.(c.user_id)}
          >
            <span className="org-contact-avatar">{c.user_id[0]?.toUpperCase()}</span>
            <span className="org-contact-id">{c.user_id}</span>
            <span className={`org-contact-status org-contact-status--${c.status}`}>{c.status}</span>
          </li>
        ))}
      </ul>
    </div>
  )
}

interface AddMemberFormProps {
  organizationId: string
  deviceToken: string
  onMemberAdded?: () => void
}

export function AddMemberForm({ organizationId, deviceToken, onMemberAdded }: AddMemberFormProps) {
  const [userId, setUserId] = useState('')
  const [parentUserId, setParentUserId] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleSubmit = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    setLoading(true)
    try {
      await addOrganizationMember(organizationId, {
        user_id: userId.trim(),
        parent_user_id: parentUserId.trim() || undefined,
      }, deviceToken)
      onMemberAdded?.()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to add member')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="org-add-member">
      <h3>Add Member</h3>
      {error && <p className="org-error">{error}</p>}
      <form onSubmit={handleSubmit} className="org-add-member-form">
        <input
          type="text"
          placeholder="New member user ID"
          value={userId}
          onChange={(e) => setUserId(e.target.value)}
          required
        />
        <input
          type="text"
          placeholder="Parent member user ID (optional)"
          value={parentUserId}
          onChange={(e) => setParentUserId(e.target.value)}
        />
        <button type="submit" className="org-btn" disabled={loading}>
          {loading ? 'Adding…' : 'Add Member'}
        </button>
      </form>
    </div>
  )
}

interface ContactPermissionCheckProps {
  organizationId: string
  deviceToken: string
  targetUserId: string
}

export function ContactPermissionCheck({
  organizationId,
  deviceToken,
  targetUserId,
}: ContactPermissionCheckProps) {
  const [permission, setPermission] = useState<ContactPermission | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setLoading(true)
    checkContactPermission(organizationId, targetUserId, deviceToken)
      .then(setPermission)
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to check permission'))
      .finally(() => setLoading(false))
  }, [organizationId, deviceToken, targetUserId])

  if (loading) return <div className="org-loading">Checking…</div>
  if (error) return <div className="org-error">{error}</div>
  if (!permission) return null

  return (
    <div className={`org-permission org-permission--${permission.can_contact ? 'allowed' : 'denied'}`}>
      {permission.can_contact
        ? '✓ Contact permitted'
        : '✗ Contact not permitted (not an ancestor-descendant pair)'}
    </div>
  )
}
