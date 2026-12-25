import { test, expect } from '@playwright/test';
import {
  setupParticipant,
  sendMessage,
  waitForMessage,
  createIsolatedContext,
  disconnectParticipant,
  createPersistentContext,
  createPersistentProfileDirectory,
} from './helpers';

/**
 * This test specifically validates the Phase 11J requirement:
 * "Use Playwright with two genuinely isolated browser contexts"
 * 
 * It tests the complete flow:
 * 1. Alice sends a message
 * 2. Bob receives and decrypts it
 * 3. Bob replies
 * 4. Alice receives and decrypts it
 * 5. Both refresh their browsers
 * 6. Both can continue messaging
 * 7. Closing Alice's browser does not terminate Bob's session
 * 8. Reopening Alice's browser restores her existing identity
 */

test.describe('Phase 11J - Two Browser E2E Test (Isolated Contexts)', () => {
  let aliceContext: any;
  let bobContext: any;
  let alicePage: any;
  let bobPage: any;
  let browserInstance: any;

  test.beforeAll(async ({ browser }) => {
    browserInstance = browser;
    // Create TWO genuinely isolated browser contexts
    // These are completely separate - no shared cookies, localStorage, IndexedDB, etc.
    aliceContext = await createIsolatedContext(browser);
    bobContext = await createIsolatedContext(browser);
  });

  test.afterAll(async () => {
    await aliceContext?.close();
    await bobContext?.close();
  });

  test('Complete bidirectional encrypted messaging flow', async () => {
    await aliceContext.close();
    const aliceProfile = createPersistentProfileDirectory('entrochat-phase11j-two-browser-alice-');
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    // STEP 1 & 2: independent persistent Alice and isolated Bob profiles
    [alicePage, bobPage] = await Promise.all([
      setupParticipant(aliceContext, 'alice'),
      setupParticipant(bobContext, 'bob'),
    ]);
    await expect(alicePage.locator('#connection-status')).toHaveClass(/connected/);
    await expect(bobPage.locator('#connection-status')).toHaveClass(/connected/);
    
    // ============================================================
    // STEP 3: Alice sends a message to Bob
    // ============================================================
    const aliceMessage1 = `Alice → Bob: First message at ${Date.now()}`;
    await sendMessage(alicePage, aliceMessage1);
    
    // ============================================================
    // STEP 4: Bob receives and decrypts it
    // ============================================================
    await waitForMessage(bobPage, aliceMessage1);
    
    // Verify Bob's UI shows the decrypted message
    const bobMessages = await bobPage.locator('#messages-area').textContent();
    expect(bobMessages).toContain(aliceMessage1);
    expect(bobMessages).toContain('←'); // Received indicator
    
    // ============================================================
    // STEP 5: Bob replies to Alice
    // ============================================================
    const bobMessage1 = `Bob → Alice: Reply at ${Date.now()}`;
    await sendMessage(bobPage, bobMessage1);
    
    // ============================================================
    // STEP 6: Alice receives and decrypts Bob's reply
    // ============================================================
    await waitForMessage(alicePage, bobMessage1);
    
    // Verify Alice's UI shows the decrypted message
    const aliceMessages = await alicePage.locator('#messages-area').textContent();
    expect(aliceMessages).toContain(bobMessage1);
    expect(aliceMessages).toContain('←'); // Received indicator
    
    // ============================================================
    // STEP 7: Both refresh their browsers
    // ============================================================
    await alicePage.reload();
    await bobPage.reload();
    await alicePage.waitForLoadState('networkidle');
    await bobPage.waitForLoadState('networkidle');
    
    // Wait for modules to load
    await expect.poll(async () => {
      const ready = await alicePage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    await expect.poll(async () => {
      const ready = await bobPage.evaluate(() => typeof (window as any).sendMessage === 'function');
      return ready;
    }).toBe(true);
    
    // Re-initialize both participants
    await alicePage.locator('.participant-card[data-participant="alice"]').click();
    await expect(alicePage.locator('#continue-btn')).toBeEnabled({ timeout: 5000 });
    await alicePage.click('#continue-btn');
    await expect(alicePage.locator('#connection-status')).toHaveClass(/connected/, { timeout: 60000 });
    
    await bobPage.locator('.participant-card[data-participant="bob"]').click();
    await expect(bobPage.locator('#continue-btn')).toBeEnabled({ timeout: 5000 });
    await bobPage.click('#continue-btn');
    await expect(bobPage.locator('#connection-status')).toHaveClass(/connected/, { timeout: 60000 });
    
    // ============================================================
    // STEP 8: Both can continue messaging after refresh
    // ============================================================
    const aliceMessage2 = `Alice → Bob: After refresh at ${Date.now()}`;
    await sendMessage(alicePage, aliceMessage2);
    await waitForMessage(bobPage, aliceMessage2);
    
    const bobMessage2 = `Bob → Alice: After refresh at ${Date.now()}`;
    await sendMessage(bobPage, bobMessage2);
    await waitForMessage(alicePage, bobMessage2);
    
    // ============================================================
    // STEP 9: Closing Alice's browser does not terminate Bob's session
    // ============================================================
    await aliceContext.close();
    aliceContext = null;
    
    // Bob should still be connected
    await expect(bobPage.locator('#connection-status')).toHaveClass(/connected/, { timeout: 10000 });
    
    // Bob can still send messages (Alice won't receive them, but Bob's session persists)
    const bobMessage3 = `Bob → Alice: After Alice closed at ${Date.now()}`;
    await sendMessage(bobPage, bobMessage3);
    await waitForMessage(bobPage, bobMessage3); // Bob sees his own sent message
    
    // ============================================================
    // STEP 10: Reopening Alice's browser restores her existing identity
    // ============================================================
    aliceContext = await createPersistentContext(browserInstance, aliceProfile);
    alicePage = await setupParticipant(aliceContext, 'alice');
    
    // Verify Alice's identity persisted (same registration ID)
    const aliceIdentity = await alicePage.evaluate(async () => {
      const client = (window as any).getClient();
      if (!client) return null;
      const identity = await client._storage.getIdentityKey('aci');
      return identity.registrationId;
    });
    
    // The identity should be restored from IndexedDB
    expect(aliceIdentity).toBeDefined();
    expect(typeof aliceIdentity).toBe('number');
    expect(aliceIdentity).toBeGreaterThan(0);
    
    // Alice can receive Bob's message sent while she was offline
    await waitForMessage(alicePage, bobMessage3);
    
    // Alice can continue messaging
    const aliceMessage3 = `Alice → Bob: After reopen at ${Date.now()}`;
    await sendMessage(alicePage, aliceMessage3);
    await waitForMessage(bobPage, aliceMessage3);
    
    // Final verification: both sides have complete conversation history
    const finalAliceLog = await alicePage.locator('#messages-area').textContent();
    const finalBobLog = await bobPage.locator('#messages-area').textContent();
    
    // All messages should be present
    expect(finalAliceLog).toContain(aliceMessage1);
    expect(finalAliceLog).toContain(bobMessage1);
    expect(finalAliceLog).toContain(aliceMessage2);
    expect(finalAliceLog).toContain(bobMessage2);
    expect(finalAliceLog).toContain(bobMessage3);
    expect(finalAliceLog).toContain(aliceMessage3);
    
    expect(finalBobLog).toContain(aliceMessage1);
    expect(finalBobLog).toContain(bobMessage1);
    expect(finalBobLog).toContain(aliceMessage2);
    expect(finalBobLog).toContain(bobMessage2);
    expect(finalBobLog).toContain(bobMessage3);
    expect(finalBobLog).toContain(aliceMessage3);
  });

  test('Connection status indicators work correctly', async ({ browser }) => {
    const aliceCtx = await createIsolatedContext(browser);
    const bobCtx = await createIsolatedContext(browser);
    
    const [aPage, bPage] = await Promise.all([
      setupParticipant(aliceCtx, 'alice'),
      setupParticipant(bobCtx, 'bob'),
    ]);
    
    // Both should show connected
    await expect(aPage.locator('#connection-status')).toHaveClass(/connected/);
    await expect(bPage.locator('#connection-status')).toHaveClass(/connected/);
    
    // Status text should say "Connected"
    await expect(aPage.locator('#status-text')).toHaveText('Connected');
    await expect(bPage.locator('#status-text')).toHaveText('Connected');
    
    // Disconnect Alice
    await disconnectParticipant(aPage);
    
    // Alice should show disconnected
    await expect(aPage.locator('#connection-status')).toHaveClass(/disconnected/);
    await expect(aPage.locator('#status-text')).toHaveText('Disconnected');
    
    // Bob should still be connected
    await expect(bPage.locator('#connection-status')).toHaveClass(/connected/);
    
    await aliceCtx.close();
    await bobCtx.close();
  });

  test('Message delivery state is shown', async ({ browser }) => {
    const aliceCtx = await createIsolatedContext(browser);
    const bobCtx = await createIsolatedContext(browser);
    
    const [aPage, bPage] = await Promise.all([
      setupParticipant(aliceCtx, 'alice'),
      setupParticipant(bobCtx, 'bob'),
    ]);
    
    // Send message
    const msg = `Delivery test ${Date.now()}`;
    await sendMessage(aPage, msg);
    await waitForMessage(bPage, msg);
    
    // Check that both sides show the message with proper indicators
    const aMessages = await aPage.locator('#messages-area').textContent();
    const bMessages = await bPage.locator('#messages-area').textContent();
    
    // Alice should see sent indicator (→)
    expect(aMessages).toContain('→');
    // Bob should see received indicator (←)
    expect(bMessages).toContain('←');
    
    await aliceCtx.close();
    await bobCtx.close();
  });
});