/**
 * Debug test for group enrollment
 */
import { test, expect } from '@playwright/test';

async function createParticipant(page: any, name: string): Promise<any> {
  const response = await page.request.post('/api/participants', {
    headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
    data: JSON.stringify({ display_name: name }),
  });
  expect(response.status()).toBe(201, await response.text());
  return response.json();
}

async function enrollDevice(page: any, userId: string, enrollmentToken: string): Promise<string> {
  const response = await page.request.post('/api/v1/auth/device-token', {
    headers: { 'Accept': 'application/json', 'Content-Type': 'application/json' },
    data: JSON.stringify({ user_id: userId, device_id: 1, credentials: { enrollment_token: enrollmentToken } }),
  });
  expect(response.status()).toBe(201, await response.text());
  return (await response.json()).device_token;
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
  console.log('Add member:', response.status(), await response.text());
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
  console.log('Add group member:', response.status(), await response.text());
  expect(response.status()).toBe(201, await response.text());
}

test.describe('Debug enrollment', () => {
  test('Debug group membership', async ({ page }) => {
    // Alice creates participant
    const alice = await createParticipant(page, 'Boss Alice');
    console.log('Alice:', JSON.stringify(alice));
    const aliceToken = await enrollDevice(page, alice.id, alice.enrollment_token);

    // Alice creates org
    const org = await createOrg(page, `Test Org ${Date.now()}`, aliceToken);
    const orgId = org.id;
    console.log('Org:', JSON.stringify(org));

    // Bob creates participant
    const bob = await createParticipant(page, 'Manager Bob');
    const bobToken = await enrollDevice(page, bob.id, bob.enrollment_token);
    console.log('Bob:', JSON.stringify(bob));

    // Alice adds Bob to org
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
    expect(addBobResp.status()).toBe(201);

    // Alice creates group
    const group = await createGroup(page, 'Engineering Team', aliceToken);
    const groupId = group.id;
    console.log('Group:', JSON.stringify(group));

    // Alice adds Bob to group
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
    console.log('Add Bob to group:', addBobResp.status(), await addBobResp.text());
    expect(addBobResp.status()).toBe(201, await addBobResp.text());
  });
});
