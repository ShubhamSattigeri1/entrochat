import { expect, Page } from '@playwright/test';

export const BASE_URL = 'http://localhost:3001';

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

/** Load the PoC page and wait for the module entry point to run. */
export async function openPoc(page: Page): Promise<void> {
  await page.goto(BASE_URL);
  await page.waitForLoadState('networkidle');
  await expect.poll(async () => page.evaluate(() => typeof (window as any).inMemoryRelay === 'object')).toBe(true);
}

/**
 * The standard PoC setup: initialise both clients, connect both to the relay
 * and confirm the safety numbers on both sides.
 */
export async function setupVerifiedSession(page: Page): Promise<void> {
  await openPoc(page);

  await clickAndWaitFor(page, 'alice-init', 'alice-log', 'Alice initialized successfully');
  await clickAndWaitFor(page, 'bob-init', 'bob-log', 'Bob initialized successfully');
  await clickAndWaitFor(page, 'alice-connect', 'alice-log', 'Connected to relay!');
  await clickAndWaitFor(page, 'bob-connect', 'bob-log', 'Connected to relay!');
  await clickAndWaitFor(page, 'alice-verify', 'alice-log', 'Safety number confirmed!');
  await clickAndWaitFor(page, 'bob-verify', 'bob-log', 'Safety number confirmed!');
}

/** Read the safety number panel of one side. */
export async function safetyNumber(page: Page, side: 'alice' | 'bob'): Promise<string> {
  return (await page.locator(`#${side}-safety`).textContent()) || '';
}

/** The numeric safety number of one side, without the fingerprint line. */
export function numericSafetyNumber(text: string): string {
  const line = text.split('\n').find(entry => entry.startsWith('Numeric:'));
  return (line || '').trim();
}

/** Send a message from one side and wait for the other side to decrypt it. */
export async function sendAndExpectDecryption(
  page: Page,
  from: 'alice' | 'bob',
  to: 'alice' | 'bob',
  message: string,
  timeout = 60000
): Promise<void> {
  await page.fill(`#${from}-message`, message);
  await clickAndWaitFor(page, `${from}-send`, `${from}-log`, `Sent: "${message}"`, timeout);
  await waitForLog(page, `${to}-log`, `Decrypted from`, timeout);
  await expect
    .poll(async () => (await logText(page, `${to}-log`)).includes(`"${message}"`), { timeout })
    .toBe(true);
}
