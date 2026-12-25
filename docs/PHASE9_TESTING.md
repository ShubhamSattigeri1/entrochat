# Phase 9 Development and Testing

## Environment

Python 3.10+ and Node.js 22.12+ are required. The implementation was exercised
with Python 3.11 and Node 22.14. Backend dependencies are declared in
`pyproject.toml`/`requirements.txt`; frontend dependencies and scripts are in
`frontend/package.json`.

## Install

From the project directory:

```powershell
python -m pip install -e ".[chat-test]"
```

Then install the frontend:

```powershell
Set-Location frontend
npm install
```

## Start the application

Start the backend from the project directory:

```powershell
python -m uvicorn entrochat.messaging.main:app --app-dir src --host 127.0.0.1 --port 8000
```

In another terminal:

```powershell
Set-Location frontend
npm run dev
```

Open the Vite URL (normally `http://localhost:5173`). The Vite development
server forwards REST and WebSocket `/api` traffic to port 8000.

The backend creates `data/entrochat_chat.db` on startup by default. Set
`ENTROCHAT_CHAT_DATABASE_URL` to use another SQLAlchemy URL. Keep one backend
worker because the current WebSocket manager is process-local.

## Automated tests

Backend tests use a fresh in-memory SQLite database per test:

```powershell
python -m pytest -v
```

Frontend component tests and production build:

```powershell
Set-Location frontend
npm test
npm run build
```

Backend coverage includes participant/conversation creation, join and
membership checks, history authorization, WebSocket acceptance and delivery,
acknowledgements, invalid payloads, duplicate retries, disconnect cleanup, and
message persistence across an application restart. Frontend component tests
cover the welcome screen, message display/submission, connection state, and
accessible errors. No physical camera is required by messaging tests.

## Two-participant manual demonstration

1. Start the backend and Vite frontend as above.
2. Open the Vite site in two separate browser profiles (or one regular and one
   private profile). Each profile stores its own prototype participant ID.
3. In the first, create `Alice`, create a conversation, and copy its UUID.
4. In the second, create `Bob`, paste Alice's UUID in **Join with an ID**, and
   join.
5. In both chat screens, confirm the status becomes **Connected**. Send a
   message as Alice and verify Bob sees it while Alice receives the local
   acknowledgement. Reply as Bob.
6. Refresh one client to verify history loading. Restart the backend while
   retaining the SQLite database and reload; history should still be present.
7. Leave from one participant's chat screen and verify that member's WebSocket
   closes and the UI returns to the conversation list.

This is a local functional demonstration, not a deployment or security test.
