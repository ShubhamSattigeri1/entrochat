import { test, expect, type BrowserContext, type Page } from '@playwright/test';

async function registerParticipant(page: Page, name: string): Promise<void> {
  await page.goto('/');
  await expect(page.locator('#display-name')).toBeVisible();
  await page.fill('#display-name', name);
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByRole('heading', { name: 'Device Registration' })).toBeVisible();

  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Registering device', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page.getByText('Generating your cryptographic identity', { exact: false })).toBeVisible();
  await page.getByRole('button', { name: 'Continue' }).click();

  // Organization screen: skip organization (users not in an org can still
  // converse — backward compatibility)
  await expect(page.getByRole('heading', { name: 'Organization' })).toBeVisible({ timeout: 30_000 });
  await page.getByRole('button', { name: /Skip organization/ }).click();
  await expect(page.getByText('Available conversations')).toBeVisible({ timeout: 120_000 });
}

async function createConversation(page: Page): Promise<{ id: string; joinToken: string }> {
  const responsePromise = page.waitForResponse(
    (response) => response.url().endsWith('/api/conversations') &&
      response.request().method() === 'POST' && response.status() === 201,
  );
  await page.getByRole('button', { name: 'Create conversation' }).click();
  const body = await (await responsePromise).json();
  await expect(page.getByRole('textbox', { name: 'Write a message' })).toBeVisible();
  expect(body.id).toMatch(/^[0-9a-f-]{36}$/);
  expect(body.join_token).toBeTruthy();
  return { id: body.id, joinToken: body.join_token };
}

async function joinConversation(page: Page, id: string, joinToken: string): Promise<void> {
  await page.locator('#conversation-id').fill(id);
  await page.locator('#join-token').fill(joinToken);
  await page.getByRole('button', { name: 'Join conversation' }).click();
  await expect(page.getByRole('textbox', { name: 'Write a message' })).toBeVisible();
}

async function expectConnected(page: Page): Promise<void> {
  await expect(page.locator('.connection-status')).toHaveText(/Connected/, { timeout: 60_000 });
}

async function expectBothParticipants(page: Page): Promise<void> {
  await expect(page.locator('.participant-tag')).toHaveCount(2, { timeout: 30_000 });
  await expect(page.getByRole('button', { name: 'Send message' })).toBeVisible();
}

async function sendMessage(page: Page, peer: Page, content: string): Promise<void> {
  await page.getByRole('textbox', { name: 'Write a message' }).fill(content);
  await page.getByRole('button', { name: 'Send message' }).click();
  await expect(page.locator('.message-area').getByText(content, { exact: true })).toBeVisible({ timeout: 60_000 });
  await expect(peer.locator('.message-area').getByText(content, { exact: true })).toBeVisible({ timeout: 60_000 });
}

async function storedIdentity(page: Page): Promise<{ participantId: string; deviceId: number; databases: string[] }> {
  return page.evaluate(async () => {
    const participant = JSON.parse(localStorage.getItem('entrochat.participant')!);
    const device = JSON.parse(localStorage.getItem('entrochat.device')!);
    return {
      participantId: participant.id,
      deviceId: device.deviceId,
      databases: (await indexedDB.databases()).map((database) => database.name || ''),
    };
  });
}

test.describe.configure({ mode: 'serial' });

