# EntroChat — Known Limitations

**Updated:** 2026-12-18  
**Status:** Research prototype, not a production-ready secure messenger

The verified Alice–Bob workflow demonstrates the selected SDK and the main application integration. It is not a security certification, independent protocol audit, or production deployment assessment.

## Security and key custody

1. **No independent security audit.** The implementation and the `@open-e2ee/signal-protocol-sdk` integration have project tests, not an external cryptographic or application-security review.
2. **Co-located IndexedDB key custody.** The SDK encrypts records but stores the database encryption key in the same browser origin. This does not protect against XSS, malicious same-origin JavaScript, browser compromise, or a hostile extension.
3. **Plaintext UI transcripts are stored in localStorage.** To restore message history after refresh, the main app retains at most 200 decrypted UI messages per participant/conversation in `entrochat.transcript.<user>.<conversation>`. These records are not sent to the backend, but they are readable by same-origin script and anyone with access to the browser profile. A production design needs a separately reviewed encrypted application-transcript store.
4. **Authentication secrets are browser-local.** Participant enrollment credentials and 15-minute device tokens are stored in localStorage. They are not logged or included in evidence, but have the same XSS/browser-profile exposure as the transcript.
5. **No rollback guarantee.** Restoring an older browser-profile or IndexedDB snapshot can roll back ratchet state. The project does not claim anti-rollback protection.
6. **No hardware-backed keys, key transparency service, QR verification, or constant-time JavaScript guarantee.** Safety-number comparison is manual. Identity rotation is verified at the backend API boundary, not as a complete two-browser rotation/re-verification workflow.
7. **Development transport lacks production hardening.** The documented local run uses HTTP/WebSocket without TLS and does not add a Content Security Policy. Do not expose it to an untrusted network.

## Protocol and data coverage

8. **One device per participant in the main UI.** Device ID 1 is used. Multi-device fanout, device linking/removal UX, groups, attachments, message editing/deletion, push notifications, and delivery/read-receipt UX are outside the accepted workflow.
9. **Sequential replay/idempotency behavior is tested; distributed atomicity is not claimed.** The backend scopes idempotency by conversation, sender user/device, and client message ID and tests replay behavior. It does not provide a distributed multi-worker transaction/idempotency guarantee.
10. **SQLite prekey locking is prototype-grade.** Bundle consumption is deterministic, transactional, authenticated, expiry-aware, and verified sequentially. High-concurrency multi-process consumption has not been stress-tested.
11. **Enrollment for pre-migration participants needs recovery.** Existing rows were preserved with null enrollment hashes. Their existing device credentials continue until expiry, but the server does not invent new enrollment secrets or silently allow unauthenticated renewal. A deliberate administrative/out-of-band recovery flow would be needed for those legacy identities.
12. **Invitation tokens are capabilities.** Anyone who obtains a conversation ID and its invitation token can join with their own authenticated participant. Share both only with the intended peer. Existing members reopen rooms without resending the invitation.

## Legacy compatibility boundary

13. **A legacy plaintext WebSocket remains for regression/backward compatibility.** It now requires a bound device token and conversation membership, but it persists plaintext in the separate legacy `messages` table. The maintained React app never calls this path; the accepted E2EE workflow uses only the `envelopes` ciphertext store. Do not represent the legacy endpoint as encrypted, and do not use it for sensitive communication.

## Reliability and deployment

14. **Single-process realtime manager.** WebSocket rooms are in memory and support one backend process. There is no multi-worker pub/sub, horizontal scaling, or high-availability design.
15. **SQLite and local retention are prototype choices.** Envelopes have a 30-day retention field; cleanup scheduling, operational backup policy, and production database tuning are not implemented.
16. **No rate limiting or denial-of-service resistance.** Authentication and payload limits exist, but endpoint rate limits, quotas, abuse controls, and load testing remain unfinished.
17. **Token lifetime is short.** Device tokens last 15 minutes and are renewed using the original enrollment credential. Long-lived background operation, clock-skew testing, and persistent-browser-profile restart testing are outside the verified scope. The acceptance run verifies refresh, offline/online reconnect, and independence when the other context closes.
18. **Large frontend bundles.** Production build succeeds with large-chunk warnings. Code splitting and performance work remain optional improvements, not security fixes.

## Research scope

19. **Camera-derived entropy is not a trusted key source by itself.** Phases 7–8 remain research code and were not modified for this messaging completion. No camera output is silently substituted for operating-system cryptographic randomness.
20. **Tests are evidence of implemented behavior, not proof of security.** Ten consecutive critical browser runs, negative API tests, and PoC tamper/replay tests reduce integration risk but do not establish production readiness.
