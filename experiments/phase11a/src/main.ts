/**
 * Phase 11A POC - Main entry point
 * Initializes the in-memory relay and exposes test functions globally
 */

import { startRelay, stopRelay, inMemoryRelay } from './relay';
import './client';
import {
  runTamperingTest,
  runReplayTest,
  runWrongIdentityTest,
  runRelayConfidentialityTest,
  type TestResult,
} from './security-tests';

// Extend Window interface for global access
declare global {
  interface Window {
    aliceClient: any;
    bobClient: any;
    inMemoryRelay: any;
    initAlice: () => Promise<void>;
    connectAlice: () => Promise<void>;
    disconnectAlice: () => Promise<void>;
    aliceSend: () => Promise<void>;
    verifyAlice: () => Promise<void>;
    initBob: () => Promise<void>;
    connectBob: () => Promise<void>;
    disconnectBob: () => Promise<void>;
    bobSend: () => Promise<void>;
    verifyBob: () => Promise<void>;
    testTampering: () => Promise<TestResult>;
    testReplay: () => Promise<TestResult>;
    testWrongIdentity: () => Promise<TestResult>;
    testRelayConfidentiality: () => Promise<TestResult>;
    runAllTests: () => Promise<TestResult[]>;
  }
}

// Start relay automatically
startRelay();

// Expose relay globally
window.inMemoryRelay = inMemoryRelay;

/**
 * Test functions exposed globally for the UI buttons and the Playwright
 * harness. Each one runs the real check and returns its structured result.
 */
async function testTampering(): Promise<TestResult> {
  console.log('\n=== TEST: Tampered Ciphertext ===');
  const outcome = await runTamperingTest();
  console.log(`${outcome.status}: ${outcome.detail}`);
  outcome.evidence.forEach(line => console.log(`  - ${line}`));
  return outcome;
}

async function testReplay(): Promise<TestResult> {
  console.log('\n=== TEST: Replay Handling ===');
  const outcome = await runReplayTest();
  console.log(`${outcome.status}: ${outcome.detail}`);
  outcome.evidence.forEach(line => console.log(`  - ${line}`));
  return outcome;
}

async function testWrongIdentity(): Promise<TestResult> {
  console.log('\n=== TEST: Wrong Identity Rejected ===');
  const outcome = await runWrongIdentityTest();
  console.log(`${outcome.status}: ${outcome.detail}`);
  outcome.evidence.forEach(line => console.log(`  - ${line}`));
  return outcome;
}

async function testRelayConfidentiality(): Promise<TestResult> {
  console.log('\n=== TEST: Relay Confidentiality ===');
  const outcome = await runRelayConfidentialityTest();
  console.log(`${outcome.status}: ${outcome.detail}`);
  outcome.evidence.forEach(line => console.log(`  - ${line}`));
  return outcome;
}

async function runAllTests(): Promise<TestResult[]> {
  console.log('\n=== RUNNING ALL TESTS ===');
  const results: TestResult[] = [];
  results.push(await testTampering());
  results.push(await testReplay());
  results.push(await testWrongIdentity());
  results.push(await testRelayConfidentiality());
  console.log('\n=== ALL TESTS COMPLETED ===');
  return results;
}

// Expose globally for HTML buttons
window.testTampering = testTampering;
window.testReplay = testReplay;
window.testWrongIdentity = testWrongIdentity;
window.testRelayConfidentiality = testRelayConfidentiality;
window.runAllTests = runAllTests;

console.log('Phase 11A POC loaded. Open index.html in browser.');
console.log('Available test functions: testTampering(), testReplay(), testWrongIdentity(), testRelayConfidentiality(), runAllTests()');
