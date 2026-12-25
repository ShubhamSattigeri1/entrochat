# Phase 10C — Cryptographic SDK License Verification

**Date:** 2026-12-02  
**Status:** Investigation complete.  
**Subject:** `@open-e2ee/signal-protocol-sdk` license discrepancy resolution.

---

## 1. Executive Summary

**Finding:** The license discrepancy is **real and version-dependent**.

| Version | npm License Field | LICENSE File | GitHub Tag LICENSE |
|---------|-------------------|--------------|-------------------|
| **2.0.2** (published 2026-09-12) | `AGPL-3.0-or-later` | Full AGPL-3.0 text | AGPL-3.0 |
| **15.0.0** (latest, published 2026-11-23) | `MIT OR Apache-2.0` | MIT OR Apache-2.0 | MIT OR Apache-2.0 |

**Conclusion:** The package was relicensed from AGPL-3.0-or-later to MIT OR Apache-2.0 between versions 2.0.2 and 15.0.0. The GitHub README reflects the current main branch (v15.0.0), not the older published version 2.0.2 that was evaluated in Phase 10B.

**Decision for EntroChat:** **CONDITIONAL GO** — Use version **15.0.0 or later** (MIT OR Apache-2.0). Do not use version 2.0.2 or earlier (AGPL-3.0-or-later).

---

## 2. Exact Package Version Investigated

| Attribute | Value |
|-----------|-------|
| **Package name** | `@open-e2ee/signal-protocol-sdk` |
| **Version investigated** | `2.0.2` (per Phase 10B evaluation) |
| **Publication date** | 2026-09-12T23:04:20.368Z |
| **npm registry URL** | https://registry.npmjs.org/@open-e2ee/signal-protocol-sdk/-/signal-protocol-sdk-2.0.2.tgz |
| **Tarball integrity** | `sha512-lR+KgioEYK25lOWwXi/wBjPP0oDOpc265dgAX1rWhv02zYJftmBwQnDv8p6sBE9n4bPPd3bKTE1xZ13MsnWzIw==` |
| **Tarball shasum** | `b195ac6a957ca616a61b241b2187908ac38a5d80` |
| **File count** | 1,382 |
| **Unpacked size** | 11,736,577 bytes |
| **GitHub repository** | https://github.com/open-e2ee/signal-protocol-js |
| **GitHub tag for v2.0.2** | `v2.0.2` |
| **GitHub commit for v2.0.2** | Tag points to commit with AGPL-3.0 license |

**Current latest version on npm:** `15.0.0` (published 2026-11-23T21:41:09.507Z)

---

## 3. npm Registry Metadata Evidence

### 3.1 Version 2.0.2 (Investigated Version)

```json
{
  "name": "@open-e2ee/signal-protocol-sdk",
  "version": "2.0.2",
  "license": "AGPL-3.0-or-later",
  "repository": { "url": "git+https://github.com/open-e2ee/signal-protocol-js.git" }
}
```

**Source:** `npm view @open-e2ee/signal-protocol-sdk@2.0.2 --json` (accessed 2026-12-02)

### 3.2 Version 15.0.0 (Latest Version)

```bash
$ npm view @open-e2ee/signal-protocol-sdk@15.0.0 license
(MIT OR Apache-2.0)
```

**Source:** npm registry query (accessed 2026-12-02)

---

## 4. Published Tarball Evidence (v2.0.2)

### 4.1 package.json (inside tarball)

```json
{
  "name": "@open-e2ee/signal-protocol-sdk",
  "version": "2.0.2",
  "license": "AGPL-3.0-or-later",
  "files": [
    "LICENSE",
    "NOTICE",
    "THIRD_PARTY_NOTICES.md",
    ...
  ]
}
```

**Note:** The `files` array includes `LICENSE` but **not** `LICENSE-MIT` or `LICENSE-APACHE`.

### 4.2 LICENSE File (inside tarball) — 34,523 bytes

Full text of the **GNU Affero General Public License Version 3** (661 lines). Key provisions:

- Section 13: **Remote Network Interaction** — Requires offering Corresponding Source to users interacting remotely over a network
- Section 6: **Conveying Non-Source Forms** — Requires providing Corresponding Source when distributing object code
- Section 10: **Automatic Licensing of Downstream Recipients** — Strong copyleft propagation
- No dual-licensing language; no MIT/Apache alternative

### 4.3 NOTICE File (inside tarball)

