# EntroChat frontend

React/Vite client for the EntroChat one-to-one E2EE research prototype.

```powershell
npm install
npm run dev -- --host 127.0.0.1 --port 5173
npm test
npm run build
npx playwright test tests-e2e/alice-bob-e2ee.spec.ts --reporter=line
```

The Playwright suite requires the FastAPI backend on port 8000 and this Vite server on port 5173. See `../docs/FINAL_TEST_REPORT.md` for all suites and `../docs/KNOWN_LIMITATIONS.md` for the legacy plaintext compatibility path, browser-local transcript storage, and other research limitations. Do not use this prototype for sensitive communications.
