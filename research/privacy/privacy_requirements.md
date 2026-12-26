# Privacy & Data Protection Specification

Designed to align with **GDPR data minimization principles** (Krausová, 2018; Martínez Llamas et al., 2025) and **W3C anti-fingerprinting guidance** (Doty & Ritter, 2025), and inspired by **IETF RFC 9576** ephemeral attestation tokens.

> [!IMPORTANT]
> **Compliance & Anonymity Disclaimer:** This document defines technical privacy-by-design controls. We do **not** claim formal GDPR legal compliance, W3C specification compliance, mathematical anonymity, or cryptographic unlinkability without formal legal audit or VOPRF/blind-signature separation. Removing raw `(x, y, t)` coordinates reduces re-identification risk but does **not** automatically render derived behavioural summaries anonymous—which is why strict ephemeral TTLs and zero cross-session profiling are mandatory.

---

## 1. Privacy Threat Model
1. **Server-Side Behavioural Profiling / Re-Identification:** Streaming raw mouse trajectories or keystroke timings enables user re-identification, cognitive-load inference, or biometric template creation (Krausová, 2018; Khan et al., 2024).
2. **Cross-Site / Persistent Device Tracking:** Canvas, WebGL, AudioContext, font enumeration, and persistent cookies enable covert tracking across sessions and origins (Doty & Ritter, 2025).
3. **Log & Step-Up UI Leakage:** Plaintext IP logging, raw User-Agent archiving, or PII-bearing challenge prompts (Wiefling et al., 2019) expose user identities in operational logs.

---

## 2. Data Collected, Purpose & Handling Rules

| Data Element | Purpose | Handling & Transformation | Retention / Expiry |
|---|---|---|---|
| **Raw `(x, y, t)`, scroll, key intervals** | Compute coarse interaction summary | Computed **in-browser memory only**; never transmitted; raw buffer discarded immediately after summary flush. | `0 ms` on server (never sent) |
| **Coarse Behavioural Summary (7 scalars)** | Bot-vs-human session risk scoring | Transmitted as 7 aggregated floats/ints per window (`POST /_mw/api/v1/telemetry`); stored only in ephemeral session entry. | **15–30 min TTL** (auto-purged) |
| **Client IP Address** | Short-window rate-limiting & burst detection | Never stored or logged in plaintext. Transformed in-memory via **daily-rotated salted HMAC-SHA256** (`client_hash`) for ephemeral rate counters. | Daily salt rotation; **15–30 min TTL** per counter |
| **User-Agent Header** | Coarse header-sanity check (e.g., `curl`/headless) | Evaluated transiently in `/evaluate`; **never stored** in session store or logs. | `0 ms` (transient only) |
| **Ephemeral Session Token** | Correlate NGINX requests, telemetry, and traps | Single-origin, short-TTL (15–30 min) HMAC-signed token; `HttpOnly; SameSite=Lax` (plus `Secure` on HTTPS) session cookie `_mw_sid` (no `Max-Age`) for same-origin SSR & SPA `fetch` (`credentials: 'same-origin'`), with `Origin`/`Referer` + CSRF checks on state-changing endpoints; separate `X-Session-Token` for non-browser API clients. Rotated on step-up verification. | **15–30 min TTL** (browser session / server TTL) |
| **Aggregate Operational Metrics** | Monitoring dashboard & evaluation | Counter totals only (requests, allow/verify/block/fallback counts, trap hits, p50/p95 latency). Zero session IDs, zero IP hashes, zero behavioural vectors. | Retained for experiment/operations only |

---

## 3. Logging Restrictions & Data Deletion
- **Logging Restrictions:** NGINX and FastAPI access/error logs **must not** record client IPs, `User-Agent` strings, query parameters containing tokens, or `/telemetry` payloads in plaintext. Fail-open fallback logs record only timestamp and fallback event count.
- **Data Deletion & Expiry:** All ephemeral session records reside in an in-process TTL cache (or Redis with `EX` TTL and RDB/AOF persistence disabled) and expire automatically after 15–30 minutes without manual deletion jobs.
- **Step-Up UI:** Never requests or displays personal identifiers (email, phone, account info).
