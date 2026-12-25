/**
 * GroupManagement screen - group creation, listing, and chat.
 *
 * Provides the full group E2EE workflow: create groups, add/remove members,
 * and send/receive encrypted group messages.
 */

import { useState, useCallback } from 'react'
import {
  listGroups,
  type GroupConversation,
} from '../api'
import { GroupList } from './GroupList'
import { GroupCreate } from './GroupCreate'
import { GroupChat } from './GroupChat'

interface GroupManagementProps {
  organizationId: string
  userId: string
  deviceToken: string
  deviceId: number
  onBack: () => void
}

export function GroupManagement({ organizationId, userId, deviceToken, deviceId, onBack }: GroupManagementProps) {
  const [view, setView] = useState<'list' | 'create' | 'chat'>('list')
  const [selectedGroup, setSelectedGroup] = useState<GroupConversation | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const loadGroups = useCallback(async () => {
    setLoading(true)
    setError(null)
    try {
      await listGroups(deviceToken)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load groups')
    } finally {
      setLoading(false)
    }
  }, [deviceToken])

  // loadGroups is called on mount via useEffect in GroupList
  void loadGroups

  const handleCreateGroup = async (groupId: string, groupName: string) => {
    setLoading(true)
    setError(null)
    try {
      const group: GroupConversation = {
        id: groupId,
        organization_id: organizationId,
        name: groupName,
        created_by: '',
        crypto_protocol: 'signal-sdk-v15',
        membership_version: 1,
        status: 'active',
        created_at: '',
      }
      setSelectedGroup(group)
      setView('chat')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create group')
    } finally {
      setLoading(false)
    }
  }

  const handleOpenGroup = (group: GroupConversation) => {
    setSelectedGroup(group)
    setView('chat')
  }

  if (loading) return <div className="org-loading">Loading…</div>
  if (error) return <div className="org-error">{error}</div>

  return (
    <div className="org-group-management">
      <div className="org-header">
        <button className="text-button back-button" onClick={onBack} type="button">
          ← Back
        </button>
        <h2>Groups</h2>
      </div>

      {view === 'list' && (
        <div className="org-group-list-view">
          <GroupList
            deviceToken={deviceToken}
            onGroupSelect={handleOpenGroup}
            onCreateGroup={() => setView('create')}
          />
        </div>
      )}

      {view === 'create' && (
        <div className="org-group-create-view">
          <button
            className="text-button back-button"
            onClick={() => setView('list')}
            type="button"
          >
            ← Back
          </button>
          <GroupCreate
            organizationId={organizationId}
            deviceToken={deviceToken}
            onGroupCreated={handleCreateGroup}
            onCancel={() => setView('list')}
          />
        </div>
      )}

      {view === 'chat' && selectedGroup && (
        <div className="org-group-chat-view">
          <button
            className="text-button back-button"
            onClick={() => setView('list')}
            type="button"
          >
            ← Back to Groups
          </button>
          <GroupChat
            group={selectedGroup}
            userId={userId}
            deviceToken={deviceToken}
            deviceId={deviceId}
            onMemberChange={() => {}}
          />
        </div>
      )}
    </div>
  )
}
