# Master Specification Draft (Phase 0.6 Final)

**Status:** Phase 0.6 Corrected & Audited Specification — Awaiting User/Supervisor Approval Before Phase 1  
**Project:** Privacy-Aware Adaptive Passive CAPTCHA Middleware

---

## 1. System Requirements Summary
- **Deployment:** Docker Compose local testbed packaging `NGINX (PEP)` + `FastAPI (PDP)` in front of unmodified target applications (Phase 1: SSR HTML app; Phase 2: SPA + REST/JSON API).
- **Availability Policy:** FastAPI `/evaluate` enforces an internal `80 ms` scoring deadline (`asyncio.wait_for`); NGINX `auth_request` is configured with `proxy_connect_timeout 30ms`, `proxy_send_timeout 50ms`, `proxy_read_timeout 100ms` (noting `proxy_read_timeout` is an inter-read interval, not a hard total wall-clock SLA), and `error_page 500 502 503 504 = @pdp_fail_open;` so infrastructure failures fail open (logging an aggregate fallback count with zero PII) while explicit `401 Verify` and `403 Block` decisions are strictly enforced. `/_mw/*` routes bypass `auth_request` to prevent redirect loops.

## 2. Functional Requirements
- **FR-1 (Scoped Proxying & Injection):** NGINX proxies requests to unmodified origin apps and uses `sub_filter` (with `Accept-Encoding: ""` toward origin, `sub_filter_types text/html;`, streaming exclusions) to inject `collector.js` and SSR HTML traps.
- **FR-2 (In-Browser 7-Feature Extraction):** Edge JS computes `vel_var`, `curv_ent`, `pause_ratio`, `scroll_cadence`, `key_int_var`, `evt_count`, and `dwell_ms` in memory and posts them to `/_mw/api/v1/telemetry`, discarding raw `(x, y, t)` events immediately.
- **FR-3 (Accessibility-Safe Polymorphic Honeypots):** Session-rotated hidden fields and decoy links/endpoints (`aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"`, domain-plausible names) for SSR (Phase 1) and dynamic DOM/API traps for SPA/API (Phase 2).
- **FR-4 (Session Evidence Accumulation):** FastAPI PDP fuses HTTP cadence, 4xx ratios, trap triggers, and edge summaries in an in-process TTL cache (15–30 min TTL) behind a Redis adapter interface.
- **FR-5 (Explainable Risk Scoring & 3-Tier Enforcement):** Rule-based + calibrated Logistic Regression baseline (optional GBDT only if justified) drives **Allow (`200`)**, **Verify (`401`)**, and **Block (`403`)** *(Tarpit deferred)*.
- **FR-6 (Accessible Step-Up Challenge):** Elevated-risk sessions receive a keyboard- and screen-reader-accessible micro-challenge (zero distorted text, image grids, or audio).
- **FR-7 (Aggregate-Only Dashboard):** Read-only dashboard built after core middleware validation.

## 3. Non-Functional Requirements (Performance Targets, Not Guarantees)
- **NFR-1 (Latency Targets):** NGINX middleware overhead target `15–20 ms` p95; PDP inference target `<10 ms`; PDP subrequest timeout `100 ms` (benchmarked against Direct Origin and NGINX-only baselines).
- **NFR-2 (Accessibility Reporting):** Evaluate screen-reader, keyboard-only, and browser autofill workflows, reporting observed false-positive counts, sample size $N$, and 95% confidence intervals (no absolute "0% FP" claims).
- **NFR-3 (Reproducibility):** Full local testbed reproducible via Docker Compose.

## 4. Privacy Requirements
- **PR-1:** Zero raw `(x, y, t)` or keystroke-content uploads (`0 ms` server retention).
- **PR-2:** Ephemeral human-vs-bot classification only (no persistent biometric templates; acknowledges derived summaries are not automatically anonymous without strict TTL/unlinkability).
- **PR-3:** Zero browser/device fingerprinting (aligned with W3C anti-fingerprinting guidance).
- **PR-4:** Ephemeral single-origin HMAC tokens (`HttpOnly; SameSite=Lax` session cookie `_mw_sid`, with `Secure` flag enabled for HTTPS deployments, for same-origin SSR/SPA `fetch` with `credentials: 'same-origin'`, plus in-memory `X-Session-Token` fallback for non-cookie API clients), rotated on step-up verification.
- **PR-5:** Short-TTL session state (15–30 min), daily-rotated salted IP hashes (`client_hash`) for rate-limiting only, transient `User-Agent` checks, zero PII in logs.
- **PR-6:** Zero PII requested or exposed in step-up challenge UIs.
- **SR-1 (CSRF & Origin Protection):** Validate `Origin` / `Referer` headers on all browser-based state-changing middleware endpoints (`POST /_mw/challenge/verify`, `POST /_mw/api/v1/session/init`, `POST /_mw/api/v1/telemetry`); include an ephemeral per-challenge CSRF token bound to `_mw_sid` on `/_mw/challenge/verify`; keep non-browser API `X-Session-Token` authentication strictly separate from cookie-based browser sessions.

## 5. Implementation Roadmap (Post-Approval)

1. **Phase 1 — Core SSR Middleware & Offline Calibration:**
   - Docker Compose (`NGINX` + `FastAPI PDP` + unmodified SSR app).
   - Implement `100 ms` fail-open `auth_request`, scoped `sub_filter` injection, in-process TTL store, 7-feature collector, accessible step-up challenge, and HMAC tokens.
   - Run participant-split *BeCAPTCHA-Mouse* offline ablation (raw vs. 7 coarse features) with Logistic Regression.
2. **Phase 2 — SPA/REST API Extension & Bot Tier Benchmarking:**
   - Add unmodified SPA + JSON API app, dynamic DOM traps, and decoy API endpoints.
   - Benchmark against Tier 1 (`httpx`), Tier 2 (Playwright), Tier 3 (stealth Playwright), plus latency & fail-open tests.
3. **Phase 3 — Exploratory Volunteer Study, Optional GBDT & Dashboard:**
   - Conduct separate consent-approved 15–30 volunteer study (mouse, trackpad, keyboard-only, autofill).
   - Evaluate lightweight GBDT only if justified.
   - Build read-only aggregate dashboard and finalize evaluation report.