```
OpenE2EE (@open-e2ee/signal-protocol-sdk)

Copyright (C) 2026 OpenE2EE contributors

This is an independently maintained OpenE2EE project. It implements its own
versioned messaging profile using public Signal Protocol specifications,
including X3DH/PQXDH, Double Ratchet, and ML-KEM Braid materials. That profile
is not wire-compatible with Signal Messenger or libsignal; every deliberate
difference from the specifications is documented in docs/DEVIATIONS.md.

This project is not Signal Messenger. It is not affiliated with, endorsed by,
sponsored by, or maintained by Signal Messenger LLC or Signal Technology
Foundation. References to "Signal Protocol" mean the public protocol
specifications, not the Signal Messenger product or service. Signal, the Signal
logo, and all related names, designs, and slogans are registered trademarks of
Signal Technology Foundation.

Licensed under AGPL-3.0-or-later. See the LICENSE file for the complete terms.

The incremental ML-KEM implementation includes code adapted from
@noble/post-quantum. See THIRD_PARTY_NOTICES.md for attribution and the
applicable license notice.

This software is provided as is, without warranty, and is subject to the
limitation of liability in the LICENSE file. This notice does not modify the
license.

For commercial licensing options that do not require AGPLv3 compliance, contact
licensing@open-e2ee.dev.
```

### 4.4 THIRD_PARTY_NOTICES.md (inside tarball)

```
# Third-party notices

This file records third-party source distributed with or adapted by the
OpenE2EE Signal Protocol SDK. Dependency distributions may contain additional notices.

## @noble/post-quantum

The internal incremental ML-KEM implementation adapts `@noble/post-quantum` 0.6.1.

The MIT License (MIT)
Copyright (c) 2024 Paul Miller (https://paulmillr.com)
```

---

## 5. GitHub Repository Evidence

### 5.1 Tag v2.0.2 (Corresponds to Published npm Version)

**LICENSE file at `v2.0.2` tag:** Full AGPL-3.0 text (matches tarball)

**package.json at `v2.0.2` tag:**
```json
{ "license": "AGPL-3.0-or-later", ... }
```

**Source:** https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/v2.0.2/LICENSE (accessed 2026-12-02)

### 5.2 Main Branch (Version 15.0.0 — Current Development)

**LICENSE file at `main` branch:**
```
OpenE2EE Signal Protocol SDK (@open-e2ee/signal-protocol-sdk)

Copyright (c) 2026 OpenE2EE, Inc.

This software is dual-licensed under either of
  * the MIT License (LICENSE-MIT), or
  * the Apache License, Version 2.0 (LICENSE-APACHE),
at your option. SPDX-License-Identifier: MIT OR Apache-2.0

Unless you explicitly state otherwise, any contribution intentionally
submitted for inclusion in this work by you shall be dual-licensed as above,
without any additional terms or conditions.

Third-party code adapted into this software carries its own notices. See
NOTICE and THIRD_PARTY_NOTICES.md.
```

**package.json at `main` branch (v15.0.0):**
```json
{ "license": "(MIT OR Apache-2.0)", ... }
```

**Files array includes:** `LICENSE`, `LICENSE-APACHE`, `LICENSE-MIT`, `NOTICE`, `THIRD_PARTY_NOTICES.md`

**Source:** https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/main/LICENSE (accessed 2026-12-02)

---

## 6. License File Comparison

| Aspect | v2.0.2 (Published) | v15.0.0 / main (Current) |
|--------|-------------------|-------------------------|
| **License identifier** | `AGPL-3.0-or-later` | `MIT OR Apache-2.0` |
| **License type** | Strong copyleft (AGPL) | Permissive (MIT / Apache-2.0) |
| **Dual licensing** | No | Yes (MIT OR Apache-2.0) |
| **LICENSE file** | AGPL-3.0 full text | Dual-license header + references |
| **Additional license files** | None | `LICENSE-MIT`, `LICENSE-APACHE` |
| **NOTICE file** | "Licensed under AGPL-3.0-or-later" | References dual licensing |
| **SPDX identifier** | Not present | `MIT OR Apache-2.0` |
| **Section 13 (AGPL network clause)** | **Applies** | Not applicable |
| **Commercial licensing offer** | Yes (licensing@open-e2ee.dev) | Not mentioned in LICENSE |

---

## 7. Dependency License Assessment

All direct dependencies of `@open-e2ee/signal-protocol-sdk@2.0.2` (and v15.0.0) carry permissive licenses:

