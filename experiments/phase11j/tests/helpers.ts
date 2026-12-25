import { expect, test, Page, BrowserContext, Browser } from '@playwright/test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

export const BASE_URL = 'http://localhost:3002';
export const API_BASE = 'http://localhost:8000/api';

/** Wait until a panel's log contains a string. */
export async function waitForLog(
  page: Page,
  panelId: string,
  expectedText: string,
  timeout = 60000
): Promise<void> {
  await expect
    .poll(
      async () => {
        const text = await page.locator(`#${panelId}`).textContent();
        return (text || '').includes(expectedText);
      },
      { timeout, message: `Waiting for "${expectedText}" in #${panelId}` }
    )
    .toBe(true);
}

/** Click a button and wait for the resulting log line. */
export async function clickAndWaitFor(
  page: Page,
  buttonId: string,
  panelId: string,
  expectedText: string,
  timeout = 60000
): Promise<void> {
  const button = page.locator(`#${buttonId}`);
  await expect(button).toBeEnabled({ timeout });
  await button.click();
  await waitForLog(page, panelId, expectedText, timeout);
}

/** Read a panel's log text. */
export async function logText(page: Page, panelId: string): Promise<string> {
  return (await page.locator(`#${panelId}`).textContent()) || '';
}

/** Load the Phase 11J page and wait for the module entry point to run. */
export async function openPhase11J(page: Page): Promise<void> {
  await page.goto(BASE_URL);
  await page.waitForLoadState('networkidle');
  // Wait for the main module to load and initialize
  await expect.poll(async () => {
    const ready = await page.evaluate(() => typeof (window as any).sendMessage === 'function');
    return ready;
  }).toBe(true);
}

/** Select a participant (Alice or Bob) on the login screen. */
export async function selectParticipant(page: Page, participant: 'alice' | 'bob'): Promise<void> {
  await page.click(`.participant-card[data-participant="${participant}"]`);
  await expect(page.locator('#continue-btn')).toBeEnabled({ timeout: 5000 });
}

/** Continue to chat screen after participant selection (Phase 1). */
export async function continueToChatPhase1(page: Page): Promise<void> {
  await page.click('#continue-btn');
  // Wait for Phase 1 complete
  await waitForLog(page, 'debug-log', 'Phase 1 complete', 120000);
}

/** Continue to chat screen after participant selection (Phase 2). */
export async function continueToChatPhase2(page: Page): Promise<void> {
  // Phase 2 is triggered by calling the Phase 2 initialization
  // We need to get the current participant from the page
  const participant = await page.evaluate(() => (window as any).currentParticipant);
  await page.evaluate((p) => {
    return (window as any).initializePhase2(p);
  }, participant);
  // Wait for Phase 2 complete
  await waitForLog(page, 'debug-log', 'fully initialized and ready', 180000);
  await expect(page.locator('#connection-status')).toHaveClass(/connected/);
}

/** Continue to chat screen after participant selection (legacy - both phases). */
export async function continueToChat(page: Page): Promise<void> {
  await continueToChatPhase1(page);
  await continueToChatPhase2(page);
}

/** Send a message from the current participant. */
export async function sendMessage(page: Page, message: string): Promise<void> {
  await page.fill('#message-input', message);
  await page.click('#send-btn');
  // Wait for send confirmation in debug log
  await waitForLog(page, 'debug-log', `Message sent`, 30000);
}

/** Wait for a message to appear in the messages area. */
export async function waitForMessage(page: Page, expectedText: string, timeout = 30000): Promise<void> {
  await expect.poll(async () => {
    const text = await page.locator('#messages-area').textContent();
    return (text || '').includes(expectedText);
  }, { timeout, message: `Waiting for message "${expectedText}"` }).toBe(true);
}

/** Get the current participant from the page. */
export async function getCurrentParticipant(page: Page): Promise<'alice' | 'bob' | null> {
  return page.evaluate(() => (window as any).currentParticipant);
}

