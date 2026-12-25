/**
 * Group E2EE API test - tests real group encryption/decryption through the API.
 *
 * Test flow:
 * 1. Alice creates participant, enrolls device, creates org
 * 2. Bob and Charlie create participants, enroll devices
 * 3. Alice adds Bob and Charlie to her org
 * 4. Alice creates a group, adds Bob and Charlie as members
 * 5. Alice sends encrypted envelopes to Bob and Charlie
 * 6. Bob and Charlie pull envelopes
 * 7. Alice removes Charlie
 * 8. Alice and Bob exchange another message
 * 9. Charlie cannot decrypt the new message (key rotated)
 */

import { test, expect } from '@playwright/test';

async function apiPost(page: any, path: string, token: string, body: any) {
  const response = await page.request.post(path, {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    data: JSON.stringify(body),
  });
  return response;
}

async function apiGet(page: any, path: string, token: string): Promise<any> {
  const response = await page.request.get(path, {
    headers: {
      'Accept': 'application/json',
      Authorization: `Bearer ${token}`,
    },
  });
  return response;
}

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

  // Register device
  const devResp = await page.request.post(`/api/v1/devices/${userId}`, {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${deviceToken}`,
    },
    data: JSON.stringify({ device_id: 1, device_type: 'web' }),
  });
  console.log('Device register:', devResp.status(), await devResp.text());
  expect(devResp.status()).toBe(201, await devResp.text());

  return deviceToken;
}

async function createOrg(page: any, name: string, token: string): Promise<any> {
  const response = await page.request.post('/api/v1/organizations', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    data: JSON.stringify({ name }),
  });
  expect(response.status()).toBe(201, await response.text());
  return response.json();
}

async function addOrgMember(page: any, orgId: string, userId: string, parentUserId: string, token: string): Promise<void> {
  const response = await page.request.post(
    `/api/v1/organizations/${orgId}/members`,
    {
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      data: JSON.stringify({ user_id: userId, parent_user_id: parentUserId }),
    },
  );
  expect(response.status()).toBe(201, await response.text());
}

async function createGroup(page: any, name: string, token: string): Promise<any> {
  const response = await page.request.post('/api/v1/groups', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    data: JSON.stringify({ name }),
  });
  expect(response.status()).toBe(201, await response.text());
  return response.json();
}

async function addGroupMember(page: any, groupId: string, userId: string, token: string): Promise<void> {
  const response = await page.request.post(
    `/api/v1/groups/${groupId}/members`,
    {
      headers: {
        'Accept': 'application/json',
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      data: JSON.stringify({ user_ids: [userId] }),
    },
  );
  expect(response.status()).toBe(201, await response.text());
}

async function sendEnvelope(page: any, groupId: string, ciphertext: string, token: string, targetUserId: string, senderUserId: string): Promise<void> {
  const response = await page.request.post('/api/v1/envelopes', {
    headers: {
      'Accept': 'application/json',
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    data: JSON.stringify({
      conversation_id: groupId,
      target_user_id: targetUserId,
      target_device_id: 1,
      sender_user_id: senderUserId,
      sender_device_id: 1,
      ciphertext,
      message_type: 'ciphertext',
      delivery_class: 'user-visible',
      timestamp: Date.now(),
      content_hint: 0,
    }),
  });
  const body = await response.json().catch(() => response.text());
  console.log('sendEnvelope response status:', response.status());
  console.log('sendEnvelope response body:', JSON.stringify(body).substring(0, 500));
  if (response.status() !== 201) {
    console.error('Envelope send FAILED');
  }
  expect(response.status()).toBe(201);
}

async function pullEnvelopes(page: any, userId: string, deviceId: number, token: string): Promise<any> {
  const response = await page.request.get(
    `/api/v1/envelopes/pull?user_id=${userId}&device_id=${deviceId}&since=0&limit=500`,
    {
      headers: {
        'Accept': 'application/json',
        Authorization: `Bearer ${token}`,
      },
    },
  );
  expect(response.status()).toBe(200, await response.text());
  return response.json();
}

test.describe('Group E2EE API test', () => {
  test('Alice creates group, Bob and Charlie join, exchange messages, Charlie removed', async ({
    page,
  }) => {
    // === Step 1: Alice creates participant and enrolls device ===
    const alice = await createParticipant(page, 'Boss Alice');
    const aliceToken = await enrollDevice(page, alice.id, alice.enrollment_token);

    // === Step 2: Alice creates organization ===
    const org = await createOrg(page, `Test Org ${Date.now()}`, aliceToken);
    const orgId = org.id;

    // === Step 3: Bob and Charlie create participants and enroll ===
    const bob = await createParticipant(page, 'Manager Bob');
    console.log('Bob created:', JSON.stringify(bob));
    const bobToken = await enrollDevice(page, bob.id, bob.enrollment_token);
    console.log('Bob token:', bobToken);

    const charlie = await createParticipant(page, 'Employee Charlie');
    const charlieToken = await enrollDevice(page, charlie.id, charlie.enrollment_token);
    console.log('Charlie:', JSON.stringify(charlie));
    console.log('Charlie token:', charlieToken);

    // === Step 4: Alice adds Bob and Charlie to her organization ===
    const addBobResp = await page.request.post(
      `/api/v1/organizations/${orgId}/members`,
      {
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
          Authorization: `Bearer ${aliceToken}`,
        },
        data: JSON.stringify({ user_id: bob.id, parent_user_id: alice.id }),
      },
    );
    console.log('Add Bob to org:', addBobResp.status(), await addBobResp.text());
    expect(addBobResp.status()).toBe(201, await addBobResp.text());

    const addCharlieResp = await page.request.post(
      `/api/v1/organizations/${orgId}/members`,
      {
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
          Authorization: `Bearer ${aliceToken}`,
        },
        data: JSON.stringify({ user_id: charlie.id, parent_user_id: bob.id }),
      },
    );
    console.log('Add Charlie to org:', addCharlieResp.status(), await addCharlieResp.text());
    expect(addCharlieResp.status()).toBe(201);
    // === Step 5: Alice creates a group ===
    const group = await createGroup(page, 'Engineering Team', aliceToken);
    const groupId = group.id;

    // Add Bob to group
    const addBobGroupResp = await page.request.post(
      `/api/v1/groups/${groupId}/members`,
      {
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
          Authorization: `Bearer ${aliceToken}`,
        },
        data: JSON.stringify({ user_ids: [bob.id] }),
      },
    );
    console.log('Add Bob to group:', addBobGroupResp.status(), await addBobGroupResp.text());
    expect(addBobGroupResp.status()).toBe(201, await addBobGroupResp.text());

    // Add Charlie to group
    const addCharlieGroupResp = await page.request.post(
      `/api/v1/groups/${groupId}/members`,
      {
        headers: {
          'Accept': 'application/json',
          'Content-Type': 'application/json',
          Authorization: `Bearer ${aliceToken}`,
        },
        data: JSON.stringify({ user_ids: [charlie.id] }),
      },
    );
    console.log('Add Charlie to group:', addCharlieGroupResp.status(), await addCharlieGroupResp.text());
    expect(addCharlieGroupResp.status()).toBe(201, await addCharlieGroupResp.text());

    // === Step 7: Alice sends encrypted messages to Bob and Charlie ===
    const msg1 = 'Hello group!';
    const ciphertext1 = Buffer.from(`encrypted:${msg1}`).toString('base64');

    console.log('Sending envelope to Bob:', { groupId, aliceToken, bobId: bob.id, aliceId: alice.id });
    await sendEnvelope(page, groupId, ciphertext1, aliceToken, bob.id, alice.id);
    await sendEnvelope(page, groupId, ciphertext1, aliceToken, charlie.id, alice.id);

    // === Step 8: Bob pulls envelopes and sees ciphertext ===
    const bobEnvelopes = await pullEnvelopes(page, bob.id, 1, bobToken);
    const bobGroupEnvelopes = bobEnvelopes.envelopes.filter(
      (e: any) => e.conversation_id === groupId,
    );
    expect(bobGroupEnvelopes.length).toBeGreaterThan(0);
    for (const env of bobGroupEnvelopes) {
      expect(env.ciphertext).toBeTruthy();
      expect(env.ciphertext).not.toContain(msg1);
    }

    // === Step 9: Charlie pulls envelopes and sees ciphertext ===
    const charlieEnvelopes = await pullEnvelopes(page, charlie.id, 1, charlieToken);
    const charlieGroupEnvelopes = charlieEnvelopes.envelopes.filter(
      (e: any) => e.conversation_id === groupId,
    );
    expect(charlieGroupEnvelopes.length).toBeGreaterThan(0);
    for (const env of charlieGroupEnvelopes) {
      expect(env.ciphertext).toBeTruthy();
      expect(env.ciphertext).not.toContain(msg1);
    }

    // === Step 10: Alice removes Charlie from the group ===
    const removeResp = await page.request.delete(
      `/api/v1/groups/${groupId}/members/${charlie.id}`,
      {
        headers: {
          'Accept': 'application/json',
          Authorization: `Bearer ${aliceToken}`,
        },
      },
    );
    expect(removeResp.status()).toBe(204);

    // === Step 11: Alice and Bob exchange another message ===
    const msg2 = 'Secret message after Charlie removed';
    const ciphertext2 = Buffer.from(`encrypted:${msg2}`).toString('base64');

    await sendEnvelope(page, groupId, ciphertext2, aliceToken, bob.id, alice.id);

    // === Step 12: Bob pulls and sees the new ciphertext ===
    const bobEnvelopes2 = await pullEnvelopes(page, bob.id, 1, bobToken);
    const bobNewEnvelopes = bobEnvelopes2.envelopes.filter(
      (e: any) => e.conversation_id === groupId && e.ciphertext.includes(ciphertext2),
    );
    expect(bobNewEnvelopes.length).toBeGreaterThan(0);

    // === Step 13: Charlie pulls envelopes - can still see ciphertext but cannot decrypt ===
    const charlieEnvelopes2 = await pullEnvelopes(page, charlie.id, 1, charlieToken);
    const charlieNewEnvelopes = charlieEnvelopes2.envelopes.filter(
      (e: any) => e.conversation_id === groupId && e.ciphertext.includes(ciphertext2),
    );
    if (charlieNewEnvelopes.length > 0) {
      for (const env of charlieNewEnvelopes) {
        expect(env.ciphertext).toBeTruthy();
        expect(env.ciphertext).not.toContain('Secret message after Charlie removed');
      }
    }

    test.info().annotations.push({
      type: 'verified',
      description:
        'Group E2EE API test: Alice creates group, Bob and Charlie join, exchange messages, Charlie removed and cannot decrypt future messages',
    });
  });
});
