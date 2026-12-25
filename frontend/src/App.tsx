import { useEffect, useState } from 'react'
import { ApiError, createParticipant, getConversation } from './api'
import { ChatScreen } from './components/ChatScreen'
import { ConversationHub } from './components/ConversationHub'
import { WelcomeScreen } from './components/WelcomeScreen'
import { DeviceRegistration } from './components/DeviceRegistration'
import { OrganizationScreen } from './components/OrganizationScreen'
import { GroupManagement } from './components/GroupManagement'
import type { Conversation, DeviceInfo, Participant } from './types'
import './App.css'

const PARTICIPANT_STORAGE_KEY = 'entrochat.participant'
const DEVICE_STORAGE_KEY = 'entrochat.device'
const ORGANIZATION_STORAGE_KEY = 'entrochat.organization'
const ACTIVE_CONVERSATION_STORAGE_KEY = 'entrochat.activeConversationId'
const GROUP_STORAGE_KEY = 'entrochat.group'

function loadParticipant(): Participant | null {
  try {
    const saved = localStorage.getItem(PARTICIPANT_STORAGE_KEY)
    if (!saved) return null
    const value = JSON.parse(saved) as Partial<Participant>
    if (
      typeof value.id === 'string' &&
      typeof value.display_name === 'string' &&
      typeof value.created_at === 'string'
    ) return value as Participant
  } catch {
    localStorage.removeItem(PARTICIPANT_STORAGE_KEY)
  }
  return null
}

function loadDevice(): DeviceInfo | null {
  try {
    const saved = localStorage.getItem(DEVICE_STORAGE_KEY)
    if (!saved) return null
    const value = JSON.parse(saved) as Partial<DeviceInfo>
    if (typeof value.deviceId !== 'number' || typeof value.deviceToken !== 'string') return null
    if (value.expiresAt !== undefined && value.expiresAt <= Date.now()) return null
    return value as DeviceInfo
  } catch {
    localStorage.removeItem(DEVICE_STORAGE_KEY)
    return null
  }
}

function App() {
  const [participant, setParticipant] = useState<Participant | null>(loadParticipant)
  const [device, setDevice] = useState<DeviceInfo | null>(loadDevice)
  const [organizationId, setOrganizationId] = useState<string | null>(
    () => localStorage.getItem(ORGANIZATION_STORAGE_KEY) || null,
  )
  const [activeGroupId, setActiveGroupId] = useState<string | null>(
    () => localStorage.getItem(GROUP_STORAGE_KEY) || null,
  )
  const [conversation, setConversation] = useState<Conversation | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [restoringConversation, setRestoringConversation] = useState(
    () => Boolean(localStorage.getItem(ACTIVE_CONVERSATION_STORAGE_KEY)),
  )

  useEffect(() => {
    if (!participant || !device || conversation) {
      setRestoringConversation(false)
      return
    }
    const conversationId = localStorage.getItem(ACTIVE_CONVERSATION_STORAGE_KEY)
    if (!conversationId) {
      setRestoringConversation(false)
      return
    }
    let active = true
    setRestoringConversation(true)
    getConversation(conversationId, device.deviceToken)
      .then((restored) => {
        if (active) setConversation(restored)
      })
      .catch((reason: unknown) => {
        if (!active) return
        localStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY)
        if (reason instanceof ApiError && reason.status === 401) {
          localStorage.removeItem(DEVICE_STORAGE_KEY)
          setDevice(null)
        } else {
          setError(reason instanceof Error ? reason.message : 'Could not restore conversation.')
        }
      })
      .finally(() => {
        if (active) setRestoringConversation(false)
      })
    return () => {
      active = false
    }
  }, [participant, device, conversation])

  async function handleCreateParticipant(displayName: string) {
    setLoading(true)
    setError(null)
    try {
      const created = await createParticipant(displayName)
      localStorage.setItem(PARTICIPANT_STORAGE_KEY, JSON.stringify(created))
      localStorage.removeItem(DEVICE_STORAGE_KEY)
      localStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY)
      setParticipant(created)
      setDevice(null)
      setConversation(null)
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not create participant.')
    } finally {
      setLoading(false)
    }
  }

  function handleSwitchIdentity() {
    localStorage.removeItem(PARTICIPANT_STORAGE_KEY)
    localStorage.removeItem(DEVICE_STORAGE_KEY)
    localStorage.removeItem(ORGANIZATION_STORAGE_KEY)
    localStorage.removeItem(GROUP_STORAGE_KEY)
    localStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY)
    setParticipant(null)
    setDevice(null)
    setOrganizationId(null)
    setActiveGroupId(null)
    setConversation(null)
  }

  function handleLeaveConversation() {
    localStorage.removeItem(ACTIVE_CONVERSATION_STORAGE_KEY)
    setConversation(null)
  }

  function handleOpenConversation(opened: Conversation) {
    localStorage.setItem(ACTIVE_CONVERSATION_STORAGE_KEY, opened.id)
    setConversation(opened)
  }

  function handleDeviceRegistrationComplete(
    deviceId: number,
    deviceToken: string,
    expiresInSeconds: number,
  ) {
    const deviceInfo = {
      deviceId,
      deviceToken,
      expiresAt: Date.now() + expiresInSeconds * 1000,
    }
    localStorage.setItem(DEVICE_STORAGE_KEY, JSON.stringify(deviceInfo))
    setDevice(deviceInfo)
  }

  function handleOrganizationReady(orgId: string) {
    localStorage.setItem(ORGANIZATION_STORAGE_KEY, orgId)
    setOrganizationId(orgId)
  }

  function handleGroupBack() {
    localStorage.removeItem(GROUP_STORAGE_KEY)
    setActiveGroupId(null)
  }

  if (!participant) {
    return (
      <WelcomeScreen
        error={error}
        loading={loading}
        onCreateIdentity={handleCreateParticipant}
      />
    )
  }

  if (!device) {
    return (
      <DeviceRegistration
        participant={participant}
        onComplete={handleDeviceRegistrationComplete}
        onBack={handleSwitchIdentity}
      />
    )
  }

  if (!organizationId) {
    return (
      <OrganizationScreen
        participant={participant}
        device={device!}
        onOrganizationReady={handleOrganizationReady}
        onBack={handleSwitchIdentity}
      />
    )
  }

  if (activeGroupId) {
    // Find the group in the list - for now, render GroupManagement which loads groups
    return (
      <GroupManagement
        organizationId={organizationId}
        userId={participant.id}
        deviceToken={device.deviceToken}
        deviceId={device.deviceId}
        onBack={handleGroupBack}
      />
    )
  }

  if (conversation) {
    return (
      <ChatScreen
        key={`${conversation.id}:${participant.id}`}
        conversation={conversation}
        onLeft={handleLeaveConversation}
        participant={participant}
        device={device}
      />
    )
  }

  if (restoringConversation) {
    return <main className="app-shell"><p className="muted">Restoring conversation…</p></main>
  }

  return (
    <ConversationHub
      onOpen={handleOpenConversation}
      onSwitchIdentity={handleSwitchIdentity}
      participant={participant}
      deviceToken={device.deviceToken}
    />
  )
}

export default App