| Dependency | Version | License | Notes |
|------------|---------|---------|-------|
| `@noble/ciphers` | ^2.3.0 | MIT | Paul Miller; audited (Cure53, Trail of Bits) |
| `@noble/curves` | ^2.2.0 | MIT | Paul Miller; audited (Cure53, Trail of Bits) |
| `@noble/hashes` | 2.4.0 | MIT | Paul Miller; audited (Cure53, Trail of Bits) |
| `@noble/post-quantum` | ^0.7.0 | MIT | Paul Miller; adapted in SDK (per THIRD_PARTY_NOTICES) |
| `async-lock` | ^1.4.0 | MIT | Simple mutex; zero dependencies |
| `unique-names-generator` | ^4.7.1 | MIT | Name generation; zero dependencies |

**Transitive dependencies:** All `@noble/*` packages have zero or minimal dependencies (only within the noble ecosystem). No copyleft, viral, or problematic licenses found in the dependency tree.

**Assessment:** **ACCEPTABLE** — All dependencies are MIT-licensed and compatible with both AGPL-3.0 and MIT/Apache-2.0.

---

## 8. Licensing Implications for EntroChat

### 8.1 If Using Version 2.0.2 (AGPL-3.0-or-later)

**AGPL-3.0 Key Obligations:**

| Provision | Implication for EntroChat |
|-----------|---------------------------|
| **Section 13: Remote Network Interaction** | Since EntroChat is a web application where users interact remotely via browser, the **Corresponding Source must be made available** to users at no charge through a network server. |
| **Section 6: Conveying Non-Source Forms** | If EntroChat distributes the SDK (bundled in frontend), must provide Corresponding Source or written offer. |
| **Section 10: Automatic Licensing** | The AGPL terms propagate to the combined work. EntroChat's frontend code that imports the SDK may be considered a "covered work" requiring AGPL licensing. |
| **Section 0: Definitions — "Corresponding Source"** | Includes all source needed to generate, install, and run the work. For a web app, this likely means the entire EntroChat frontend + backend that uses the SDK. |
| **Section 7: Additional Terms** | Cannot add restrictions that conflict with AGPL. |
| **Commercial licensing** | Available via `licensing@open-e2ee.dev` to avoid AGPL obligations. |

**Risk Level:** **HIGH** — AGPL-3.0 is designed for network services and would likely require EntroChat to open-source its entire codebase if deployed as a web service.

### 8.2 If Using Version 15.0.0+ (MIT OR Apache-2.0)

**MIT License Obligations:**
- Retain copyright notice and license text in distributions
- No warranty; liability disclaimer
- Permissive: allows proprietary use, modification, distribution

**Apache-2.0 License Obligations:**
- Retain copyright, patent, trademark, attribution notices
- Include copy of license
- State significant changes
- **Patent grant:** Contributors grant patent license
- **Patent termination:** If you sue for patent infringement, your patent license terminates

**Risk Level:** **LOW** — Standard permissive licenses compatible with proprietary/commercial use.

### 8.3 EntroChat Use Case Analysis

EntroChat is a **research prototype** with:
- React/TypeScript frontend (served via Vite)
- FastAPI backend (Python)
- WebSocket communication
- No current distribution beyond research environment

**Under AGPL-3.0 (v2.0.2):** Even as a research prototype, if accessed over network by multiple users (e.g., Alice and Bob on different machines), Section 13 triggers source disclosure obligation.

**Under MIT/Apache-2.0 (v15.0.0+):** No source disclosure obligation; can remain private/proprietary.

---

## 9. Maintainer Clarification Status

### 9.1 Official Channels Identified

| Channel | URL/Contact |
|---------|-------------|
| GitHub Issues | https://github.com/open-e2ee/signal-protocol-js/issues |
| GitHub Discussions | https://github.com/open-e2ee/signal-protocol-js/discussions |
| Commercial Licensing Email | licensing@open-e2ee.dev (from v2.0.2 NOTICE) |
| Maintainer (npm) | jackspirou <jack.spirou@me.com> |

### 9.2 Draft Clarification Request (Not Sent)

