export interface Participant {
  id: string
  display_name: string
  created_at: string
  enrollment_token?: string
}

export interface ParticipantSummary {
  id: string
  display_name: string
}

export interface Conversation {
  id: string
  created_at: string
  participants: ParticipantSummary[]
  join_token?: string | null
}

export interface ChatMessage {
  id: string
  conversation_id: string
  sender_id: string
  sender_display_name: string
  client_message_id: string
  content: string
  created_at: string
}

export type ConnectionStatus =
  | 'connecting'
  | 'connected'
  | 'reconnecting'
  | 'disconnected'

export interface DeviceInfo {
  deviceId: number
  deviceToken: string
  expiresAt?: number
}

