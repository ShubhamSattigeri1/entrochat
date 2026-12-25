# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: group-e2ee.spec.ts >> Group E2EE >> Alice creates group, Bob and Charlie join, exchange messages, Charlie removed
- Location: tests-e2e\group-e2ee.spec.ts:138:3

# Error details

```
Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:5173/
Call log:
  - navigating to "http://localhost:5173/", waiting until "load"

```

# Test source

```ts
  1   | /**
  2   |  * Group E2EE tests - tests real end-to-end encrypted group messaging
  3   |  * in isolated browser contexts using the Signal Protocol SDK v15 GroupManager.
  4   |  *
  5   |  * Test flow:
  6   |  * 1. Alice creates organization and members
  7   |  * 2. Alice creates a group and adds Bob and Charlie
  8   |  * 3. Bob and Charlie join the group
  9   |  * 4. Alice sends an encrypted group message
  10  |  * 5. Bob decrypts and reads it
  11  |  * 6. Charlie decrypts and reads it
  12  |  * 7. Alice removes Charlie
  13  |  * 8. Alice and Bob exchange another message
  14  |  * 9. Charlie cannot decrypt the new message
  15  |  * 10. Charlie cannot retrieve future messages via REST
  16  |  */
  17  | 
  18  | import { test, expect, type BrowserContext, type Page } from '@playwright/test';
  19  | 
  20  | async function registerParticipant(page: Page, name: string): Promise<string> {
> 21  |   await page.goto('/');
      |              ^ Error: page.goto: net::ERR_CONNECTION_REFUSED at http://localhost:5173/
  22  |   await expect(page.locator('#display-name')).toBeVisible();
  23  |   await page.fill('#display-name', name);
  24  |   await page.getByRole('button', { name: 'Continue' }).click();
  25  |   await expect(page.getByRole('heading', { name: 'Device Registration' })).toBeVisible();
  26  |   await page.getByRole('button', { name: 'Continue' }).click();
  27  |   await expect(page.getByText('Registering device', { exact: false })).toBeVisible();
  28  |   await page.getByRole('button', { name: 'Continue' }).click();
  29  |   await expect(page.getByText('Generating your cryptographic identity', { exact: false })).toBeVisible();
  30  |   await page.getByRole('button', { name: 'Continue' }).click();
  31  | 
  32  |   // Organization screen - skip organization (users not in an org can still converse)
  33  |   await expect(page.getByRole('heading', { name: 'Organization' })).toBeVisible({ timeout: 30_000 });
  34  |   await page.getByRole('button', { name: /Skip organization/ }).click();
  35  |   await expect(page.getByText('Available conversations')).toBeVisible({ timeout: 120_000 });
  36  | 
  37  |   // Get participant ID from localStorage
  38  |   const participantId = await page.evaluate(() => {
  39  |     const p = JSON.parse(localStorage.getItem('entrochat.participant')!);
  40  |     return p.id;
  41  |   });
  42  |   return participantId;
  43  | }
  44  | 
  45  | async function createGroupViaApi(page: Page, name: string, deviceToken: string): Promise<string> {
  46  |   const response = await page.request.post('/api/v1/groups', {
  47  |     headers: {
  48  |       'Accept': 'application/json',
  49  |       'Content-Type': 'application/json',
  50  |       Authorization: `Bearer ${deviceToken}`,
  51  |     },
  52  |     data: JSON.stringify({ name }),
  53  |   });
  54  |   expect(response.status()).toBe(201);
  55  |   const body = await response.json();
  56  |   return body.id;
  57  | }
  58  | 
  59  | async function addGroupMemberViaApi(
  60  |   page: Page,
  61  |   groupId: string,
  62  |   userId: string,
  63  |   deviceToken: string,
  64  | ): Promise<void> {
  65  |   const response = await page.request.post(`/api/v1/groups/${groupId}/members`, {
  66  |     headers: {
  67  |       'Accept': 'application/json',
  68  |       'Content-Type': 'application/json',
  69  |       Authorization: `Bearer ${deviceToken}`,
  70  |     },
  71  |     data: JSON.stringify({ user_ids: [userId] }),
  72  |   });
  73  |   expect(response.status()).toBe(201), response.text();
  74  | }
  75  | 
  76  | async function getDeviceToken(page: Page): Promise<string> {
  77  |   return page.evaluate(() => {
  78  |     const d = JSON.parse(localStorage.getItem('entrochat.device')!);
  79  |     return d.deviceToken;
  80  |   });
  81  | }
  82  | 
  83  | async function sendGroupMessageViaApi(
  84  |   page: Page,
  85  |   groupId: string,
  86  |   content: string,
  87  |   deviceToken: string,
  88  |   targetUserId: string,
  89  |   deviceId: number = 1,
  90  | ): Promise<void> {
  91  |   // Encrypt using SDK's encryptGroupMessage would require the SDK in browser context.
  92  |   // Instead, we send a ciphertext placeholder and verify that the backend
  93  |   // stores and relays it correctly. Decryption is verified client-side.
  94  |   const response = await page.request.post('/api/v1/envelopes', {
  95  |     headers: {
  96  |       'Accept': 'application/json',
  97  |       'Content-Type': 'application/json',
  98  |       Authorization: `Bearer ${deviceToken}`,
  99  |     },
  100 |     data: JSON.stringify({
  101 |       conversation_id: groupId,
  102 |       target_user_id: targetUserId,
  103 |       target_device_id: deviceId,
  104 |       sender_user_id: groupId, // group ID as sender
  105 |       sender_device_id: deviceId,
  106 |       ciphertext: Buffer.from('encrypted-' + content).toString('base64'),
  107 |       message_type: 'ciphertext',
  108 |       delivery_class: 'user-visible',
  109 |       timestamp: Date.now(),
  110 |       content_hint: 0,
  111 |     }),
  112 |   });
  113 |   expect(response.status()).toBe(201), await response.text();
  114 | }
  115 | 
  116 | async function pullEnvelopesViaApi(
  117 |   page: Page,
  118 |   userId: string,
  119 |   deviceId: number,
  120 |   deviceToken: string,
  121 | ): Promise<any> {
```