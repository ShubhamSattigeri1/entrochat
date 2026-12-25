import { test, expect } from '@playwright/test';
import { setupVerifiedSession, sendAndExpectDecryption } from './helpers';

/**
 * Independent storage.
 *
 * The two identities must not share a database, a record cipher key, or
 * identity key material. The test reads both databases directly through the
 * SDK store API and through raw IndexedDB.
 */
test.describe('Phase 11A independent storage', () => {
  test('Alice and Bob use separate databases with separate keys', async ({ page }) => {
    await setupVerifiedSession(page);
    await sendAndExpectDecryption(page, 'alice', 'bob', 'Isolation probe');
    await sendAndExpectDecryption(page, 'bob', 'alice', 'Isolation probe reply');

    const report = await page.evaluate(async () => {
      const w = window as any;

      const open = async (name: string) => w.openIsolatedStore(name);

      const aliceStore = await open('entrochat-alice-poc');
      const bobStore = await open('entrochat-bob-poc');

      const aliceIdentity = await aliceStore.getIdentityKey('aci');
      const bobIdentity = await bobStore.getIdentityKey('aci');
      const aliceDbKey = await aliceStore.getDatabaseKey();
      const bobDbKey = await bobStore.getDatabaseKey();

      // The composite identity carries canonical base64 public keys.
      const toBase64 = (value: unknown): string => {
        if (typeof value === 'string') return value;
        if (value instanceof Uint8Array) return btoa(String.fromCharCode(...Array.from(value)));
        if (value instanceof ArrayBuffer) return btoa(String.fromCharCode(...Array.from(new Uint8Array(value))));
        return String(value);
      };

      // Raw scan of the object stores.
      const rawScan = async (name: string) => {
        const db = await new Promise<IDBDatabase>((resolve, reject) => {
          const request = indexedDB.open(name);
          request.onsuccess = () => resolve(request.result);
          request.onerror = () => reject(request.error);
        });
        const stores = Array.from(db.objectStoreNames);
        const counts: Record<string, number> = {};
        for (const storeName of stores) {
          counts[storeName] = await new Promise<number>((resolve, reject) => {
            const tx = db.transaction(storeName, 'readonly');
            const request = tx.objectStore(storeName).count();
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
          });
        }
        // The identity record is stored encrypted; compare the raw bytes.
        const rawIdentity = await new Promise<unknown>((resolve, reject) => {
          const tx = db.transaction('identity', 'readonly');
          const request = tx.objectStore('identity').get('keyPair:aci');
          request.onsuccess = () => resolve(request.result);
          request.onerror = () => reject(request.error);
        });
        const rawDbKey = await new Promise<unknown>((resolve, reject) => {
          const tx = db.transaction('metadata', 'readonly');
          const request = tx.objectStore('metadata').get('databaseKey');
          request.onsuccess = () => resolve(request.result);
          request.onerror = () => reject(request.error);
        });
        db.close();
        return { stores, counts, rawIdentity, rawDbKey };
      };

      const aliceRaw = await rawScan('entrochat-alice-poc');
      const bobRaw = await rawScan('entrochat-bob-poc');

      const bytesEqual = (a: Uint8Array, b: Uint8Array) =>
        a.length === b.length && a.every((value, index) => value === b[index]);

      // Describe a raw IndexedDB value without assuming its container type.
      const describeRaw = (value: unknown) => {
        if (value === undefined || value === null) {
          return { present: false, kind: typeof value, byteLength: 0, hex: '' };
        }
        const bytes = value instanceof Uint8Array
          ? value
          : value instanceof ArrayBuffer
            ? new Uint8Array(value)
            : null;
        if (!bytes) {
          return {
            present: true,
            kind: Object.prototype.toString.call(value),
            byteLength: 0,
            hex: '',
          };
        }
        return {
          present: true,
          kind: Object.prototype.toString.call(value),
          byteLength: bytes.byteLength,
          hex: Array.from(bytes).map((byte) => byte.toString(16).padStart(2, '0')).join(''),
        };
      };

      const aliceIdentityRaw = describeRaw(aliceRaw.rawIdentity);
      const bobIdentityRaw = describeRaw(bobRaw.rawIdentity);
      const aliceDbKeyRaw = describeRaw(aliceRaw.rawDbKey);
      const bobDbKeyRaw = describeRaw(bobRaw.rawDbKey);

      const aliceX = toBase64(aliceIdentity.dhKey.publicKey);
      const bobX = toBase64(bobIdentity.dhKey.publicKey);
      const aliceE = toBase64(aliceIdentity.signingKey.publicKey);
      const bobE = toBase64(bobIdentity.signingKey.publicKey);

      const result = {
        databases: (await indexedDB.databases()).map((d: any) => d.name).sort(),
        aliceX25519: aliceX,
        bobX25519: bobX,
        aliceEd25519: aliceE,
        bobEd25519: bobE,
        databaseKeysDiffer: !bytesEqual(aliceDbKey, bobDbKey),
        aliceIdentityEqualsBob: aliceX === bobX || aliceE === bobE,
        aliceStores: aliceRaw.stores,
        bobStores: bobRaw.stores,
        aliceCounts: aliceRaw.counts,
        bobCounts: bobRaw.counts,
        aliceRawIdentity: aliceIdentityRaw,
        bobRawIdentity: bobIdentityRaw,
        aliceRawDbKey: aliceDbKeyRaw,
        bobRawDbKey: bobDbKeyRaw,
      };

      aliceStore.close();
      bobStore.close();
      return result;
    });

    console.log(JSON.stringify(report, null, 2));

    // Two separate databases.
    expect(report.databases).toEqual(['entrochat-alice-poc', 'entrochat-bob-poc']);

    // Different record cipher keys.
    expect(report.databaseKeysDiffer).toBe(true);

    // Neither database holds the other identity's key material.
    expect(report.aliceIdentityEqualsBob).toBe(false);
    expect(report.aliceX25519).not.toBe(report.bobX25519);
    expect(report.aliceEd25519).not.toBe(report.bobEd25519);

    // The records are stored encrypted, not as clear text: the raw value is a
    // byte string, not a readable object.
    expect(report.aliceRawIdentity.present).toBe(true);
    expect(report.aliceRawIdentity.kind).toMatch(/Uint8Array|ArrayBuffer/);
    expect(report.aliceRawIdentity.byteLength).toBeGreaterThan(32);
    expect(report.bobRawIdentity.kind).toMatch(/Uint8Array|ArrayBuffer/);
    expect(report.bobRawIdentity.byteLength).toBeGreaterThan(32);
    // The raw ciphertext differs between the two databases.
    expect(report.aliceRawIdentity.hex).not.toBe(report.bobRawIdentity.hex);

    // Each database holds the database encryption key itself, co-located.
    expect(report.aliceRawDbKey.byteLength).toBe(32);
    expect(report.bobRawDbKey.byteLength).toBe(32);
    expect(report.aliceRawDbKey.hex).not.toBe(report.bobRawDbKey.hex);

    // Both databases carry the full store schema.
    expect(report.aliceStores).toEqual(report.bobStores);
    expect(report.aliceStores).toContain('identity');
    expect(report.aliceStores).toContain('metadata');
    expect(report.aliceStores).toContain('sessions');
    expect(report.aliceStores).toContain('prekeys');
  });
});
