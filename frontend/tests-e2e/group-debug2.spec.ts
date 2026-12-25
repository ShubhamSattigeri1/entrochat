import { test, expect } from '@playwright/test';

async function createParticipant(page: any, name: string): Promise<any> {
  const response = await page.request.post('/api/participants', {
    headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
    data: JSON.stringify({ display_name: name }),
  });
  console.log('Create participant:', response.status(), await response.text());
  expect(response.status()).toBe(201, await response.text());
  return response.json();
}

async function enrollDevice(page: any, userId: string, enrollmentToken: string): Promise<string> {
  const tokenResp = await page.request.post('/api/v1/auth/device-token', {
    headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
    data: JSON.stringify({ user_id: userId, device_id: 1, credentials: { enrollment_token: enrollmentToken } }),
  });
  expect(tokenResp.status()).toBe(201, await tokenResp.text());
  const tokenData = await tokenResp.json();
  const deviceToken = tokenData.device_token;
  console.log('Device token for', userId, ':', deviceToken);
  return deviceToken;
}

async function registerDevice(page: any, deviceToken: string, deviceId: number): Promise<any> {
  const response = await page.request.post('/api/v1/devices', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${deviceToken}`,
    },
    data: JSON.stringify({ device_id: deviceId, device_type: 'web' }),
  });
  console.log(`Register device ${deviceId}:`, response.status(), await response.text());
  return response;
}

test.describe('Debug device enrollment', () => {
  test('Debug device enrollment', async ({ page }) => {
    const alice = await createParticipant(page, 'Boss Alice');
    console.log('Alice:', JSON.stringify(alice));
    const aliceToken = await enrollDevice(page, alice.id, alice.enrollment_token);
    console.log('Alice token:', aliceToken);
    
    // Try to register Alice's device
    const devResp = await page.request.post('/api/v1/devices', {
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${aliceToken}`,
      },
      data: JSON.stringify({ device_id: 1, device_type: 'web' }),
    });
    console.log('Alice device registration:', devResp.status(), await devResp.text());
  });
});
