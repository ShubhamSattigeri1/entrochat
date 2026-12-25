import { test, expect } from '@playwright/test';

async function createParticipant(page: any, name: string): Promise<any> {
  const response = await page.request.post('/api/participants', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
    },
    data: JSON.stringify({ display_name: name }),
  });
  expect(response.status()).toBe(201, await response.text());
  return response.json();
}

async function enrollDevice(page: any, userId: string, enrollmentToken: string): Promise<string> {
  console.log(`Enrolling device for user ${userId} with enrollmentToken: ${enrollmentToken}`);
  const tokenResp = await page.request.post('/api/v1/auth/device-token', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
    },
    data: JSON.stringify({
      user_id: userId,
      device_id: 1,
      credentials: { enrollment_token: enrollmentToken },
    }),
  });
  expect(tokenResp.status()).toBe(201, await tokenResp.text());
  const tokenData = await tokenResp.json();
  const deviceToken = tokenData.device_token;
  console.log(`Enrollment response for user ${userId}: ${tokenResp.status()}, token: ${deviceToken}`);

  const devResp = await page.request.post(`/api/v1/devices/${userId}`, {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${deviceToken}`,
    },
    data: JSON.stringify({ device_id: 1, device_type: 'web' }),
  });
  console.log(`Device registration response: status=${devResp.status()}, body=${await devResp.text()}`);
  expect(devResp.status()).toBe(201, await devResp.text());
  return deviceToken;
}

test.describe('Debug enrollment', () => {
  test('Debug enrollment flow', async ({ page }) => {
    const alice = await createParticipant(page, 'Alice');
    console.log('Alice created:', JSON.stringify(alice));
    const aliceToken = await enrollDevice(page, alice.id, alice.enrollment_token);
    console.log('Alice token:', aliceToken);

    const bob = await createParticipant(page, 'Manager Bob');
    const bobToken = await enrollDevice(page, bob.id, bob.enrollment_token);
    console.log('Bob:', JSON.stringify(bob));
    console.log('Bob token:', bobToken);
  });
});
