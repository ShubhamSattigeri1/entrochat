import { useState } from 'react'
import {
  createOrganization,
} from '../api'
import type { Participant, DeviceInfo } from '../types'
import { HierarchyTree, ContactList, AddMemberForm, ContactPermissionCheck } from './OrganizationDashboard'

interface OrganizationScreenProps {
  participant: Participant
  device: DeviceInfo
  onOrganizationReady: (organizationId: string) => void
  onBack: () => void
}

export function OrganizationScreen({
  participant,
  device,
  onOrganizationReady,
  onBack,
}: OrganizationScreenProps) {
  const [step, setStep] = useState<'org' | 'dashboard'>('org')
  const [organizationId, setOrganizationId] = useState<string | null>(null)
  const [organizationName, setOrganizationName] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)

  const handleCreateOrg = async (name: string) => {
    setError(null)
    setLoading(true)
    try {
      const org = await createOrganization(name, device.deviceToken)
      setOrganizationId(org.id)
      setOrganizationName(org.name)
      setStep('dashboard')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to create organization')
    } finally {
      setLoading(false)
    }
  }

  const handleOrgSelected = (orgId: string) => {
    if (orgId === 'skip') {
      onOrganizationReady('skip')
      return
    }
    setOrganizationId(orgId)
    setStep('dashboard')
    onOrganizationReady(orgId)
  }

  if (step === 'org') {
    return (
      <div className="org-shell">
        <div className="org-header">
          <h2>Organization</h2>
          <button className="text-button back-button" onClick={onBack} type="button">
            ← Back
          </button>
        </div>

        <div className="org-hierarchy" style={{ padding: 0 }}>
          <div style={{ maxWidth: 500, margin: '0 auto' }}>
            <h3 style={{ margin: '0 0 20px', color: '#1b2232' }}>{participant.display_name}</h3>
            <p style={{ color: '#7b8597', marginBottom: 24 }}>
              Create an organization to manage your team hierarchy. You will become the root boss.
            </p>

            {error && <p className="form-error" role="alert">{error}</p>}

            <form
              onSubmit={(event) => {
                event.preventDefault()
                const input = event.target.elements.namedItem('org-name') as HTMLInputElement
                if (input.value.trim()) {
                  void handleCreateOrg(input.value.trim())
                }
              }}
              className="org-add-member-form"
            >
              <input
                name="org-name"
                type="text"
                placeholder="Organization name (e.g. Acme Corp)"
                required
              />
              <button
                type="submit"
                className="button button--primary"
                disabled={loading}
              >
                {loading ? 'Creating…' : 'Create Organization'}
              </button>
            </form>

            <p style={{ marginTop: 20, color: '#929bad', fontSize: 11 }}>
              Not ready?{' '}
              <button
                onClick={() => void handleOrgSelected('skip')}
                className="text-button"
                style={{ padding: 0, background: 'none', border: 'none', color: '#715bc2', cursor: 'pointer' }}
              >
                Skip organization (use without hierarchy)
              </button>
            </p>
          </div>
        </div>
      </div>
    )
  }

  return (
    <div className="org-shell">
      <div className="org-header">
        <button className="text-button back-button" onClick={onBack} type="button">
          ← Back
        </button>
        <h2>{organizationName}</h2>
      </div>

      <div className="org-hierarchy">
        <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 24 }}>
          <div>
            <HierarchyTree
              organizationId={organizationId!}
              deviceToken={device.deviceToken}
              onMemberAction={() => {
                // Refresh handled by HierarchyTree internally
              }}
            />
          </div>
          <div>
            <ContactList
              organizationId={organizationId!}
              deviceToken={device.deviceToken}
              onContactSelect={() => {
                // Contact selected - could open a direct conversation
              }}
            />
            <hr style={{ margin: '24px 0', border: '0', borderTop: '1px solid #e8ebf1' }} />
            <AddMemberForm
              organizationId={organizationId!}
              deviceToken={device.deviceToken}
              onMemberAdded={() => {
                // Form refreshes internally
              }}
            />
          </div>
        </div>

        <div style={{ marginTop: 24, padding: 16, background: '#f8f9fc', borderRadius: 8 }}>
          <p style={{ margin: '0 0 8', color: '#7b8597', fontSize: 11 }}>
            Contact permission check
          </p>
          <ContactPermissionCheck
            organizationId={organizationId!}
            deviceToken={device.deviceToken}
            targetUserId={participant.id}
          />
        </div>

        <div style={{ marginTop: 24, display: 'flex', gap: 12 }}>
          <button
            className="button button--primary"
            onClick={() => void handleOrgSelected(organizationId!)}
            disabled={loading}
          >
            Continue to Conversations
          </button>
        </div>
      </div>
    </div>
  )
}
