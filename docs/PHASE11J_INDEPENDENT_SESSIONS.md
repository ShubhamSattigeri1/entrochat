# Phase 11J — Independent Alice and Bob Browser Sessions

## Overview

This phase establishes EntroChat as a real multi-user messaging application where Alice and Bob operate in **completely independent browser sessions** with separate cryptographic identities, device registrations, and IndexedDB storage.

## Key Achievements

### 1. Independent Browser Contexts
- Alice and Bob use separate browser contexts (Playwright `browser.newContext()`)
- No shared authentication state, cookies, localStorage, or IndexedDB
- Each context maintains its own cryptographic identity keys
- Device registration is independent per participant

### 2. Participant Login/Selection Flow
- Clean login screen presenting Alice and Bob as distinct identities
- Explicit participant selection before entering chat
- No simultaneous dual-panel view (unlike Phase 11A POC)
- Each participant sees only their own chat interface

### 3. Real-Time Encrypted Communication
- Separate authenticated WebSocket connections per participant
- Single-use WebSocket tickets with 30-second expiry
- Device token authentication (15-minute TTL)
- Alice → Bob: Encrypt → Relay → Decrypt
- Bob → Alice: Encrypt → Relay → Decrypt
- No page refresh needed for message delivery

### 4. Backend Security
- Participant and device ownership verified for every operation
- Conversations authorize only actual participants
- Ciphertext-only message storage and relay
- Private keys never exposed to backend
- Single-use WebSocket tickets with expiry enforcement

### 5. Session Persistence
- Identity keys persist in IndexedDB across browser refresh
- Sessions survive browser close/reopen
- Closing Alice's browser doesn't terminate Bob's session
- Reopening restores existing identity (no silent regeneration)

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                      EntroChat Backend (FastAPI)                │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐             │
│  │  Device     │  │  PreKey     │  │  Envelope   │             │
│  │  Registry   │  │  Store      │  │  Relay      │             │
│  └─────────────┘  └─────────────┘  └─────────────┘             │
└─────────────────────────────────────────────────────────────────┘
           ▲                      ▲                      ▲
           │ WebSocket            │ WebSocket            │ HTTPS
           │ (ticket auth)        │ (ticket auth)        │ (REST API)
┌──────────┴──────────┐  ┌───────┴────────┐  ┌──────────┴──────────┐
│  Alice's Browser    │  │  Bob's Browser  │  │  (Additional       │
│  Context            │  │  Context        │  │   Participants)     │
│  ┌────────────────┐ │  │  ┌────────────┐ │  │                     │
│  │ IndexedDB:     │ │  │  │ IndexedDB: │ │  │                     │
│  │ entrochat-     │ │  │  │ entrochat- │ │  │                     │
│  │ alice-phase11j │ │  │  │ bob-phase11j│ │  │                     │
│  ├────────────────┤ │  │  ├────────────┤ │  │                     │
│  │ Identity Keys  │ │  │  │ Identity   │ │  │                     │
│  │ (X25519, Ed25519)│ │  │  │ Keys       │ │  │                     │
│  ├────────────────┤ │  │  ├────────────┤ │  │                     │
│  │ Sessions       │ │  │  │ Sessions   │ │  │                     │
│  ├────────────────┤ │  │  ├────────────┤ │  │                     │
│  │ PreKeys        │ │  │  │ PreKeys    │ │  │                     │
│  └────────────────┘ │  │  └────────────┘ │  │                     │
└─────────────────────┘  └──────────────────┘  └───────────────────┘
```

## Implementation Details

### Frontend (`experiments/phase11j/`)
- **index.html**: Login screen + chat interface
- **src/main.ts**: Complete client implementation
  - Participant selection flow
  - Device token authentication
  - WebSocket ticket acquisition
  - Signal Protocol client initialization
  - Message send/receive with E2EE

### Backend Integration
Uses existing EntroChat FastAPI endpoints:
- `POST /api/v1/auth/device-token` — Device authentication
- `POST /api/v1/ws/ticket` — Single-use WebSocket ticket
- `POST /api/v1/devices/{user_id}` — Device registration
- `POST /api/v1/identity/{user_id}/{device_id}` — Identity provisioning
- `POST /api/v1/prekeys/{user_id}/{device_id}` — PreKey upload
- `GET /api/v1/prekeys/{user_id}/{device_id}/bundle` — PreKey bundle fetch
- `WS /api/v1/ws/conversations/{conversation_id}?ticket=` — Encrypted messaging

### IndexedDB Isolation
Each participant gets a separate IndexedDB database:
- Alice: `entrochat-alice-phase11j`
- Bob: `entrochat-bob-phase11j`

Database encryption keys are unique per database (co-located key custody).
Identity keys, sessions, and prekeys are never shared.

## Test Results

See `PHASE11J_TWO_BROWSER_E2E_RESULTS.md` for detailed test execution results.

## Two-Device Testing Guide

See `PHASE11J_TWO_DEVICE_TEST_GUIDE.md` for instructions on testing with two physical devices.

## Security Properties Verified

1. ✅ **Independent Identities**: Alice and Bob have different X25519, Ed25519 keys and registration IDs
2. ✅ **Storage Isolation**: Separate IndexedDB databases with different encryption keys
3. ✅ **E2EE**: Backend only relays ciphertext envelopes
4. ✅ **Post-Quantum**: ML-KEM-768 + X25519 hybrid key exchange
5. ✅ **Braid/MLS-style**: Continuous key rotation enabled
6. ✅ **Content Recovery**: Co-located key custody with `allow-co-located-key` mode
7. ✅ **Safety Numbers**: Match between participants for verification
8. ✅ **Forward Secrecy**: Double Ratchet with prekey rotation
9. ✅ **Replay Protection**: Client message ID deduplication
10. ✅ **Identity Verification**: `onIdentityChanged` hooks registered

## Limitations (Research Prototype)

- Single device per participant (device ID 1)
- No group messaging
- No message editing/deletion
- No attachment support
- No push notifications
- In-memory WebSocket connection manager (single server instance)
- SQLite database (not production-grade)
- No rate limiting or DoS protection
- No key transparency log integration
- Safety number verification is manual (no QR code scanning)

## Running the Demo

```bash
# Terminal 1: Start backend
cd entrochat
source .venv/bin/activate
uvicorn src.entrochat.messaging.main:app --reload --port 8000

# Terminal 2: Start frontend
cd experiments/phase11j
npm install
npm run dev

# Open http://localhost:3002 in two browser profiles/incognito windows
# Select Alice in one, Bob in the other
```

## Running Automated Tests

```bash
cd experiments/phase11j
npm install
npx playwright install
npm run test        # Headless
npm run test:headed # With browser UI
npm run test:ui     # Playwright UI mode
```

## Files Created

```
experiments/phase11j/
├── package.json
├── tsconfig.json
├── vite.config.ts
├── playwright.config.ts
├── index.html
├── src/
│   └── main.ts
└── tests/
    ├── helpers.ts
    ├── full-flow.spec.ts
    ├── persistence.spec.ts
    ├── storage-isolation.spec.ts
    ├── security.spec.ts
    └── two-browser-e2e.spec.ts

docs/
├── PHASE11J_INDEPENDENT_SESSIONS.md (this file)
├── PHASE11J_TWO_BROWSER_E2E_RESULTS.md
└── PHASE11J_TWO_DEVICE_TEST_GUIDE.md
```