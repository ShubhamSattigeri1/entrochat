# EntroChat

**Research Prototype — End-to-End Encrypted Messaging**

> **⚠️ SECURITY NOTICE**: This is a controlled research prototype, NOT a production messaging product. Do not use for sensitive communications. See [Security Limitations](docs/E2EE_SECURITY_LIMITATIONS.md) for honest claims and known vulnerabilities.

---

## Project Overview

EntroChat is a research platform for studying:
- **Camera entropy extraction** (Phases 7-8): Frame capture, residual analysis, temporal/spatial correlation
- **End-to-end encryption** (Phases 9-11): Signal Protocol implementation with PQXDH + Double Ratchet + SPQR

This repository preserves all research phases while implementing genuine E2EE for one-to-one messaging.

---

## Main-Application E2EE Status: **CORE WORKFLOW VERIFIED**

The React/FastAPI application now supports an authenticated one-to-one encrypted workflow with independent browser identities, live roster updates, bidirectional encrypted messages, ciphertext-only envelope storage, refresh/history recovery, reconnect with fresh single-use tickets, and safety-number verification.

### Executed verification (2026-12-18)

- ✅ 109 Python backend/model/migration/API/WebSocket tests
- ✅ 11 frontend unit/adapter tests
- ✅ Frontend TypeScript validation and production build
- ✅ Main-app Playwright: 2/2 (critical Alice–Bob workflow and invalid-invitation negative test)
- ✅ Critical Alice–Bob workflow: 10/10 consecutive runs
- ✅ Phase 11A isolated PoC: 9/9, including tamper, replay, wrong identity, persistence and isolation
- ✅ Phase 11J real-backend independent-session experiment: 26/26, plus production build
- ✅ Additive database migration applied with existing rows preserved and a new backup

These results apply to the maintained main application. See `docs/FINAL_TEST_REPORT.md`, `docs/FINAL_SECURITY_VERIFICATION.md`, and `docs/KNOWN_LIMITATIONS.md` for exact scope and remaining research limitations. EntroChat is not a production-ready secure messenger.

---

## Quick Start

### Prerequisites
- Python 3.10+
- Node.js 18+
- SQLite (included)

### Backend
```bash
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
pip install -e .[chat-test]
python -m uvicorn src.entrochat.messaging.main:app --reload --port 8000
```

### Frontend
```bash
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\frontend
npm install
npm run dev
```

### Run Tests
```bash
# Backend (109 tests)
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat
python -m pytest tests/ -v

# Frontend type check + build
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\frontend
npm run build
npm run test

# Main browser E2E (requires the live backend and frontend)
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\frontend
npx playwright test

# Phase 11A PoC (isolated - 9/9 tests pass)
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\experiments\phase11a
npm run build
npx playwright test

# Phase 11J real-backend experiment (26/26 tests pass; requires the live backend)
cd C:\Users\Shubham Sattigeri\desktop\shubham\encrypt\entrochat\experiments\phase11j
npm run build
npx playwright test
```

---

## Architecture

```
┌─────────────┐     ┌──────────────────┐     ┌─────────────┐
│   Alice     │     │  FastAPI Relay   │     │    Bob      │
│  (Browser)  │     │   (Untrusted)    │     │  (Browser)  │
├─────────────┤     ├──────────────────┤     ├─────────────┤
│ Signal Proto│     │                  │     │ Signal Proto│
│   Client    │     │  Device Token    │     │   Client    │
│  (SDK v15)  │     │  Device Registry │     │  (SDK v15)  │
│             │     │  Prekey Store    │     │             │
│ IndexedDB   │     │  Envelope Queue  │     │ IndexedDB   │
│ (Isolated)  │     │  (Ciphertext)    │     │ (Isolated)  │
└──────┬──────┘     └────────┬─────────┘     └──────┬──────┘
       │                     │                      │
       └─────────────────────┼──────────────────────┘
                             │
                    ┌────────▼────────┐
                    │   SQLite DB     │
                    │  (Ciphertext    │
                    │   Only)         │
                    └─────────────────┘
```

### Trust Boundaries

| Component | Trust Level | Holds |
|-----------|-------------|-------|
| Client Device | **Trusted** | Private identity keys, prekey private keys, session keys, plaintext |
| FastAPI Relay | **Untrusted** | Public keys, envelope ciphertext, metadata, hashed tokens |
| SQLite DB | **Untrusted** | Ciphertext envelopes, routing metadata |

**In the maintained E2EE workflow, the backend never receives:** Private keys, session keys, message plaintext, or shared secrets. A separate authenticated legacy plaintext compatibility endpoint remains for regression tests; it is not used by the React E2EE path and must not be used for sensitive communication.

---

## Documentation

| Document | Description |
|----------|-------------|
| [PHASE11C_MAIN_APPLICATION_E2EE_REPORT.md](docs/PHASE11C_MAIN_APPLICATION_E2EE_REPORT.md) | Complete implementation report |
| [E2EE_ARCHITECTURE.md](docs/E2EE_ARCHITECTURE.md) | Architecture diagrams, data flows, trust boundaries |
| [E2EE_API_REFERENCE.md](docs/E2EE_API_REFERENCE.md) | REST/WebSocket API specifications |
| [E2EE_SECURITY_LIMITATIONS.md](docs/E2EE_SECURITY_LIMITATIONS.md) | Honest security claims and known vulnerabilities |
| [E2EE_TEST_RESULTS.md](docs/E2EE_TEST_RESULTS.md) | Test evidence and reproduction commands |
| [PHASE11C_BROWSER_E2E_TEST_RESULTS.md](docs/PHASE11C_BROWSER_E2E_TEST_RESULTS.md) | Browser E2E test results and flakiness analysis |
| [PHASE11C_SECURITY_VERIFICATION.md](docs/PHASE11C_SECURITY_VERIFICATION.md) | Security verification evidence and commands |
| [PHASE11B2_POST_IMPLEMENTATION_AUDIT.md](docs/PHASE11B2_POST_IMPLEMENTATION_AUDIT.md) | Database audit results |
| [E2EE_SECURITY_LIMITATIONS.md](docs/E2EE_SECURITY_LIMITATIONS.md) | Honest security claims and known vulnerabilities |

---

## Security Limitations Summary

| Limitation | Severity | Mitigation |
|------------|----------|------------|
| No independent protocol audit | Critical | Required before production |
| Co-located key custody (IndexedDB) | High | Documented; CSP; future OPFS migration |
| No state rollback protection | High | Explicit warning; no technical fix |
| XSS/same-origin compromise | High | Browser limitation; CSP + dep audit |
| No FIPS 203 validation (Braid) | Medium | Use Direct mode if required |
| No constant-time execution | Medium | JavaScript limitation |

**Full details:** [E2EE_SECURITY_LIMITATIONS.md](docs/E2EE_SECURITY_LIMITATIONS.md)

---

## License

MIT OR Apache-2.0 (matching `@open-e2ee/signal-protocol-sdk`)

---

## Contributing

This is a research prototype. Issues and PRs welcome for:
- Integration test development
- UI/UX improvements
- Security hardening
- Documentation

---

*EntroChat — Research Prototype — Not for Production Use*