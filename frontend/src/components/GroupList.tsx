/**
 * GroupList component - displays the user's groups.
 */

import { useEffect, useState } from 'react'
import { listGroups } from '../api'
import type { GroupConversation } from '../api'

interface GroupListProps {
  deviceToken: string
  onGroupSelect: (group: GroupConversation) => void
  onCreateGroup: () => void
}

export function GroupList({ deviceToken, onGroupSelect, onCreateGroup }: GroupListProps) {
  const [groups, setGroups] = useState<GroupConversation[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    setLoading(true)
    listGroups(deviceToken)
      .then((gs) => setGroups(gs))
      .catch((err) => setError(err instanceof Error ? err.message : 'Failed to load groups'))
      .finally(() => setLoading(false))
  }, [deviceToken])

  if (loading) return <div className="org-loading">Loading groups…</div>
  if (error) return <div className="org-error">{error}</div>

  return (
    <div className="org-group-list">
      <h3>Groups</h3>
      {groups.length === 0 && (
        <p className="muted">No groups yet. Create one to start encrypted group messaging.</p>
      )}
      <ul className="org-group-items">
        {groups.map((g) => (
          <li
            key={g.id}
            className="org-group-item"
            onClick={() => onGroupSelect(g)}
          >
            <span className="org-group-avatar">{g.name[0]?.toUpperCase()}</span>
            <span className="org-group-name">{g.name}</span>
            <span className={`org-group-status org-group-status--${g.status}`}>{g.status}</span>
          </li>
        ))}
      </ul>
      <button
        className="button button--primary"
        onClick={onCreateGroup}
      >
        Create Group
      </button>
    </div>
  )
}