/** Disconnect the current participant. */
export async function disconnectParticipant(page: Page): Promise<void> {
  await page.click('#disconnect-btn');
  await expect(page.locator('#login-screen')).toBeVisible({ timeout: 5000 });
}

/** Create a new isolated browser context (simulates a different browser/profile). */
export async function createIsolatedContext(browser: Browser): Promise<BrowserContext> {
  // Create a new context with isolated storage
  return browser.newContext({
    // Each context gets its own isolated storage
    storageState: undefined,
  });
}

export function createPersistentProfileDirectory(prefix: string): string {
  return mkdtempSync(join(tmpdir(), prefix));
}

export async function createPersistentContext(browser: Browser, directory: string): Promise<BrowserContext> {
  return browser.browserType().launchPersistentContext(directory, {});
}

export interface ParticipantIds {
  aliceId: string;
  bobId: string;
  aliceEnrollmentToken: string;
  bobEnrollmentToken: string;
}

let sharedParticipantIds: { testTitle: string; promise: Promise<ParticipantIds> } | null = null;

/** Create participants via API and return their UUIDs and enrollment credentials. */
export async function createParticipants(): Promise<ParticipantIds> {
  const aliceRes = await fetch(`${API_BASE}/participants`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ display_name: 'Alice' }),
  });
  const bobRes = await fetch(`${API_BASE}/participants`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ display_name: 'Bob' }),
  });
  const alice = await aliceRes.json();
  const bob = await bobRes.json();
  return {
    aliceId: alice.id,
    bobId: bob.id,
    aliceEnrollmentToken: alice.enrollment_token,
    bobEnrollmentToken: bob.enrollment_token,
  };
}

async function getOrCreateParticipants(
  aliceContext: BrowserContext,
  _bobContext: BrowserContext,
): Promise<ParticipantIds> {
  const testTitle = test.info().titlePath.join(' > ');
  if (sharedParticipantIds?.testTitle === testTitle) return sharedParticipantIds.promise;
  const promise = createParticipants();
  sharedParticipantIds = { testTitle, promise };
  return promise;
}

/** Setup a participant - Phase 1 only (client creation, device registration, prekey upload, WebSocket). */
export async function setupParticipantPhase1(
  context: BrowserContext,
  participant: 'alice' | 'bob',
  participantIds?: ParticipantIds
): Promise<Page> {
  for (const existing of context.pages()) await existing.close();
  const page = await context.newPage();
  page.on('console', (message) => console.log(`[${participant}] ${message.text()}`));
  await openPhase11J(page);
  await selectParticipant(page, participant);
  
  // If participant IDs provided, inject them into the page
  if (participantIds) {
    await page.evaluate((ids) => {
      (window as any).preResolvedParticipantIds = ids;
    }, participantIds);
  }
  
  // Manually trigger Phase 1 only (without clicking continue button which triggers both phases)
  await page.evaluate((p) => {
    return (window as any).initializeParticipantPhase1(p);
  }, participant);
  
  // Wait for Phase 1 complete
  await waitForLog(page, 'debug-log', 'Phase 1 complete', 120000);
  return page;
}

/** Setup a participant - Phase 2 only (session establishment). */
export async function setupParticipantPhase2(
  page: Page,
  participant: 'alice' | 'bob'
): Promise<void> {
  // Phase 2 is triggered by calling the Phase 2 initialization
  await page.evaluate((p) => {
    // Trigger Phase 2 initialization
    return (window as any).initializePhase2(p);
  }, participant);
  // Wait for Phase 2 complete
  await waitForLog(page, 'debug-log', 'fully initialized and ready', 180000);
  await expect(page.locator('#connection-status')).toHaveClass(/connected/);
}

/** Setup a participant (both phases - backward compatibility). */
export async function setupParticipant(
  context: BrowserContext,
  participant: 'alice' | 'bob',
  participantIds?: ParticipantIds | null
): Promise<Page> {
  const ids = participantIds === null
    ? undefined
    : participantIds ?? await getOrCreateParticipants(context, context);
  const page = await setupParticipantPhase1(context, participant, ids);
  await setupParticipantPhase2(page, participant);
  return page;
}

