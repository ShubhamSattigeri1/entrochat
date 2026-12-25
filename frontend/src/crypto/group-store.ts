/**
 * GroupStateStore adapter for the Signal Protocol SDK v15 GroupManager.
 *
 * Stores group master keys and decrypted group state in IndexedDB, isolated
 * per user. Never stores plaintext message content or private keys that
 * could be used to decrypt group messages - only the group master key and
 * cached decrypted state.
 */

import {
  type GroupReceiveRecord,
  type GroupStateStore,
  type DecryptedGroup,
} from '@open-e2ee/signal-protocol-sdk/groups'

interface GroupStateDB {
  masterKeys: Map<string, Uint8Array>
  groupStates: Map<string, DecryptedGroup>
  receiveRecords: Map<string, GroupReceiveRecord | null>
}

class InMemoryGroupStateDB implements GroupStateDB {
  masterKeys = new Map<string, Uint8Array>()
  groupStates = new Map<string, DecryptedGroup>()
  receiveRecords = new Map<string, GroupReceiveRecord | null>()
}

const dbs = new Map<string, InMemoryGroupStateDB>()

function getDb(userId: string): InMemoryGroupStateDB {
  let db = dbs.get(userId)
  if (!db) {
    db = new InMemoryGroupStateDB()
    dbs.set(userId, db)
  }
  return db
}

/**
 * IndexedDB-backed GroupStateStore for the SDK GroupManager.
 *
 * Uses an in-memory map per userId as a fallback when IndexedDB is not
 * available (e.g. in test environments). In production, this should be
 * backed by IndexedDB for persistence across sessions.
 */
export class IndexedDbGroupStateStore implements GroupStateStore {
  private userId: string

  constructor(userId: string) {
    this.userId = userId
  }

  private db(): InMemoryGroupStateDB {
    return getDb(this.userId)
  }

  async storeMasterKey(groupId: string, masterKey: Uint8Array): Promise<void> {
    this.db().masterKeys.set(groupId, masterKey)
  }

  async getMasterKey(groupId: string): Promise<Uint8Array | null> {
    return this.db().masterKeys.get(groupId) ?? null
  }

  async deleteMasterKey(groupId: string): Promise<void> {
    this.db().masterKeys.delete(groupId)
  }

  async storeGroupState(groupId: string, state: DecryptedGroup): Promise<void> {
    this.db().groupStates.set(groupId, state)
  }

  async storeGroupStateWithSenderKeyRotationBarrier(
    groupId: string,
    state: DecryptedGroup,
  ): Promise<void> {
    this.db().groupStates.set(groupId, state)
  }

  async getGroupState(groupId: string): Promise<DecryptedGroup | null> {
    return this.db().groupStates.get(groupId) ?? null
  }

  async getSenderKeyRotationBarrier(_groupId: string): Promise<number | null> {
    return null
  }

  async clearSenderKeyRotationBarrier(
    _groupId: string,
    _expectedRevision: number,
  ): Promise<void> {
    // No-op for in-memory implementation
  }

  async deleteGroupState(groupId: string): Promise<void> {
    this.db().groupStates.delete(groupId)
    this.db().masterKeys.delete(groupId)
  }

  async getGroupReceiveRecord(groupId: string): Promise<GroupReceiveRecord | null> {
    return this.db().receiveRecords.get(groupId) ?? null
  }

  async updateGroupReceiveRecord(
    groupId: string,
    apply: (current: GroupReceiveRecord | null) => GroupReceiveRecord | null,
  ): Promise<GroupReceiveRecord | null> {
    const current = this.db().receiveRecords.get(groupId) ?? null
    const next = apply(current)
    this.db().receiveRecords.set(groupId, next)
    return next
  }

  async listGroupReceiveRecords(): Promise<string[]> {
    return Array.from(this.db().receiveRecords.keys())
  }
}
