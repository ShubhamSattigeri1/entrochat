# Instructions

- Following Playwright test failed.
- Explain why, be concise, respect Playwright best practices.
- Provide a snippet of code with the fix, if possible.

# Test info

- Name: storage-isolation.spec.ts >> Phase 11J - Independent Storage Isolation >> Prekeys are stored separately per participant
- Location: tests\storage-isolation.spec.ts:379:3

# Error details

```
Error: page.evaluate: TypeError: Failed to fetch
    at Gt (http://localhost:3002/assets/index-BeC6sm8S.js:15:183)
    at nI (http://localhost:3002/assets/index-BeC6sm8S.js:15:2997)
    at CD (http://localhost:3002/assets/index-BeC6sm8S.js:15:11840)
    at async <anonymous>:381:23
```

# Page snapshot

```yaml
- generic [active] [ref=e1]:
  - generic [ref=e3]:
    - heading "EntroChat" [level=1] [ref=e4]
    - paragraph [ref=e5]: Select your identity to start messaging
    - generic [ref=e6]:
      - text: This demo uses
      - strong [ref=e7]: independent browser sessions
      - text: for Alice and Bob. Each participant has their own cryptographic identity, device keys, and IndexedDB storage. Open this page in two separate browser profiles or incognito windows to test.
    - generic [ref=e8]:
      - generic [ref=e9] [cursor=pointer]:
        - generic [ref=e10]: 👤 Alice
        - generic [ref=e11]: "User ID: alice • Device: 1"
      - generic [ref=e12] [cursor=pointer]:
        - generic [ref=e13]: 👤 Bob
        - generic [ref=e14]: "User ID: bob • Device: 1"
    - button "Continue to Chat" [ref=e16] [cursor=pointer]
  - generic [ref=e17]: "Failed to initialize Phase 1: TypeError: Failed to fetch"
```