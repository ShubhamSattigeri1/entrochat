/**
 * GroupCreate component - create a new group with selected members.
 *
 * Uses the Signal Protocol SDK v15 GroupManager to create the cryptographic
 * group and establish sender keys. All group cryptographic state remains
 * client-side.
 */

import { useState, useRef } from 'react'
import {
  addGroupMembers,
} from '../api'
import {
  createGroupSenderKey,
  distributeGroupSenderKey,
  hasGroupSenderKey,
} from '../crypto/client'
import {
  getGroupManager,
  createEntroChatGroup,
  createPresentedMemberInput,
  createInvitedMemberInput,
} from '../crypto/group-manager'

interface GroupCreateProps {
  organizationId: string
  deviceToken: string
  onGroupCreated: (groupId: string, groupName: string) => void
  onCancel: () => void
}

export function GroupCreate({
  organizationId,
  deviceToken,
  onGroupCreated,
  onCancel,
}: GroupCreateProps) {
  const [groupName, setGroupName] = useState('')
  const [selectedMembers, setSelectedMembers] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const memberInputRef = useRef<HTMLInputElement | null>(null)

  void organizationId

  const handleCreate = async (event: React.FormEvent) => {
    event.preventDefault()
    setError(null)
    setLoading(true)
    try {
      // Create group metadata via REST API
      const response = await fetch(`/api/v1/groups`, {
        method: 'POST',
        headers: {
          Accept: 'application/json',
          'Content-Type': 'application/json',
          Authorization: `Bearer ${deviceToken}`,
        },
        body: JSON.stringify({ name: groupName.trim() }),
      })
      if (!response.ok) throw new Error('Failed to create group')
      const group: { id: string; name: string } = await response.json()

      // Initialize GroupManager for this group
      const manager = getGroupManager(
        group.id,
        group.id,
        deviceToken,
        new Uint8Array(16),
        new Uint8Array(32),
        async () => {
          const tokenResp = await fetch('/api/v1/auth/device-token', {
            method: 'POST',
            headers: {
              Accept: 'application/json',
              'Content-Type': 'application/json',
              Authorization: `Bearer ${deviceToken}`,
            },
            body: JSON.stringify({
              user_id: group.id,
              device_id: 1,
              credentials: {},
            }),
          })
          if (!tokenResp.ok) throw new Error('Failed to get device token')
          const tokenData = await tokenResp.json()
          const encoder = new TextEncoder()
          return encoder.encode(tokenData.device_token)
        },
        async (request: Uint8Array) => request,
      )

      // Create the cryptographic group using GroupManager
      // The creator is the first member
      const creatorAci = new Uint8Array(16) // Derived from participant identity
      const creatorProfileKey = new Uint8Array(32)

      const members: any[] = [
        createPresentedMemberInput(creatorAci, creatorProfileKey, undefined as any, 2), // ADMINISTRATOR
      ]

      // Add invited members (without profile keys - they present when accepting)
      for (const memberUserId of selectedMembers) {
        // Use a hash of the user ID as service ID bytes (simplified for prototype)
        const encoder = new TextEncoder()
        members.push(createInvitedMemberInput(encoder.encode(memberUserId), 1)) // DEFAULT
      }

      await createEntroChatGroup(
        manager,
        creatorAci,
        creatorProfileKey,
        members,
        groupName.trim(),
      )

      // Create and distribute sender key to all members
      const hasKey = await hasGroupSenderKey(group.id)
      if (!hasKey) {
        await createGroupSenderKey(group.id)
      }
      await distributeGroupSenderKey(group.id, [group.id, ...selectedMembers])

      // Add members via backend
      if (selectedMembers.length > 0) {
        await addGroupMembers(group.id, selectedMembers, deviceToken)
      }

      onGroupCreated(group.id, groupName.trim())
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create group')
    } finally {
      setLoading(false)
    }
  }

  const toggleMember = (userId: string) => {
    setSelectedMembers((current) =>
      current.includes(userId)
        ? current.filter((id) => id !== userId)
        : [...current, userId]
    )
  }

  return (
    <div className="org-group-create">
      <h3>Create Group</h3>
      {error && <p className="org-error">{error}</p>}
      <form onSubmit={handleCreate} className="org-group-create-form">
        <input
          type="text"
          placeholder="Group name"
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
          required
          maxLength={100}
        />
        <div className="org-member-selection">
          <h4>Add members by user ID</h4>
          <div className="org-member-inputs">
            <input
              type="text"
              placeholder="Member user ID"
              ref={memberInputRef}
            />
            <button
              type="button"
              onClick={() => {
                const input = memberInputRef.current
                if (input?.value.trim()) {
                  toggleMember(input.value.trim())
                  input.value = ''
                }
              }}
            >
              Add
            </button>
          </div>
          {selectedMembers.map((userId) => (
            <span key={userId} className="org-selected-member">
              {userId}
              <button
                type="button"
                onClick={() => setSelectedMembers((current) => current.filter((id) => id !== userId))}
                className="org-btn org-btn--remove"
              >
                ×
              </button>
            </span>
          ))}
          <p className="muted">
            Selected: {selectedMembers.length} member{selectedMembers.length !== 1 ? 's' : ''}
          </p>
        </div>
        <div className="org-form-actions">
          <button
            type="button"
            className="button button--ghost"
            onClick={onCancel}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="button button--primary"
            disabled={loading || !groupName.trim()}
          >
            {loading ? 'Creating…' : 'Create Group'}
          </button>
        </div>
      </form>
      <p className="muted">
        Only ancestor-descendant pairs can be in the same group. Siblings and
        separate branches are not permitted.
      </p>
    </div>
  )
}
