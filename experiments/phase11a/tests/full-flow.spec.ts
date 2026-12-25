import { test, expect } from '@playwright/test';
import {
  setupVerifiedSession,
  sendAndExpectDecryption,
  logText,
  safetyNumber,
  numericSafetyNumber,
  openPoc,
} from './helpers';

test.describe('Phase 11A full encrypted exchange', () => {
  test('Alice and Bob exchange encrypted messages in both directions', async ({ page }) => {
    await setupVerifiedSession(page);

    // --- Safety numbers ----------------------------------------------------
    const aliceSafety = await safetyNumber(page, 'alice');
    const bobSafety = await safetyNumber(page, 'bob');
    expect(numericSafetyNumber(aliceSafety)).toMatch(/^Numeric: \d{5}( \d{5}){11}$/);
    expect(numericSafetyNumber(bobSafety)).toBe(numericSafetyNumber(aliceSafety));
    const aliceFingerprint = aliceSafety.split('\n').find(line => line.startsWith('Fingerprint:'));
    const bobFingerprint = bobSafety.split('\n').find(line => line.startsWith('Fingerprint:'));
    expect(bobFingerprint).toBe(aliceFingerprint);
    console.log(`Safety number (both sides): ${numericSafetyNumber(aliceSafety)}`);

    // --- Alice -> Bob -------------------------------------------------------
    // The initiator's first message opens the session and therefore travels as
    // a prekey bundle. The responder's first message is already a regular
    // ciphertext, because it fetched the initiator's prekey bundle while it
    // connected. Each side therefore sends twice, so the relay carries a
    // regular ciphertext in both directions.
    const aliceMessage = 'Hello Bob from Alice!';
    await sendAndExpectDecryption(page, 'alice', 'bob', aliceMessage);
    const bobLog = await logText(page, 'bob-log');
    expect(bobLog).toContain(`← Decrypted from alice:1: "${aliceMessage}"`);

    // --- Bob -> Alice -------------------------------------------------------
    const bobMessage = 'Hello Alice from Bob!';
    await sendAndExpectDecryption(page, 'bob', 'alice', bobMessage);
    const aliceLog = await logText(page, 'alice-log');
    expect(aliceLog).toContain(`← Decrypted from bob:1: "${bobMessage}"`);

    // --- Alice -> Bob, now as a regular ciphertext --------------------------
    const aliceMessage2 = 'Second message from Alice';
    await sendAndExpectDecryption(page, 'alice', 'bob', aliceMessage2);

    // --- Bob -> Alice, now as a regular ciphertext --------------------------
    const bobMessage2 = 'Second message from Bob';
    await sendAndExpectDecryption(page, 'bob', 'alice', bobMessage2);

    // --- The relay only ever saw encrypted envelopes -----------------------
    const relayLog = await logText(page, 'relay-log');
    expect(relayLog).not.toContain(aliceMessage);
    expect(relayLog).not.toContain(aliceMessage2);
    expect(relayLog).not.toContain(bobMessage);
    expect(relayLog).not.toContain(bobMessage2);
    expect(relayLog).toContain('Received envelope: prekey_bundle from alice:1 to bob:1');
    expect(relayLog).toContain('Received envelope: ciphertext from alice:1 to bob:1');
    expect(relayLog).toContain('Received envelope: ciphertext from bob:1 to alice:1');
    expect(relayLog).not.toContain('STALE_DEVICE');
    expect(relayLog).not.toContain('DEVICE_SET_MISMATCH');
  });

  test('The relay holds no plaintext and no private key material', async ({ page }) => {
    await setupVerifiedSession(page);

    const marker = 'Relay confidentiality probe 42';
    await sendAndExpectDecryption(page, 'alice', 'bob', marker);
    await sendAndExpectDecryption(page, 'bob', 'alice', marker);

    const outcome = await page.evaluate(async () => {
      return await (window as any).testRelayConfidentiality();
    });
    console.log(JSON.stringify(outcome, null, 2));
    expect(outcome.status).toBe('PASS');
  });

  test('The content recovery decision matches the co-located key custody of the IndexedDB store', async ({ page }) => {
    await setupVerifiedSession(page);

    const status = await page.evaluate(() => {
      const w = window as any;
      return {
        alice: w.aliceClient.contentRecoveryStatus,
        bob: w.bobClient.contentRecoveryStatus,
        aliceProtection: w.aliceClient._storage.protection,
        bobProtection: w.bobClient._storage.protection,
      };
    });
    console.log(JSON.stringify(status, null, 2));

    // The store declares a record cipher with a co-located key.
    expect(status.aliceProtection.atRest).toBe('record-cipher');
    expect(status.aliceProtection.keyCustody).toBe('same-origin');

    // The SDK derives the `co-located` level from that declaration.
    expect(status.alice.level).toBe('co-located');
    expect(status.bob.level).toBe('co-located');

    // `allow-co-located-key` is the only mode that lets a co-located store
    // keep resendable content, so the client keeps it.
    expect(status.alice.mode).toBe('allow-co-located-key');
    expect(status.alice.enabled).toBe(true);
    expect(status.alice.reason).toBeUndefined();
    expect(status.bob.enabled).toBe(true);
  });

  test('A fresh relay session registers the client registration IDs', async ({ page }) => {
    await openPoc(page);

    const before = await page.evaluate(async () => {
      const w = window as any;
      return { databases: (await indexedDB.databases()).map((d: any) => d.name).sort() };
    });
    expect(before.databases).toEqual([]);

    await setupVerifiedSession(page);

    const state = await page.evaluate(async () => {
      const w = window as any;
      const relay = w.inMemoryRelay;
      const read = async (who: 'alice' | 'bob', peer: 'bob' | 'alice') => {
        const client = w[`${who}Client`];
        const storage = client._storage;
        const identity = await storage.getIdentityKey('aci');
        const manager = client.sesameManager;
        return {
          ownRegistrationId: identity.registrationId,
          remoteRegistrationId: await manager.getRemoteRegistrationId(peer, 1),
        };
      };
      return {
        databases: (await indexedDB.databases()).map((d: any) => d.name).sort(),
        relayDevices: relay.__registeredDevices(),
        alice: await read('alice', 'bob'),
        bob: await read('bob', 'alice'),
      };
    });
    console.log(JSON.stringify(state, null, 2));

    // Two separate databases.
    expect(state.databases).toEqual(['entrochat-alice-poc', 'entrochat-bob-poc']);

    // The relay stores exactly the registration ID the client generated.
    const aliceDevice = state.relayDevices.find((d: any) => d.userId === 'alice');
    const bobDevice = state.relayDevices.find((d: any) => d.userId === 'bob');
    expect(aliceDevice.registrationId).toBe(state.alice.ownRegistrationId);
    expect(bobDevice.registrationId).toBe(state.bob.ownRegistrationId);

    // Each session pins the peer's registration ID.
    expect(state.alice.remoteRegistrationId).toBe(state.bob.ownRegistrationId);
    expect(state.bob.remoteRegistrationId).toBe(state.alice.ownRegistrationId);
  });
});