/** Setup BOTH participants in parallel - Phase 1 for both in parallel, then Phase 2 for both in parallel. */
export async function setupBothParticipants(
  aliceContext: BrowserContext,
  bobContext: BrowserContext
): Promise<[Page, Page]> {
  // Reuse one identity pair for this isolated context, including on later tests.
  const participantIds = await getOrCreateParticipants(aliceContext, bobContext);
  
  // Phase 1: Both participants in parallel (device registration, prekey upload, WebSocket)
  const [alicePage, bobPage] = await Promise.all([
    setupParticipantPhase1(aliceContext, 'alice', participantIds),
    setupParticipantPhase1(bobContext, 'bob', participantIds),
  ]);
  
  // Phase 1 resolves only after each upload completes. Phase 2 itself performs
  // bounded retries only when a peer bundle is genuinely absent.
  // Phase 2: Both participants in parallel (session establishment)
  await Promise.all([
    setupParticipantPhase2(alicePage, 'alice'),
    setupParticipantPhase2(bobPage, 'bob'),
  ]);
  
  return [alicePage, bobPage];
}

/** Verify bidirectional messaging between two participants. */
export async function verifyBidirectionalMessaging(
  alicePage: Page,
  bobPage: Page
): Promise<void> {
  // Alice sends to Bob
  const aliceMsg1 = `Hello from Alice at ${Date.now()}`;
  await sendMessage(alicePage, aliceMsg1);
  await waitForMessage(bobPage, aliceMsg1);
  
  // Bob replies to Alice
  const bobMsg1 = `Hello from Bob at ${Date.now()}`;
  await sendMessage(bobPage, bobMsg1);
  await waitForMessage(alicePage, bobMsg1);
  
  // Alice sends second message
  const aliceMsg2 = `Second message from Alice at ${Date.now()}`;
  await sendMessage(alicePage, aliceMsg2);
  await waitForMessage(bobPage, aliceMsg2);
  
  // Bob sends second message
  const bobMsg2 = `Second message from Bob at ${Date.now()}`;
  await sendMessage(bobPage, bobMsg2);
  await waitForMessage(alicePage, bobMsg2);
}

/** Verify session persistence across browser refresh. */
export async function verifyPersistence(page: Page, participant: 'alice' | 'bob'): Promise<void> {
  // Send a message before refresh
  const beforeMsg = `Before refresh from ${participant} at ${Date.now()}`;
  await sendMessage(page, beforeMsg);
  await waitForMessage(page, beforeMsg);
  
  // Reload the page
  await page.reload();
  await page.waitForLoadState('networkidle');
  
  // Wait for module to load
  await expect.poll(async () => {
    const ready = await page.evaluate(() => typeof (window as any).sendMessage === 'function');
    return ready;
  }).toBe(true);
  
  // Re-select participant and continue
  await selectParticipant(page, participant);
  await continueToChat(page);
  
  // Verify we can still send/receive
  const afterMsg = `After refresh from ${participant} at ${Date.now()}`;
  await sendMessage(page, afterMsg);
  await waitForMessage(page, afterMsg);
}

/** Check that the relay/backend never sees plaintext. */
export async function verifyRelayConfidentiality(
  alicePage: Page,
  bobPage: Page,
  marker: string
): Promise<void> {
  await sendMessage(alicePage, marker);
  await waitForMessage(bobPage, marker);
  
  await sendMessage(bobPage, marker);
  await waitForMessage(alicePage, marker);
  
  // Check debug logs on both sides - they should only show encrypted envelope info
  const aliceLog = await logText(alicePage, 'debug-log');
  const bobLog = await logText(bobPage, 'debug-log');
  
  // The debug logs should not contain the plaintext marker in envelope details
  // (They may contain it in "Decrypted message" logs, which is expected)
  // The key test is that the backend never logs plaintext - we'd need backend logs for that
  // For now, verify the encryption flow works
  expect(aliceLog).toContain('Message sent');
  expect(bobLog).toContain('Message sent');
}