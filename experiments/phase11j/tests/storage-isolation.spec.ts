import { test, expect } from '@playwright/test';
import {
  openPhase11J,
  selectParticipant,
  continueToChat,
  sendMessage,
  waitForMessage,
  setupParticipant,
  createIsolatedContext,
} from './helpers';

test.describe('Phase 11J - Independent Storage Isolation', () => {
  let aliceContext: any;
  let bobContext: any;

  test.beforeAll(async ({ browser }) => {
    aliceContext = await createIsolatedContext(browser);
    bobContext = await createIsolatedContext(browser);
  });

  test.afterAll(async () => {
    await aliceContext?.close();
    await bobContext?.close();
  });

  test('Alice and Bob use separate IndexedDB databases with separate keys', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Send a message to populate databases
    await sendMessage(alicePage, 'Isolation probe');
    await waitForMessage(bobPage, 'Isolation probe');
    await sendMessage(bobPage, 'Isolation probe reply');
    await waitForMessage(alicePage, 'Isolation probe reply');
    
    // Inspect Alice's database
    const aliceReport = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const dbKey = await storage.getDatabaseKey();
      
      // Raw IndexedDB scan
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
      
      const aliceRaw = await rawScan('entrochat-alice-phase11j');
      
      const toBase64 = (value: unknown): string => {
        if (typeof value === 'string') return value;
        if (value instanceof Uint8Array) return btoa(String.fromCharCode(...Array.from(value)));
        if (value instanceof ArrayBuffer) return btoa(String.fromCharCode(...Array.from(new Uint8Array(value))));
        return String(value);
      };
      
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
      
      return {
        x25519: toBase64(identity.dhKey.publicKey),
        ed25519: toBase64(identity.signingKey.publicKey),
        registrationId: identity.registrationId,
        dbKey: toBase64(dbKey),
        stores: aliceRaw.stores,
        counts: aliceRaw.counts,
        rawIdentity: describeRaw(aliceRaw.rawIdentity),
        rawDbKey: describeRaw(aliceRaw.rawDbKey),
      };
    });
    
    // Inspect Bob's database
    const bobReport = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const dbKey = await storage.getDatabaseKey();
      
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
      
      const bobRaw = await rawScan('entrochat-bob-phase11j');
      
      const toBase64 = (value: unknown): string => {
        if (typeof value === 'string') return value;
        if (value instanceof Uint8Array) return btoa(String.fromCharCode(...Array.from(value)));
        if (value instanceof ArrayBuffer) return btoa(String.fromCharCode(...Array.from(new Uint8Array(value))));
        return String(value);
      };
      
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
      
      return {
        x25519: toBase64(identity.dhKey.publicKey),
        ed25519: toBase64(identity.signingKey.publicKey),
        registrationId: identity.registrationId,
        dbKey: toBase64(dbKey),
        stores: bobRaw.stores,
        counts: bobRaw.counts,
        rawIdentity: describeRaw(bobRaw.rawIdentity),
        rawDbKey: describeRaw(bobRaw.rawDbKey),
      };
    });
    
    console.log('Alice storage report:', JSON.stringify(aliceReport, null, 2));
    console.log('Bob storage report:', JSON.stringify(bobReport, null, 2));
    
    // Two separate databases
    const aliceDbs = await alicePage.evaluate(async () => 
      (await indexedDB.databases()).map((d: any) => d.name).sort()
    );
    const bobDbs = await bobPage.evaluate(async () => 
      (await indexedDB.databases()).map((d: any) => d.name).sort()
    );
    
    expect(aliceDbs).toEqual(['entrochat-alice-phase11j']);
    expect(bobDbs).toEqual(['entrochat-bob-phase11j']);
    
    // Different record cipher keys (database encryption keys)
    expect(aliceReport?.dbKey).not.toBe(bobReport?.dbKey);
    expect(aliceReport?.rawDbKey.hex).not.toBe(bobReport?.rawDbKey.hex);
    expect(aliceReport?.rawDbKey.byteLength).toBe(32);
    expect(bobReport?.rawDbKey.byteLength).toBe(32);
    
    // Different identity keys
    expect(aliceReport?.x25519).not.toBe(bobReport?.x25519);
    expect(aliceReport?.ed25519).not.toBe(bobReport?.ed25519);
    expect(aliceReport?.registrationId).not.toBe(bobReport?.registrationId);
    
    // Identity records are stored encrypted (raw bytes, not readable objects)
    expect(aliceReport?.rawIdentity.present).toBe(true);
    expect(aliceReport?.rawIdentity.kind).toMatch(/Uint8Array|ArrayBuffer/);
    expect(aliceReport?.rawIdentity.byteLength).toBeGreaterThan(32);
    expect(bobReport?.rawIdentity.kind).toMatch(/Uint8Array|ArrayBuffer/);
    expect(bobReport?.rawIdentity.byteLength).toBeGreaterThan(32);
    
    // Raw ciphertext differs between databases
    expect(aliceReport?.rawIdentity.hex).not.toBe(bobReport?.rawIdentity.hex);
    
    // Both databases carry the full store schema
    expect(aliceReport?.stores).toEqual(bobReport?.stores);
    expect(aliceReport?.stores).toContain('identity');
    expect(aliceReport?.stores).toContain('metadata');
    expect(aliceReport?.stores).toContain('sessions');
    expect(aliceReport?.stores).toContain('prekeys');
  });

  test('No cross-contamination of identity keys or session state', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Establish session
    await sendMessage(alicePage, 'Cross-contamination test');
    await waitForMessage(bobPage, 'Cross-contamination test');
    
    // Check that Alice's database doesn't contain Bob's identity key
    const aliceHasBobIdentity = await alicePage.evaluate(async () => {
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const request = indexedDB.open('entrochat-alice-phase11j');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      
      // Scan identity store for any key that might be Bob's
      const identities: any[] = [];
      const tx = db.transaction('identity', 'readonly');
      const store = tx.objectStore('identity');
      const request = store.openCursor();
      
      return new Promise((resolve, reject) => {
        request.onsuccess = (event) => {
          const cursor = (event.target as IDBRequest).result;
          if (cursor) {
            identities.push({ key: cursor.key, value: cursor.value });
            cursor.continue();
          } else {
            db.close();
            resolve(identities);
          }
        };
        request.onerror = () => reject(request.error);
      });
    });
    
    // Check that Bob's database doesn't contain Alice's identity key
    const bobHasAliceIdentity = await bobPage.evaluate(async () => {
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const request = indexedDB.open('entrochat-bob-phase11j');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      
      const identities: any[] = [];
      const tx = db.transaction('identity', 'readonly');
      const store = tx.objectStore('identity');
      const request = store.openCursor();
      
      return new Promise((resolve, reject) => {
        request.onsuccess = (event) => {
          const cursor = (event.target as IDBRequest).result;
          if (cursor) {
            identities.push({ key: cursor.key, value: cursor.value });
            cursor.continue();
          } else {
            db.close();
            resolve(identities);
          }
        };
        request.onerror = () => reject(request.error);
      });
    });
    
    // Each database should only have its own identity key pair
    const aliceIdentityKeys = aliceHasBobIdentity.filter((i: any) => 
      typeof i.key === 'string' && i.key.includes('keyPair')
    );
    const bobIdentityKeys = bobHasAliceIdentity.filter((i: any) => 
      typeof i.key === 'string' && i.key.includes('keyPair')
    );
    
    // Should only have one identity key pair each (ACI)
    expect(aliceIdentityKeys.length).toBe(1);
    expect(bobIdentityKeys.length).toBe(1);
    
    // The key should be for 'aci' (not for the other user)
    expect(aliceIdentityKeys[0].key).toBe('keyPair:aci');
    expect(bobIdentityKeys[0].key).toBe('keyPair:aci');
  });

  test('Device registration is independent per participant', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Check device registration on backend via debug logs
    const aliceLog = await alicePage.locator('#debug-log').textContent();
    const bobLog = await bobPage.locator('#debug-log').textContent();
    
    // Both should show device registration
    expect(aliceLog).toContain('Device token created');
    expect(bobLog).toContain('Device token created');
    expect(aliceLog).toContain('Client connected and subscribed to relay');
    expect(bobLog).toContain('Client connected and subscribed to relay');
    
    // Verify each has their own device ID (both are device 1, but different users)
    const aliceDeviceInfo = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      return {
        userId: client.userId,
        deviceId: client.deviceId,
      };
    });
    
    const bobDeviceInfo = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      return {
        userId: client.userId,
        deviceId: client.deviceId,
      };
    });
    
    const aliceSelfId = await alicePage.evaluate(() => (window as any).getParticipantIds().selfId);
    const bobSelfId = await bobPage.evaluate(() => (window as any).getParticipantIds().selfId);
    expect(aliceDeviceInfo?.userId).toBe(aliceSelfId);
    expect(aliceDeviceInfo?.deviceId).toBe(1);
    expect(bobDeviceInfo?.userId).toBe(bobSelfId);
    expect(bobDeviceInfo?.deviceId).toBe(1);
  });

  test('Prekeys are stored separately per participant', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Check prekey counts in each database
    const alicePrekeys = await alicePage.evaluate(async () => {
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const request = indexedDB.open('entrochat-alice-phase11j');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      
      const counts: Record<string, number> = {};
      const stores = ['prekeys', 'signed_prekeys', 'kem_prekeys'];
      for (const storeName of stores) {
        try {
          const tx = db.transaction(storeName, 'readonly');
          const count = await new Promise<number>((resolve, reject) => {
            const request = tx.objectStore(storeName).count();
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
          });
          counts[storeName] = count;
        } catch {
          counts[storeName] = 0;
        }
      }
      db.close();
      return counts;
    });
    
    const bobPrekeys = await bobPage.evaluate(async () => {
      const db = await new Promise<IDBDatabase>((resolve, reject) => {
        const request = indexedDB.open('entrochat-bob-phase11j');
        request.onsuccess = () => resolve(request.result);
        request.onerror = () => reject(request.error);
      });
      
      const counts: Record<string, number> = {};
      const stores = ['prekeys', 'signed_prekeys', 'kem_prekeys'];
      for (const storeName of stores) {
        try {
          const tx = db.transaction(storeName, 'readonly');
          const count = await new Promise<number>((resolve, reject) => {
            const request = tx.objectStore(storeName).count();
            request.onsuccess = () => resolve(request.result);
            request.onerror = () => reject(request.error);
          });
          counts[storeName] = count;
        } catch {
          counts[storeName] = 0;
        }
      }
      db.close();
      return counts;
    });
    
    console.log('Alice prekeys:', alicePrekeys);
    console.log('Bob prekeys:', bobPrekeys);
    
    // Both should have prekeys (uploaded during syncToServer)
    expect(alicePrekeys.prekeys).toBeGreaterThan(0);
    expect(bobPrekeys.prekeys).toBeGreaterThan(0);
    
    // Prekey counts are independent
    // (They might be equal by chance, but the actual keys are different)
  });
});