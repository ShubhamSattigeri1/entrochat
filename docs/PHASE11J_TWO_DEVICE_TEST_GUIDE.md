# Phase 11J — Two-Device Test Guide

## Overview

This guide explains how to test EntroChat Phase 11J using **two physical devices** (or two browsers on different machines) connecting to the same backend. This validates true multi-device, multi-user operation beyond the automated Playwright tests.

## Prerequisites

### Backend Requirements
- EntroChat FastAPI backend running and accessible from both devices
- Database initialized with schema (participants, devices, conversations, etc.)
- WebSocket support enabled
- CORS configured for frontend origin

### Network Requirements
- Both devices can reach the backend API (port 8000)
- Both devices can reach the frontend (port 3002) - or frontend served from backend
- WebSocket connections work through any proxies/firewalls

## Setup Instructions

### 1. Start the Backend

```bash
cd entrochat
source .venv/bin/activate
# Ensure database exists
uvicorn src.entrochat.messaging.main:app --host 0.0.0.0 --port 8000 --reload
```

Verify backend is accessible:
```bash
curl http://<BACKEND_IP>:8000/healthz
# Should return: {"status": "ok"}
```

### 2. Start the Frontend

```bash
cd experiments/phase11j
npm install
npm run dev -- --host 0.0.0.0 --port 3002
```

Or build and serve with any static file server:
```bash
npm run build
# Serve dist/ folder with nginx, python -m http.server, etc.
```

### 3. Configure Frontend for Network Access

Edit `vite.config.ts` to allow external connections:
```typescript
export default defineConfig({
  server: {
    port: 3002,
    host: '0.0.0.0',  // Listen on all interfaces
  },
});
```

## Testing with Two Devices

### Device A (Alice)

1. Open browser on Device A
2. Navigate to `http://<FRONTEND_IP>:3002`
3. Select **Alice** from the login screen
4. Click "Continue to Chat"
5. Wait for "Connected" status (green indicator)
6. Note the conversation ID displayed (e.g., `Conv: abc123...`)

### Device B (Bob)

1. Open browser on Device B
2. Navigate to `http://<FRONTEND_IP>:3002`
3. Select **Bob** from the login screen
4. Click "Continue to Chat"
5. Wait for "Connected" status (green indicator)
6. Verify same conversation ID appears

### Verify Messaging

1. **On Device A (Alice)**: Type a message and click Send
2. **On Device B (Bob)**: Verify message appears with ← indicator
3. **On Device B (Bob)**: Type a reply and click Send
4. **On Device A (Alice)**: Verify reply appears with ← indicator
5. **On both devices**: Verify debug logs show encryption/decryption activity

### Test Persistence

1. **On Device A**: Refresh the browser page (F5 or Ctrl+R)
2. **On Device A**: Re-select Alice and continue to chat
4. **On Device A**: Send another message
5. **On Device B**: Verify message received
6. Repeat for Device B

### Test Offline/Reconnect

1. **On Device A**: Close the browser tab/window completely
2. **On Device B**: Send a message (Alice is offline)
3. **On Device A**: Reopen browser, go to frontend, select Alice
4. **On Device A**: Verify missed message from Bob appears
5. **On Device A**: Send a new message
6. **On Device B**: Verify receipt

## Expected Behavior Checklist

| Scenario | Expected Result | ✅ Verified |
|----------|-----------------|-------------|
| Both devices connect | Both show "Connected" (green) | |
| Alice → Bob message | Bob receives decrypted message | |
| Bob → Alice message | Alice receives decrypted message | |
| Messages show indicators | → for sent, ← for received | |
| Debug logs show crypto | "Message sent", "Decrypted message" | |
| Refresh preserves session | No re-login needed after refresh | |
| Identity persists | Same registration ID after refresh | |
| Safety numbers match | Numeric + fingerprint identical | |
| Offline messages delivered | Received when coming back online | |
| Independent storage | Each device has own IndexedDB | |
| No cross-contamination | Alice's keys not in Bob's DB | |

## Troubleshooting

### Connection Issues

**Problem**: "WebSocket connection failed" or "Disconnected" status
- Check backend is running on port 8000
- Verify WebSocket endpoint: `ws://<BACKEND_IP>:8000/api/v1/ws/conversations/...`
- Check firewall/proxy allows WebSocket upgrade
- Verify CORS headers on backend

