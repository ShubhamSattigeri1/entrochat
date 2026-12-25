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

test.describe('Phase 11J - Session Persistence', () => {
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

  test('Identity and session survive browser refresh for Alice', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Exchange messages before refresh
    const beforeMsg = `Alice before refresh ${Date.now()}`;
    await sendMessage(alicePage, beforeMsg);
    await waitForMessage(bobPage, beforeMsg);
    
    const bobReply = `Bob reply before refresh ${Date.now()}`;
    await sendMessage(bobPage, bobReply);
    await waitForMessage(alicePage, bobReply);
    
    // Capture identity state before refresh
    const stateBefore = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const manager = client.sesameManager;
      return {
        registrationId: identity.registrationId,
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        hasBobSession: await client.hasSession({ userId: (window as any).getParticipantIds().peerId, deviceId: 1 }),
        bobRegId: await manager.getRemoteRegistrationId((window as any).getParticipantIds().peerId, 1),
      };
    });
    
    // Refresh browser
    await alicePage.reload();
    await alicePage.waitForLoadState('networkidle');
    
    // Wait for module to load
    await expect.poll(async () => {
      const ready = await alicePage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    
    // Re-initialize
    await selectParticipant(alicePage, 'alice');
    await continueToChat(alicePage);
    
    // Capture identity state after refresh
    const stateAfter = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const manager = client.sesameManager;
      return {
        registrationId: identity.registrationId,
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        hasBobSession: await client.hasSession({ userId: (window as any).getParticipantIds().peerId, deviceId: 1 }),
        bobRegId: await manager.getRemoteRegistrationId((window as any).getParticipantIds().peerId, 1),
      };
    });
    
    // Identity should be identical
    expect(stateAfter?.registrationId).toBe(stateBefore?.registrationId);
    expect(stateAfter?.x25519).toBe(stateBefore?.x25519);
    expect(stateAfter?.ed25519).toBe(stateBefore?.ed25519);
    expect(stateAfter?.hasBobSession).toBe(true);
    expect(stateAfter?.bobRegId).toBe(stateBefore?.bobRegId);
    
    // Messaging should still work
    const afterMsg = `Alice after refresh ${Date.now()}`;
    await sendMessage(alicePage, afterMsg);
    await waitForMessage(bobPage, afterMsg);
  });

  test('Identity and session survive browser refresh for Bob', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Exchange messages before refresh
    const beforeMsg = `Bob before refresh ${Date.now()}`;
    await sendMessage(bobPage, beforeMsg);
    await waitForMessage(alicePage, beforeMsg);
    
    const aliceReply = `Alice reply before refresh ${Date.now()}`;
    await sendMessage(alicePage, aliceReply);
    await waitForMessage(bobPage, aliceReply);
    
    // Capture identity state before refresh
    const stateBefore = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const manager = client.sesameManager;
      return {
        registrationId: identity.registrationId,
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        hasAliceSession: await client.hasSession({ userId: (window as any).getParticipantIds().peerId, deviceId: 1 }),
        aliceRegId: await manager.getRemoteRegistrationId((window as any).getParticipantIds().peerId, 1),
      };
    });
    
    // Refresh browser
    await bobPage.reload();
    await bobPage.waitForLoadState('networkidle');
    
    // Wait for module to load
    await expect.poll(async () => {
      const ready = await bobPage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    
    // Re-initialize
    await selectParticipant(bobPage, 'bob');
    await continueToChat(bobPage);
    
    // Capture identity state after refresh
    const stateAfter = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const storage = client._storage;
      const identity = await storage.getIdentityKey('aci');
      const manager = client.sesameManager;
      return {
        registrationId: identity.registrationId,
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        hasAliceSession: await client.hasSession({ userId: (window as any).getParticipantIds().peerId, deviceId: 1 }),
        aliceRegId: await manager.getRemoteRegistrationId((window as any).getParticipantIds().peerId, 1),
      };
    });
    
    // Identity should be identical
    expect(stateAfter?.registrationId).toBe(stateBefore?.registrationId);
    expect(stateAfter?.x25519).toBe(stateBefore?.x25519);
    expect(stateAfter?.ed25519).toBe(stateBefore?.ed25519);
    expect(stateAfter?.hasAliceSession).toBe(true);
    expect(stateAfter?.aliceRegId).toBe(stateBefore?.aliceRegId);
    
    // Messaging should still work
    const afterMsg = `Bob after refresh ${Date.now()}`;
    await sendMessage(bobPage, afterMsg);
    await waitForMessage(alicePage, afterMsg);
  });

  test('IndexedDB databases persist across refresh', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Get databases before refresh
    const aliceDbsBefore = await alicePage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    const bobDbsBefore = await bobPage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    // Refresh both
    await alicePage.reload();
    await bobPage.reload();
    await alicePage.waitForLoadState('networkidle');
    await bobPage.waitForLoadState('networkidle');
    
    // Wait for modules
    await expect.poll(async () => {
      const ready = await alicePage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    await expect.poll(async () => {
      const ready = await bobPage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    
    // Re-initialize
    await selectParticipant(alicePage, 'alice');
    await continueToChat(alicePage);
    await selectParticipant(bobPage, 'bob');
    await continueToChat(bobPage);
    
    // Get databases after refresh
    const aliceDbsAfter = await alicePage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    const bobDbsAfter = await bobPage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    // Databases should be identical
    expect(aliceDbsAfter).toEqual(aliceDbsBefore);
    expect(bobDbsAfter).toEqual(bobDbsBefore);
    
    // Each should only have their own database
    expect(aliceDbsAfter).toEqual(['entrochat-alice-phase11j']);
    expect(bobDbsAfter).toEqual(['entrochat-bob-phase11j']);
  });

  test('Safety number verification persists across refresh', async () => {
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Verify safety numbers on both sides
    const aliceIdentityBefore = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const safety = await client.verify((window as any).getParticipantIds().peerId);
      return {
        numeric: safety.numeric,
        fingerprint: Array.from(safety.fingerprint).map((b: number) => b.toString(16).padStart(2, '0')).join(':'),
      };
    });
    
    const bobIdentityBefore = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const safety = await client.verify((window as any).getParticipantIds().peerId);
      return {
        numeric: safety.numeric,
        fingerprint: Array.from(safety.fingerprint).map((b: number) => b.toString(16).padStart(2, '0')).join(':'),
      };
    });
    
    // Safety numbers should match (Alice's view of Bob == Bob's view of Alice)
    expect(aliceIdentityBefore?.numeric).toBe(bobIdentityBefore?.numeric);
    expect(aliceIdentityBefore?.fingerprint).toBe(bobIdentityBefore?.fingerprint);
    
    // Refresh both
    await alicePage.reload();
    await bobPage.reload();
    await alicePage.waitForLoadState('networkidle');
    await bobPage.waitForLoadState('networkidle');
    
    await expect.poll(async () => {
      const ready = await alicePage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    await expect.poll(async () => {
      const ready = await bobPage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    
    await selectParticipant(alicePage, 'alice');
    await continueToChat(alicePage);
    await selectParticipant(bobPage, 'bob');
    await continueToChat(bobPage);
    
    // Verify safety numbers again
    const aliceIdentityAfter = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const safety = await client.verify((window as any).getParticipantIds().peerId);
      return {
        numeric: safety.numeric,
        fingerprint: Array.from(safety.fingerprint).map((b: number) => b.toString(16).padStart(2, '0')).join(':'),
      };
    });
    
    const bobIdentityAfter = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const safety = await client.verify((window as any).getParticipantIds().peerId);
      return {
        numeric: safety.numeric,
        fingerprint: Array.from(safety.fingerprint).map((b: number) => b.toString(16).padStart(2, '0')).join(':'),
      };
    });
    
    // Safety numbers should still match and be the same as before
    expect(aliceIdentityAfter?.numeric).toBe(bobIdentityAfter?.numeric);
    expect(aliceIdentityAfter?.fingerprint).toBe(bobIdentityAfter?.fingerprint);
    expect(aliceIdentityAfter?.numeric).toBe(aliceIdentityBefore?.numeric);
    expect(bobIdentityAfter?.numeric).toBe(bobIdentityBefore?.numeric);
  });
});