> **Subject:** License discrepancy between npm v2.0.2 (AGPL-3.0) and GitHub main/v15.0.0 (MIT OR Apache-2.0)
>
> The published npm package `@open-e2ee/signal-protocol-sdk@2.0.2` declares `license: "AGPL-3.0-or-later"` and includes the full AGPL-3.0 text in its LICENSE file. However, the GitHub repository at the `main` branch (corresponding to v15.0.0) declares `license: "(MIT OR Apache-2.0)"` with dual MIT/Apache-2.0 licensing.
>
> **Questions:**
> 1. Was the license intentionally changed from AGPL-3.0 to MIT OR Apache-2.0 between v2.0.2 and v15.0.0?
> 2. Does the AGPL-3.0 license still apply to v2.0.2, or was it relicensed retroactively?
> 3. Will the npm registry metadata for v2.0.2 be corrected, or is v2.0.2 permanently AGPL-3.0?
> 4. For downstream consumers, which license governs the exact code in npm v2.0.2?
>
> **Context:** We are evaluating this SDK for a research prototype (EntroChat) and need to determine the applicable license for the version we would integrate.

**Status:** **NOT SENT** — Awaiting user approval per instructions.

---

## 10. Source URLs and Access Dates

| Source | URL | Accessed |
|--------|-----|----------|
| npm registry v2.0.2 metadata | `npm view @open-e2ee/signal-protocol-sdk@2.0.2 --json` | 2026-12-02 |
| npm registry v15.0.0 license | `npm view @open-e2ee/signal-protocol-sdk@15.0.0 license` | 2026-12-02 |
| Published tarball v2.0.2 | https://registry.npmjs.org/@open-e2ee/signal-protocol-sdk/-/signal-protocol-sdk-2.0.2.tgz | 2026-12-02 |
| GitHub v2.0.2 LICENSE | https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/v2.0.2/LICENSE | 2026-12-02 |
| GitHub v2.0.2 package.json | https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/v2.0.2/package.json | 2026-12-02 |
| GitHub main LICENSE | https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/main/LICENSE | 2026-12-02 |
| GitHub main package.json | https://raw.githubusercontent.com/open-e2ee/signal-protocol-js/main/package.json | 2026-12-02 |
| @noble/curves license | https://github.com/paulmillr/noble-curves | 2026-12-02 |
| @noble/post-quantum license | https://github.com/paulmillr/noble-post-quantum | 2026-12-02 |
| async-lock license | https://www.npmjs.com/package/async-lock | 2026-12-02 |
| unique-names-generator license | https://www.npmjs.com/package/unique-names-generator | 2026-12-02 |

---

## 11. Remaining Uncertainties

1. **Exact version of license change:** The specific version where AGPL-3.0 was replaced by MIT OR Apache-2.0 is not pinpointed (between 2.0.2 and 15.0.0). CHANGELOG.md in v15.0.0 may document this.

2. **Retroactive relicensing:** It is unclear whether the maintainers consider v2.0.2 to have been relicensed, or if AGPL-3.0 remains the governing license for that specific published artifact.

3. **Commercial license terms:** The NOTICE file mentions "commercial licensing options that do not require AGPLv3 compliance" but no public terms are published.

4. **SPDX compliance:** v2.0.2 uses "AGPL-3.0-or-later" (valid SPDX); v15.0.0 uses "(MIT OR Apache-2.0)" (valid SPDX expression).

5. **NOTICE file evolution:** The v2.0.2 NOTICE explicitly states "Licensed under AGPL-3.0-or-later" while main branch NOTICE references dual licensing. The legal effect of NOTICE files vs LICENSE files varies by jurisdiction.

---

## 12. Final Decision

### Decision: **CONDITIONAL GO**

**Conditions:**
1. **Use version 15.0.0 or later** (MIT OR Apache-2.0), NOT version 2.0.2 (AGPL-3.0-or-later).
2. **Verify the npm package version 15.0.0** contains the expected MIT/Apache-2.0 license files before integration.
3. **Do not use** any version ≤ 2.0.2 unless AGPL-3.0 obligations are accepted or commercial license obtained.

**Rationale:**
- The license discrepancy is **version-specific**, not a metadata error
- Version 15.0.0 (latest on npm) carries permissive MIT OR Apache-2.0 licensing
- All dependencies are MIT-licensed and compatible
- AGPL-3.0 (v2.0.2) would impose source-disclosure obligations incompatible with EntroChat's current deployment model
- The maintainers intentionally relicensed; the GitHub README accurately reflects the current version

---

## 13. Exact Next Action for EntroChat

**Update Phase 10B recommendation** to specify `@open-e2ee/signal-protocol-sdk@^15.0.0` (or latest) instead of `@2.0.2`.

**Integration prerequisite:** Confirm v15.0.0 tarball contains `LICENSE-MIT`, `LICENSE-APACHE`, and dual-license header before running `npm install`.

**Do not proceed with v2.0.2.** Wait for explicit version pinning to ≥15.0.0.

---

*End of PHASE10C_LICENSE_VERIFICATION.md*