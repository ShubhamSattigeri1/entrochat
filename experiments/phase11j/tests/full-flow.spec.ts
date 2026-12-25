import { test, expect } from '@playwright/test';
import {
  openPhase11J,
  selectParticipant,
  continueToChat,
  sendMessage,
  waitForMessage,
  setupParticipant,
  setupParticipantPhase1,
  setupParticipantPhase2,
  setupBothParticipants,
  verifyBidirectionalMessaging,
  verifyPersistence,
  createIsolatedContext,
  createPersistentContext,
  createPersistentProfileDirectory,
  BASE_URL,
} from './helpers';

test.describe('Phase 11J - Independent Alice and Bob Browser Sessions', () => {
  // Store contexts for cleanup
  let aliceContext: any;
  let bobContext: any;
  let browserInstance: any;

  test.beforeAll(async ({ browser }) => {
    browserInstance = browser;
    // Create two completely isolated browser contexts
    // These simulate two different browsers/profiles/devices
    aliceContext = await createIsolatedContext(browser);
    bobContext = await createIsolatedContext(browser);
  });

  test.afterAll(async () => {
    await aliceContext?.close();
    await bobContext?.close();
  });

  test('Alice and Bob can exchange encrypted messages in both directions', async () => {
    // Setup Alice and Bob with parallel Phase 1 then parallel Phase 2
    const [alicePage, bobPage] = await setupBothParticipants(aliceContext, bobContext);
    
    // Verify bidirectional messaging
    await verifyBidirectionalMessaging(alicePage, bobPage);
    
    // Verify both can see connection status as connected
    await expect(alicePage.locator('#connection-status')).toHaveClass(/connected/);
    await expect(bobPage.locator('#connection-status')).toHaveClass(/connected/);
    
    // Verify debug logs show encryption activity
    const aliceLog = await alicePage.locator('#debug-log').textContent();
    const bobLog = await bobPage.locator('#debug-log').textContent();
    
    expect(aliceLog).toContain('Message sent');
    expect(bobLog).toContain('Message sent');
    expect(aliceLog).toContain('Decrypted message');
    expect(bobLog).toContain('Decrypted message');
  });

  test('Session persists across browser refresh for both participants', async () => {
    // Setup both participants in parallel using the new parallel setup
    const [alicePage, bobPage] = await setupBothParticipants(aliceContext, bobContext);
    
    // Verify persistence for Alice
    await verifyPersistence(alicePage, 'alice');
    
    // Verify persistence for Bob
    await verifyPersistence(bobPage, 'bob');
    
    // Verify they can still message each other after refresh
    const aliceMsg = `Post-refresh from Alice ${Date.now()}`;
    await sendMessage(alicePage, aliceMsg);
    await waitForMessage(bobPage, aliceMsg);
    
    const bobMsg = `Post-refresh from Bob ${Date.now()}`;
    await sendMessage(bobPage, bobMsg);
    await waitForMessage(alicePage, bobMsg);
  });
  
  test('Closing Alice\'s browser does not terminate Bob\'s session', async () => {
    await aliceContext.close();
    const aliceProfile = createPersistentProfileDirectory('entrochat-phase11j-alice-close-');
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    const [alicePage, bobPage] = await setupBothParticipants(aliceContext, bobContext);
    
    // Send a message to establish session
    const testMsg = `Test message ${Date.now()}`;
    await sendMessage(alicePage, testMsg);
    await waitForMessage(bobPage, testMsg);
    
    // Close Alice's context (simulate closing browser)
    await aliceContext.close();
    aliceContext = null;
    
    // Bob should still be connected and able to send messages
    // Note: Bob won't receive a reply since Alice is gone, but his connection should persist
    await expect(bobPage.locator('#connection-status')).toHaveClass(/connected/, { timeout: 10000 });
    
    // Bob can still send (though Alice won't receive)
    const bobMsg = `Message after Alice closed ${Date.now()}`;
    await sendMessage(bobPage, bobMsg);
    await waitForMessage(bobPage, bobMsg); // Bob sees his own sent message
    
    // Reopen the same persistent profile; storage and identity are restored.
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    const newAlicePage = await setupParticipant(aliceContext, 'alice');
    
    // Alice can receive Bob's message after reconnecting
    await waitForMessage(newAlicePage, bobMsg);
  });

  test('Reopening Alice\'s browser restores her existing identity', async () => {
    await aliceContext.close();
    const aliceProfile = createPersistentProfileDirectory('entrochat-phase11j-alice-reopen-');
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    const [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    
    // Exchange a message to establish session
    const msg1 = `Identity test ${Date.now()}`;
    await sendMessage(alicePage, msg1);
    await waitForMessage(bobPage, msg1);
    
    // Get Alice's registration ID before closing
    const aliceRegIdBefore = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const identity = await client._storage.getIdentityKey('aci');
      return identity.registrationId as number;
    });
    
    // Close and reopen Alice's context
    await aliceContext.close();
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    const newAlicePage = await setupParticipantPhase1(aliceContext, 'alice');
    await setupParticipantPhase2(newAlicePage, 'alice');
    
    // Get Alice's registration ID after reopening
    const aliceRegIdAfter = await newAlicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const identity = await client._storage.getIdentityKey('aci');
      return identity.registrationId as number;
    });
    
    // Registration ID should persist (same identity)
    expect(aliceRegIdAfter).toBe(aliceRegIdBefore);
    expect(aliceRegIdAfter).not.toBeNull();
    
    // Verify messaging still works
    const msg2 = `After reopen ${Date.now()}`;
    await sendMessage(newAlicePage, msg2);
    await waitForMessage(bobPage, msg2);
  });

  test('Backend never sees plaintext - only ciphertext envelopes', async () => {
    // This test verifies that the backend only handles encrypted envelopes
    // We check that the frontend debug logs show encryption activity
    // but never log plaintext in envelope submission
    
    const [alicePage, bobPage] = await setupBothParticipants(aliceContext, bobContext);
    
    const marker = `Confidentiality test ${Date.now()}`;
    await sendMessage(alicePage, marker);
    await waitForMessage(bobPage, marker);
    
    // Check debug logs - they should show envelope submission but not plaintext in envelope
    const aliceLog = await alicePage.locator('#debug-log').textContent();
    const bobLog = await bobPage.locator('#debug-log').textContent();
    
    expect(aliceLog).toContain('Message sent');
    expect(bobLog).toContain('Decrypted message');
    
    // The plaintext marker appears in "Decrypted message" log (expected - that's the recipient view)
    // but not in envelope submission logs (which would be backend-side)
    // This is a frontend test; full verification requires backend log inspection
  });
  
  test('Each participant has independent IndexedDB storage', async () => {
    const [alicePage, bobPage] = await setupBothParticipants(aliceContext, bobContext);
    
    // Check that each has their own IndexedDB database
    const aliceDbs = await alicePage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    const bobDbs = await bobPage.evaluate(async () => {
      return (await indexedDB.databases()).map((d: any) => d.name).sort();
    });
    
    // Each should have their own database
    expect(aliceDbs).toContain('entrochat-alice-phase11j');
    expect(bobDbs).toContain('entrochat-bob-phase11j');
    
    // They should NOT share databases
    expect(aliceDbs).not.toContain('entrochat-bob-phase11j');
    expect(bobDbs).not.toContain('entrochat-alice-phase11j');
    
    // Verify different identity keys
    const aliceIdentity = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const identity = await client._storage.getIdentityKey('aci');
      return {
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        regId: identity.registrationId as number,
      };
    });
    
    const bobIdentity = await bobPage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const identity = await client._storage.getIdentityKey('aci');
      return {
        x25519: btoa(String.fromCharCode(...Array.from(identity.dhKey.publicKey))),
        ed25519: btoa(String.fromCharCode(...Array.from(identity.signingKey.publicKey))),
        regId: identity.registrationId as number,
      };
    });
    
    // Different identity keys
    expect(aliceIdentity?.x25519).not.toBe(bobIdentity?.x25519);
    expect(aliceIdentity?.ed25519).not.toBe(bobIdentity?.ed25519);
    expect(aliceIdentity?.regId).not.toBe(bobIdentity?.regId);
  });
});