test('critical Alice-Bob encrypted workflow with refresh and reconnect', async ({ browser }, testInfo) => {
  test.setTimeout(300_000);
  const aliceContext = await browser.newContext();
  const bobContext = await browser.newContext();
  const alice = await aliceContext.newPage();
  const bob = await bobContext.newPage();
  const envelopeBodies: string[] = [];
  const ticketRequests: string[] = [];

  for (const [label, page] of [['Alice', alice], ['Bob', bob]] as const) {
    page.on('request', (request) => {
      if (request.method() === 'POST' && new URL(request.url()).pathname === '/api/v1/envelopes') {
        envelopeBodies.push(request.postData() || '');
      }
      if (label === 'Bob' && request.method() === 'POST' && request.url().includes('/api/v1/ws/ticket')) {
        ticketRequests.push(request.url());
      }
    });
  }

  try {
    const suffix = `${Date.now()}-${testInfo.workerIndex}`;
    await Promise.all([
      registerParticipant(alice, `Alice-${suffix}`),
      registerParticipant(bob, `Bob-${suffix}`),
    ]);

    const [aliceIdentity, bobIdentity] = await Promise.all([storedIdentity(alice), storedIdentity(bob)]);
    expect(aliceIdentity.participantId).not.toBe(bobIdentity.participantId);
    expect(aliceIdentity.deviceId).toBe(1);
    expect(bobIdentity.deviceId).toBe(1);
    expect(aliceIdentity.databases).toContain(`entrochat-${aliceIdentity.participantId}`);
    expect(bobIdentity.databases).toContain(`entrochat-${bobIdentity.participantId}`);
    expect(aliceIdentity.databases).not.toContain(`entrochat-${bobIdentity.participantId}`);
    expect(bobIdentity.databases).not.toContain(`entrochat-${aliceIdentity.participantId}`);

    const room = await createConversation(alice);
    await joinConversation(bob, room.id, room.joinToken);
    await Promise.all([expectConnected(alice), expectConnected(bob)]);
    await Promise.all([expectBothParticipants(alice), expectBothParticipants(bob)]);
    await expect(alice.locator('.participant-strip')).toContainText(`Bob-${suffix}`);

    const a1 = `Alice one ${suffix}`;
    const a2 = `Alice two ${suffix}`;
    const b1 = `Bob one ${suffix}`;
    const b2 = `Bob two ${suffix}`;
    await sendMessage(alice, bob, a1);
    await sendMessage(alice, bob, a2);
    await sendMessage(bob, alice, b1);
    await sendMessage(bob, alice, b2);

    expect(envelopeBodies.length).toBeGreaterThanOrEqual(4);
    for (const body of envelopeBodies) {
      const parsed = JSON.parse(body);
      expect(parsed.ciphertext).toBeTruthy();
      expect(parsed.conversation_id).toBe(room.id);
      expect([0, 1, 2]).toContain(parsed.content_hint);
      for (const plaintext of [a1, a2, b1, b2]) expect(body).not.toContain(plaintext);
    }

    // Safety numbers are independently generated but must describe the same pair.
    await alice.getByRole('button', { name: 'Verify Identity' }).click();
    await expect(alice.locator('.safety-number-display code')).not.toBeEmpty({ timeout: 60_000 });
    await bob.getByRole('button', { name: 'Verify Identity' }).click();
    await expect(bob.locator('.safety-number-display code')).not.toBeEmpty({ timeout: 60_000 });
    const aliceSafety = await alice.locator('.safety-number-display code').innerText();
    const bobSafety = await bob.locator('.safety-number-display code').innerText();
    expect(aliceSafety.replace(/\s/g, '')).toMatch(/^\d{60}$/);
    expect(aliceSafety).toBe(bobSafety);
    await alice.getByRole('button', { name: 'Confirm Verification' }).click();
    await bob.getByRole('button', { name: 'Confirm Verification' }).click();
    await expect(alice.locator('.verification-status-banner')).toContainText('Verified');
    await expect(bob.locator('.verification-status-banner')).toContainText('Verified');
    await alice.getByRole('button', { name: 'Close', exact: true }).click();
    await bob.getByRole('button', { name: 'Close', exact: true }).click();

    await alice.screenshot({ path: '../docs/evidence/critical-alice-before-refresh.png', fullPage: true });
    await Promise.all([alice.reload(), bob.reload()]);
    await Promise.all([
      expect(alice.getByRole('textbox', { name: 'Write a message' })).toBeVisible({ timeout: 120_000 }),
      expect(bob.getByRole('textbox', { name: 'Write a message' })).toBeVisible({ timeout: 120_000 }),
    ]);
    await Promise.all([expectConnected(alice), expectConnected(bob)]);
    await expect(alice.locator('.message-area').getByText(a1, { exact: true })).toBeVisible();
    await expect(bob.locator('.message-area').getByText(a1, { exact: true })).toBeVisible();

    const afterRefresh = `After refresh ${suffix}`;
    await sendMessage(alice, bob, afterRefresh);

    // A real offline transition closes Bob's socket. Reconnection must obtain
    // another single-use ticket rather than reusing the consumed ticket.
    const ticketsBeforeOffline = ticketRequests.length;
    await bobContext.setOffline(true);
    await bobContext.setOffline(false);
    await expect.poll(() => ticketRequests.length, { timeout: 60_000 }).toBeGreaterThan(ticketsBeforeOffline);
    await expectConnected(bob);
    const afterReconnect = `After reconnect ${suffix}`;
    await sendMessage(bob, alice, afterReconnect);

    await bob.screenshot({ path: '../docs/evidence/critical-bob-after-reconnect.png', fullPage: true });
    await aliceContext.close();
    await expectConnected(bob);
    const afterAliceClosed = `Bob independent ${suffix}`;
    await bob.getByRole('textbox', { name: 'Write a message' }).fill(afterAliceClosed);
    await bob.getByRole('button', { name: 'Send message' }).click();
    await expect(bob.locator('.message-area').getByText(afterAliceClosed, { exact: true })).toBeVisible({ timeout: 60_000 });
    await bob.screenshot({ path: '../docs/evidence/critical-bob-after-alice-close.png', fullPage: true });

    testInfo.annotations.push({ type: 'verified', description: 'Independent identities, E2EE both directions, ciphertext requests, refresh, reconnect, and context independence' });
  } finally {
    await aliceContext.close().catch(() => {});
    await bobContext.close();
  }
});

test('invalid invitation is rejected without opening the room', async ({ browser }) => {
  const aliceContext = await browser.newContext();
  const bobContext = await browser.newContext();
  try {
    const alice = await aliceContext.newPage();
    const bob = await bobContext.newPage();
    const suffix = `invite-${Date.now()}`;
    await registerParticipant(alice, `Alice-${suffix}`);
    await registerParticipant(bob, `Bob-${suffix}`);
    const room = await createConversation(alice);
    await bob.locator('#conversation-id').fill(room.id);
    await bob.locator('#join-token').fill('not-the-invitation');
    await bob.getByRole('button', { name: 'Join conversation' }).click();
    await expect(bob.getByRole('alert')).toContainText('valid conversation invitation');
    await expect(bob.getByText('Available conversations')).toBeVisible();
  } finally {
    await aliceContext.close();
    await bobContext.close();
  }
});
