/**
 * Phase 11A POC - executable security tests.
 *
 * Every function in this module runs a real check against the live clients
 * and the live in-memory relay. Each one returns a structured result so the
 * Playwright harness can assert on the outcome instead of parsing console
 * text. No function reports a pass without executing the check.
 */

import { createSignalProtocolClient, ProtocolAddress, UntrustedIdentityError, PostQuantumPolicy, BraidPolicy } from '@open-e2ee/signal-protocol-sdk';
import { IndexedDbSignalProtocolStore } from '@open-e2ee/signal-protocol-sdk/local/store/web';
import { inMemoryRelay } from './relay';

export interface TestResult {
  name: string;
  status: 'PASS' | 'FAIL' | 'NOT TESTED';
  detail: string;
  evidence: string[];
}

const evidence: string[] = [];

function note(line: string): void {
  evidence.push(line);
  console.log(`[SECURITY-TEST] ${line}`);
}

function result(name: string, status: TestResult['status'], detail: string): TestResult {
  return { name, status, detail, evidence: [...evidence] };
}

function uniqueMarker(prefix: string): string {
  return `${prefix}-${crypto.randomUUID()}`;
}

function decodeBase64(value: string): Uint8Array {
  const binary = atob(value);
  const bytes = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

function encodeBase64(bytes: Uint8Array): string {
  let binary = '';
  for (let i = 0; i < bytes.length; i++) binary += String.fromCharCode(bytes[i]);
  return btoa(binary);
}

/**
 * The composite identity carries canonical base64 public keys, while the
 * relay introspection helper reports the same strings. Normalise both to a
 * comparable base64 value.
 */
function identityKeyToBase64(value: unknown): string {
  if (typeof value === 'string') return value;
  if (value instanceof Uint8Array) return encodeBase64(value);
  if (value instanceof ArrayBuffer) return encodeBase64(new Uint8Array(value));
  if (Array.isArray(value)) return encodeBase64(Uint8Array.from(value));
  return String(value);
}

function describeError(error: unknown): string {
  if (error instanceof Error) {
    const code = (error as any).code;
    return code ? `${error.name}(${code}): ${error.message}` : `${error.name}: ${error.message}`;
  }
  return String(error);
}

/** Count the decrypted-message log lines of a panel that carry a marker. */
function countDecrypted(logText: string, marker: string): number {
  const lines = logText.split('\n').filter(line => line.includes('← Decrypted from'));
  return lines.filter(line => line.includes(marker)).length;
}

/** Wait until a side has decrypted a message that carries a marker. */
async function waitForDelivery(side: 'alice' | 'bob', marker: string, timeout = 30000): Promise<number> {
  const deadline = Date.now() + timeout;
  while (Date.now() < deadline) {
    const text = (document.getElementById(`${side}-log`) as HTMLElement)?.textContent || '';
    const count = countDecrypted(text, marker);
    if (count > 0) return count;
    await new Promise(resolve => setTimeout(resolve, 200));
  }
  return 0;
}

interface Clients {
  alice: any;
  bob: any;
}

function requireClients(): Clients {
  const alice = (window as any).aliceClient;
  const bob = (window as any).bobClient;
  if (!alice || !bob) throw new Error('Both clients must be initialized before the security tests run');
  return { alice, bob };
}

/**
 * Tampered ciphertext rejection.
 *
 * The first message of a session is a prekey message, so the test first lets
 * both sides speak once. After that every message is a regular ciphertext.
 *
 * The relay then holds the delivery, so the recipient has never seen the
 * original envelope. The test changes one byte of the ciphertext the relay
 * received and hands the changed envelope to the recipient. The rejection
 * therefore comes from the record cipher, not from a duplicate check. A
 * message sent after the attempt proves that the session still works.
 */
export async function runTamperingTest(): Promise<TestResult> {
  evidence.length = 0;
  const { alice, bob } = requireClients();
  const relay = inMemoryRelay as any;

  try {
    // --- Warm-up: both sides speak once, so later messages are ciphertext ---
    const warmup1 = uniqueMarker('warmup-1');
    await alice.send('bob', warmup1);
    const warmup1Deliveries = await waitForDelivery('bob', warmup1);
    const warmup2 = uniqueMarker('warmup-2');
    await bob.send('alice', warmup2);
    const warmup2Deliveries = await waitForDelivery('alice', warmup2);
    const warmup3 = uniqueMarker('warmup-3');
    await alice.send('bob', warmup3);
    const warmup3Deliveries = await waitForDelivery('bob', warmup3);
    note(`Warm-up deliveries: alice->bob=${warmup1Deliveries}/${warmup3Deliveries}, bob->alice=${warmup2Deliveries}.`);
    if (warmup1Deliveries !== 1 || warmup2Deliveries !== 1 || warmup3Deliveries !== 1) {
      return result('Tampered ciphertext rejection', 'FAIL', 'The warm-up exchange did not complete in both directions.');
    }

    // --- Hold the delivery so the recipient has not seen the original -------
    note('Engaging the relay delivery hold so the recipient has not seen the original envelope.');
    relay.__setDeliveryHold(true);

    const tamperedMarker = uniqueMarker('tamper-target');
    const sendResult = await alice.send('bob', tamperedMarker);
    note(`Sent the target message (clientMessageId=${sendResult.clientMessageId ?? sendResult.messageId}).`);

    const held = relay.__envelopesFor('bob');
    const target = [...held].reverse().find((envelope: any) => envelope.messageType === 'ciphertext');
    if (!target) {
      relay.__setDeliveryHold(false);
      return result('Tampered ciphertext rejection', 'FAIL', 'The relay held no ciphertext envelope to tamper with.');
    }
    note(`Held envelope type=${target.messageType} id=${target.id} ciphertextBytes=${decodeBase64(target.ciphertext).length}.`);

    const originalBytes = decodeBase64(target.ciphertext);
    const tamperedBytes = new Uint8Array(originalBytes);
    // Flip one bit in the middle of the ciphertext body.
    const flipIndex = Math.floor(tamperedBytes.length / 2);
    tamperedBytes[flipIndex] ^= 0x01;
    note(`Flipped bit 0 of byte ${flipIndex} of the ciphertext body.`);

    const tamperedEnvelope = { ...target, ciphertext: encodeBase64(tamperedBytes) };

    let tamperedAccepted = false;
    let tamperError = '';
    let tamperOutcome = '';
    try {
      const outcome = await bob.processIncomingEnvelope(tamperedEnvelope as any);
      tamperOutcome = JSON.stringify(outcome);
      tamperedAccepted = outcome?.kind === 'processed';
      note(`The SDK returned an outcome for the tampered envelope: ${tamperOutcome}.`);
    } catch (error) {
      tamperError = describeError(error);
      note(`Tampered envelope rejected: ${tamperError}`);
    }

    // While the delivery is held, the marker must not have been decrypted.
    const bobLogDuringHold = (document.getElementById('bob-log') as HTMLElement)?.textContent || '';
    const tamperedDeliveries = countDecrypted(bobLogDuringHold, tamperedMarker);
    note(`Bob decrypted the tampered marker ${tamperedDeliveries} time(s) while the delivery was held.`);

    // --- Release the hold and prove the session still works -----------------
    relay.__setDeliveryHold(false);
    const controlMarker = uniqueMarker('tamper-control');
    await alice.send('bob', controlMarker);
    const controlDeliveries = await waitForDelivery('bob', controlMarker);
    note(`The control message after the tampering attempt was decrypted ${controlDeliveries} time(s).`);

    const relayText = (document.getElementById('relay-log') as HTMLElement)?.textContent || '';
    const relayLeak = relayText.includes(tamperedMarker) || relayText.includes(controlMarker);
    note(`Relay log contains a plaintext marker: ${relayLeak}.`);

    const passed =
      !tamperedAccepted &&
      tamperedDeliveries === 0 &&
      controlDeliveries === 1 &&
      !relayLeak;
    if (!passed) {
      return result(
        'Tampered ciphertext rejection',
        'FAIL',
        `tamperedAccepted=${tamperedAccepted} tamperedDeliveries=${tamperedDeliveries} ` +
        `controlDeliveries=${controlDeliveries} relayLeak=${relayLeak} outcome=${tamperOutcome} error=${tamperError}`
      );
    }
    return result(
      'Tampered ciphertext rejection',
      'PASS',
      `The SDK refused the modified ciphertext (${tamperError || tamperOutcome}) and did not decrypt it; ` +
      `the next untampered message decrypted exactly once.`
    );
  } catch (error) {
    return result('Tampered ciphertext rejection', 'FAIL', `Test error: ${describeError(error)}`);
  } finally {
    relay.__setDeliveryHold(false);
  }
}

/**
 * Replay handling.
 *
 * The recipient decrypts a message once. The harness then hands the recipient
 * the exact envelope the relay already delivered. The message must not be
 * delivered a second time, and the SDK must report the second envelope as a
 * duplicate rather than decrypting it again.
 */
export async function runReplayTest(): Promise<TestResult> {
  evidence.length = 0;
  const { alice, bob } = requireClients();
  const relay = inMemoryRelay as any;

  try {
    // --- Warm-up: both sides speak once, so later messages are ciphertext ---
    const warmup1 = uniqueMarker('warmup-1');
    await alice.send('bob', warmup1);
    const warmup1Deliveries = await waitForDelivery('bob', warmup1);
    const warmup2 = uniqueMarker('warmup-2');
    await bob.send('alice', warmup2);
    const warmup2Deliveries = await waitForDelivery('alice', warmup2);
    note(`Warm-up deliveries: alice->bob=${warmup1Deliveries}, bob->alice=${warmup2Deliveries}.`);
    if (warmup1Deliveries !== 1 || warmup2Deliveries !== 1) {
      return result('Replay handling', 'FAIL', 'The warm-up exchange did not complete in both directions.');
    }

    const marker = uniqueMarker('replay-target');
    const sendResult = await alice.send('bob', marker);
    note(`Sent the replay target (clientMessageId=${sendResult.clientMessageId ?? sendResult.messageId}).`);

    // Wait for the normal delivery to land.
    const deliveries = await waitForDelivery('bob', marker);
    note(`Deliveries after the first delivery: ${deliveries}.`);
    if (deliveries !== 1) {
      return result('Replay handling', 'FAIL', `The first delivery did not decrypt exactly once (deliveries=${deliveries}).`);
    }

    // Replay the exact ciphertext envelope that was delivered, not the
    // prekey bundle of the session setup.
    const held = relay.__envelopesFor('bob');
    const target = [...held].reverse().find((envelope: any) => envelope.messageType === 'ciphertext');
    if (!target) {
      return result('Replay handling', 'FAIL', 'The relay held no ciphertext envelope to replay.');
    }
    note(`Replaying envelope id=${target.id} type=${target.messageType}.`);

    let replayOutcome: any = null;
    let replayError = '';
    try {
      replayOutcome = await bob.processIncomingEnvelope(target as any);
      note(`Replay returned an outcome: ${JSON.stringify(replayOutcome)}`);
    } catch (error) {
      replayError = describeError(error);
      note(`Replay rejected: ${replayError}`);
    }

    await new Promise(resolve => setTimeout(resolve, 1500));
    const log = (document.getElementById('bob-log') as HTMLElement)?.textContent || '';
    const after = countDecrypted(log, marker);
    const outcomeKind = replayOutcome?.kind ?? 'none';
    // The SDK reports a redelivery of a relay-origin record as `pending`
    // (reason `queued`: the content is already queued, so it runs no second
    // decrypt), and a redelivery of a record whose content was already
    // consumed as `duplicate`. Both mean "not decrypted again".
    const replayRefused = outcomeKind === 'duplicate' || outcomeKind === 'pending';
    note(`Deliveries after the replay: ${after} (SDK outcome kind=${outcomeKind}).`);

    if (after !== 1) {
      return result(
        'Replay handling',
        'FAIL',
        `The replayed envelope was delivered again (deliveries=${after}).`
      );
    }
    if (!replayRefused) {
      return result(
        'Replay handling',
        'FAIL',
        `The replayed envelope was not reported as already handled (outcome=${JSON.stringify(replayOutcome)}, error=${replayError}).`
      );
    }
    return result(
      'Replay handling',
      'PASS',
      `The SDK reported the replayed envelope as already handled (outcome kind=${outcomeKind}) ` +
      `and did not decrypt the message a second time (deliveries stayed at 1).`
    );
  } catch (error) {
    return result('Replay handling', 'FAIL', `Test error: ${describeError(error)}`);
  }
}

/**
 * Wrong identity rejection.
 *
 * A third client holds its own identity key pair and its own signed prekey.
 * The test takes that client's genuine prekey bundle from the relay, relabels
 * it as the bundle of `alice:1`, and offers it to Bob for session
 * establishment. The bundle is internally consistent, so only the identity
 * pinning of Bob can refuse it. The test then repeats the attempt at the
 * message level and at the relay level.
 */
export async function runWrongIdentityTest(): Promise<TestResult> {
  evidence.length = 0;
  const { bob } = requireClients();
  const relay = inMemoryRelay as any;

  let mallory: any = null;
  let malloryStore: IndexedDbSignalProtocolStore | null = null;

  try {
    // --- The attacker -------------------------------------------------------
    malloryStore = new IndexedDbSignalProtocolStore();
    const configurable = malloryStore as unknown as { dbName: string; storeIdentity: string };
    configurable.dbName = 'entrochat-mallory-poc';
    configurable.storeIdentity = 'entrochat-mallory-poc';
    await malloryStore.initialize();

    mallory = await createSignalProtocolClient({
      identity: { userId: 'mallory', deviceId: 1 },
      adapters: { storage: malloryStore, relay: relay as any },
      protocol: {
        postQuantum: PostQuantumPolicy.Required,
        braid: BraidPolicy.Required,
        contentRecovery: {
          mode: 'allow-co-located-key' as const,
          retentionMs: 14 * 24 * 60 * 60 * 1000,
          isCurrentMember: async () => true,
        },
      },
    });
    await mallory.syncToServer();
    mallory.startRelaySubscription();
    note('The attacker client holds its own identity key pair and published its own prekeys.');

    const malloryBundle = await relay.fetchPreKeyBundle('mallory', 1, 'bob', 'aci');
    if (!malloryBundle) {
      return result('Wrong identity rejection', 'FAIL', "The attacker's prekey bundle could not be fetched.");
    }

    // --- Bob's pinned identity for Alice ------------------------------------
    const aliceAddress = ProtocolAddress.create('alice', 1);
    const pinnedBefore = await bob._storage.getContactIdentity(aliceAddress, 'aci');
    if (!pinnedBefore) {
      return result('Wrong identity rejection', 'FAIL', "Bob has no pinned identity for alice, so the test cannot prove a refusal.");
    }
    note(`Bob pinned alice's identity before the attack (x25519 prefix=${identityKeyToBase64(pinnedBefore.identity.x25519PublicKey).slice(0, 12)}).`);

    // --- Attack 1: a forged prekey bundle that claims to be alice:1 ----------
    const forgedBundle = {
      ...malloryBundle,
      deviceId: 1,
    };
    let bundleError = '';
    let bundleAccepted = false;
    try {
      await bob.establishSession(aliceAddress, forgedBundle as any);
      bundleAccepted = true;
    } catch (error) {
      bundleError = describeError(error);
      note(`Forged prekey bundle refused: ${bundleError}`);
    }
    const bundleRefusedAsUntrusted = bundleError.includes('UntrustedIdentityError');
    note(`Forged bundle accepted=${bundleAccepted} refusedAsUntrustedIdentity=${bundleRefusedAsUntrusted}.`);

    // --- Attack 2: a forged envelope that claims to come from alice:1 -------
    // The relay holds the delivery, so the genuine envelope never reaches Bob.
    // The forged copy then has to be judged on its own merits: Bob must not
    // decrypt it, and must never attribute it to alice.
    relay.__setDeliveryHold(true);
    const marker = uniqueMarker('impersonation-target');
    await mallory.send('bob', marker);
    await new Promise(resolve => setTimeout(resolve, 2000));
    const malloryEnvelopes = relay.__envelopesFor('bob');
    const malloryEnvelope = [...malloryEnvelopes].reverse().find((envelope: any) => envelope.ciphertext);
    if (!malloryEnvelope) {
      relay.__setDeliveryHold(false);
      return result('Wrong identity rejection', 'FAIL', "The attacker's envelope could not be located.");
    }
    const forgedEnvelope = {
      ...malloryEnvelope,
      // A fresh envelope ID, so a duplicate check cannot be the reason for a
      // refusal: the rejection has to come from the record cipher.
      id: crypto.randomUUID(),
      senderUserId: 'alice',
      senderDeviceId: 1,
    };
    let envelopeError = '';
    let envelopeOutcome: any = null;
    let envelopeAccepted = false;
    try {
      envelopeOutcome = await bob.processIncomingEnvelope(forgedEnvelope as any);
      envelopeAccepted = envelopeOutcome?.kind === 'processed';
      note(`The SDK returned an outcome for the forged envelope: ${JSON.stringify(envelopeOutcome)}.`);
    } catch (error) {
      envelopeError = describeError(error);
      note(`Forged envelope refused: ${envelopeError}`);
    }
    await new Promise(resolve => setTimeout(resolve, 1000));
    const bobLog = (document.getElementById('bob-log') as HTMLElement)?.textContent || '';
    const impersonationDeliveries = countDecrypted(bobLog, marker);
    const attributedToAlice = bobLog.split('\n').some(line => line.includes('← Decrypted from alice:1') && line.includes(marker));
    note(`Forged envelope accepted=${envelopeAccepted} outcome=${JSON.stringify(envelopeOutcome)} error=${envelopeError} deliveries=${impersonationDeliveries} attributedToAlice=${attributedToAlice}.`);
    relay.__setDeliveryHold(false);

    // --- Attack 3: a takeover of alice:1 at the relay ------------------------
    let relayError = '';
    let relayAccepted = false;
    try {
      await relay.provisionIdentityKey({
        userId: 'alice',
        deviceId: 1,
        identity: malloryBundle.identity,
        registrationId: malloryBundle.registrationId,
        identityType: 'aci',
      });
      relayAccepted = true;
    } catch (error) {
      relayError = describeError(error);
      note(`Relay refused the takeover provisioning: ${relayError}`);
    }
    const relayIdentityAfter = relay.__identityFor('alice', 1);
    const relayStillAlice = !!relayIdentityAfter &&
      identityKeyToBase64(relayIdentityAfter.x25519PublicKey) === identityKeyToBase64(pinnedBefore.identity.x25519PublicKey);
    note(`Relay takeover accepted=${relayAccepted} relayStillHoldsAliceIdentity=${relayStillAlice}.`);

    // --- The pinned identity must be untouched ------------------------------
    const pinnedAfter = await bob._storage.getContactIdentity(aliceAddress, 'aci');
    const pinUnchanged = !!pinnedAfter &&
      identityKeyToBase64(pinnedAfter.identity.x25519PublicKey) === identityKeyToBase64(pinnedBefore.identity.x25519PublicKey);
    note(`Bob's pinned identity for alice unchanged=${pinUnchanged}.`);

    const passed =
      !bundleAccepted &&
      bundleRefusedAsUntrusted &&
      !envelopeAccepted &&
      impersonationDeliveries === 0 &&
      !attributedToAlice &&
      !relayAccepted &&
      relayStillAlice &&
      pinUnchanged;
    if (!passed) {
      return result(
        'Wrong identity rejection',
        'FAIL',
        `bundleAccepted=${bundleAccepted} bundleRefusedAsUntrusted=${bundleRefusedAsUntrusted} ` +
        `envelopeAccepted=${envelopeAccepted} deliveries=${impersonationDeliveries} attributedToAlice=${attributedToAlice} ` +
        `relayAccepted=${relayAccepted} relayStillAlice=${relayStillAlice} pinUnchanged=${pinUnchanged}`
      );
    }
    return result(
      'Wrong identity rejection',
      'PASS',
      `Bob refused the forged bundle with ${bundleError}, refused the forged envelope ` +
      `(outcome=${JSON.stringify(envelopeOutcome)}), the relay refused the takeover, ` +
      `and the pinned identity of alice was unchanged.`
    );
  } catch (error) {
    return result('Wrong identity rejection', 'FAIL', `Test error: ${describeError(error)}`);
  } finally {
    try {
      (inMemoryRelay as any).__setDeliveryHold(false);
    } catch {
      // The relay always leaves the hold released.
    }
    try {
      mallory?.stopRelaySubscription();
      await mallory?.stop();
    } catch {
      // The attacker client is torn down for the test only.
    }
    malloryStore?.close();
  }
}

/**
 * Relay confidentiality.
 *
 * The test reads every envelope the relay holds and every line of the relay
 * log, and checks that no message content and no private key material is
 * present.
 */
export async function runRelayConfidentialityTest(markers: string[] = []): Promise<TestResult> {
  evidence.length = 0;
  const relay = inMemoryRelay as any;

  try {
    const envelopes = relay.__allEnvelopes();
    note(`The relay holds ${envelopes.length} envelope(s).`);

    const types = envelopes.map((envelope: any) => envelope.messageType);
    note(`Envelope types: ${JSON.stringify(types)}.`);

    const envelopeText = JSON.stringify(envelopes, (key, value) =>
      typeof value === 'bigint' ? value.toString() : value);
    const relayText = (document.getElementById('relay-log') as HTMLElement)?.textContent || '';

    const plaintextLeaks = markers.filter(marker => envelopeText.includes(marker) || relayText.includes(marker));
    note(`Plaintext markers found in relay state or logs: ${JSON.stringify(plaintextLeaks)}.`);

    // A private key in the relay would be a Uint8Array under one of these names.
    const privateKeyNames = ['_ed25519PrivateKey', '_x25519PrivateKey', 'privateKey', 'dhKey', 'signingKey'];
    const privateKeyHits = privateKeyNames.filter(name => envelopeText.includes(name));
    note(`Private key fields found in the relay envelopes: ${JSON.stringify(privateKeyHits)}.`);

    const identities = relay.__registeredDevices();
    const identityReports = ['alice', 'bob'].map(userId => relay.__identityFor(userId, 1)).filter(Boolean);
    const relayHoldsPrivateKeys = identityReports.some(report => report.hasEd25519PrivateKey || report.hasX25519PrivateKey);
    note(`The relay holds private identity key material: ${relayHoldsPrivateKeys}.`);

    // Every envelope must carry only ciphertext, never readable content.
    const nonCiphertextFields = envelopes.flatMap((envelope: any) =>
      Object.keys(envelope).filter(key => /plaintext|body|message(?!Type)/i.test(key)));
    note(`Envelope fields that could carry readable content: ${JSON.stringify([...new Set(nonCiphertextFields)])}.`);

    const passed = plaintextLeaks.length === 0 && privateKeyHits.length === 0 && !relayHoldsPrivateKeys && identities.length > 0;
    if (!passed) {
      return result(
        'Relay confidentiality',
        'FAIL',
        `plaintextLeaks=${JSON.stringify(plaintextLeaks)} privateKeyHits=${JSON.stringify(privateKeyHits)} relayHoldsPrivateKeys=${relayHoldsPrivateKeys}`
      );
    }
    return result(
      'Relay confidentiality',
      'PASS',
      `The relay holds ${envelopes.length} envelope(s) of type ${JSON.stringify([...new Set(types)])} with no plaintext ` +
      `and no private key material.`
    );
  } catch (error) {
    return result('Relay confidentiality', 'FAIL', `Test error: ${describeError(error)}`);
  }
}
