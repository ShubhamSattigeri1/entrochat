import { IndexedDbSignalProtocolStore } from '@open-e2ee/signal-protocol-sdk/local/store/web';

/**
 * Creates an isolated IndexedDB store for a specific user identity.
 *
 * The SDK's `indexedDbStore()` factory hard-codes the database name
 * `signal-protocol-storage`, which would cause multiple users to share
 * one database and clobber each other's identity keys, prekeys, and
 * SESAME device records. This function constructs the adapter directly
 * and overrides the private `dbName` and `storeIdentity` fields before
 * `initialize()` so each identity gets its own database.
 */
export async function createIsolatedStore(databaseName: string): Promise<IndexedDbSignalProtocolStore> {
  const store = new IndexedDbSignalProtocolStore();
  // The adapter reads these fields when `initialize()` opens the database.
  // They are declared `private readonly` in the SDK's type definitions,
  // but are ordinary instance fields at runtime.
  const configurable = store as unknown as { dbName: string; storeIdentity: string };
  configurable.dbName = databaseName;
  configurable.storeIdentity = databaseName;
  await store.initialize();
  return store;
}

/**
 * Generates a database name for a user.
 */
export function getUserDatabaseName(userId: string): string {
  return `entrochat-${userId}`;
}