**Problem**: "Device token creation failed"
- Check backend logs for errors
- Verify `/api/v1/auth/device-token` endpoint works
- Ensure participant exists in database (alice, bob)

**Problem**: "PreKey bundle not found"
- Other participant must have connected first to upload prekeys
- Wait for both to show "Connected" before messaging
- Check `/api/v1/prekeys/{user_id}/{device_id}/bundle` endpoint

### Identity/Sync Issues

**Problem**: Safety numbers don't match
- This indicates a man-in-the-middle or identity corruption
- Check both devices show same numeric safety number
- Verify identity keys haven't been reset

**Problem**: Messages not decrypting
- Check debug logs for "UntrustedIdentityError" or "EncryptionError"
- Verify both participants have established sessions
- Check prekey bundles were fetched correctly

**Problem**: Identity resets on refresh
- IndexedDB may be blocked/cleared
- Check browser privacy settings (allow local storage)
- Verify database name: `entrochat-alice-phase11j` or `entrochat-bob-phase11j`

### Backend Logs

Monitor backend logs for debugging:
```bash
# Backend logs show:
# - Device token creation/validation
# - WS ticket creation/validation
# - Envelope submission/relay
# - PreKey bundle fetch/consumption
# - Device registration
# - Identity provisioning
```

## Advanced Testing

### Multiple Devices per User

The backend supports up to 5 devices per participant (device_id 1-5). To test:

1. Open second browser profile on Device A
2. Select Alice again (will get device_id=2 if available)
3. Both Alice devices should receive messages

### Network Simulation

Test with network conditions:
```bash
# Chrome DevTools > Network > Throttling
# Simulate: Slow 3G, Offline, etc.
```

### Backend Restart

Test resilience:
1. Establish messaging session
2. Restart backend (FastAPI)
3. Frontend should auto-reconnect (5 attempts with backoff)
4. Verify messaging continues

## Security Verification

### Verify E2EE

1. Monitor backend logs during messaging
2. Confirm only ciphertext envelopes are logged
3. No plaintext message content in backend logs
4. Envelope payloads are opaque JSON

### Verify Storage Isolation

On each device, open DevTools > Application > IndexedDB:
- Device A: `entrochat-alice-phase11j`
- Device B: `entrochat-bob-phase11j`
- Verify different database encryption keys
- Verify identity keys only in respective databases

### Verify Safety Numbers

1. On Device A: Run in console: `aliceClient.verify('bob')`
2. On Device B: Run in console: `bobClient.verify('alice')`
3. Compare numeric safety numbers (must match exactly)
4. Compare fingerprints (must match exactly)

## Cleanup

After testing:
1. Close all browser tabs
2. Stop frontend (Ctrl+C)
3. Stop backend (Ctrl+C)
4. Optional: Clear IndexedDB in browser DevTools

## Test Report Template

```
Date: ___________
Tester: ___________
Backend IP: ___________
Frontend IP: ___________
Device A: ___________ (OS/Browser)
Device B: ___________ (OS/Browser)

✅ Basic Connection
✅ Bidirectional Messaging
✅ Persistence (Refresh)
✅ Offline/Reconnect
✅ Safety Number Match
✅ Storage Isolation
✅ E2EE Verification

Issues Found:
_____________________________________________________________
_____________________________________________________________

Notes:
_____________________________________________________________
_____________________________________________________________
```

## Production Considerations

This test guide covers the research prototype. For production deployment:

- [ ] HTTPS/WSS for all connections
- [ ] Proper CORS policy
- [ ] Rate limiting on auth endpoints
- [ ] Database connection pooling
- [ ] Horizontal scaling for WebSocket servers
- [ ] Push notifications for offline delivery
- [ ] Key transparency log integration
- [ ] Automated safety number verification (QR codes)
- [ ] Message backup/export with user consent
- [ ] Account recovery mechanisms
- [ ] Device management UI (link/unlink devices)
- [ ] Group messaging support
- [ ] Message reactions, replies, editing
- [ ] Attachment encryption
- [ ] Ephemeral/disappearing messages

## Support

For issues during testing:
1. Check backend logs first
2. Check browser DevTools console
3. Check Network tab for failed requests
4. Verify both devices use same backend URL
5. Ensure no browser extensions blocking WebSocket/IndexedDB