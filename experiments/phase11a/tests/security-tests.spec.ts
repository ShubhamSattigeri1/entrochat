import { test, expect } from '@playwright/test';
import { setupVerifiedSession, logText } from './helpers';

test.describe('Phase 11A security tests', () => {
  test.beforeEach(async ({ page }) => {
    await setupVerifiedSession(page);
  });

  test('Tampered ciphertext is rejected', async ({ page }) => {
    const outcome = await page.evaluate(async () => await (window as any).testTampering());
    console.log(JSON.stringify(outcome, null, 2));
    expect(outcome.status).toBe('PASS');
    expect(outcome.detail).toMatch(/refused|rejected/i);
  });

  test('A replayed envelope does not deliver the message again', async ({ page }) => {
    const outcome = await page.evaluate(async () => await (window as any).testReplay());
    console.log(JSON.stringify(outcome, null, 2));
    expect(outcome.status).toBe('PASS');
    expect(outcome.detail).toMatch(/already handled/i);
  });

  test('A client with the wrong identity cannot impersonate the recipient', async ({ page }) => {
    const outcome = await page.evaluate(async () => await (window as any).testWrongIdentity());
    console.log(JSON.stringify(outcome, null, 2));
    expect(outcome.status).toBe('PASS');
    expect(outcome.detail).toMatch(/UntrustedIdentityError/);

    // The attacker never appears as a decrypted message from alice.
    const bobLog = await logText(page, 'bob-log');
    expect(bobLog).not.toMatch(/← Decrypted from alice:1: ".*impersonation-target/);
  });
});
