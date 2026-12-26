# Research Objectives

## Refined Primary Objective
> Design, implement, and empirically evaluate a **reusable, privacy-aware reverse-proxy middleware** (`NGINX PEP` + `FastAPI PDP`) that detects automated web traffic by fusing **7 in-browser coarse interaction summary features** (zero raw `(x, y, t)` uploads, zero device fingerprinting), **server-side HTTP request cadence**, and **session-rotated, accessibility-safe honeypot signals** into an **explainable, ephemeral session risk model** enforcing a **3-tier mitigation ladder (Allow, Verify, Block)** with an **accessible interactive micro-challenge**, **ephemeral single-origin HMAC tokens**, and a **fail-open `100 ms` PDP timeout**.

---

## Specific Sub-Objectives

1. **RO1 — Privacy-By-Design Edge Feature Extraction:**
   Define and implement an in-browser collector that computes 7 coarse kinematic/interaction summary features (`vel_var`, `curv_ent`, `pause_ratio`, `scroll_cadence`, `key_int_var`, `evt_count`, `dwell_ms`) in memory, discards raw events immediately, and collects zero browser/device fingerprints.
2. **RO2 — Phased SSR, SPA & JSON API Deception & Instrumentation:**
   Implement NGINX `sub_filter` HTML injection (with explicit handling of compression, CSP, content types, and streaming exclusions) for SSR forms first, followed by client-side dynamic DOM traps and decoy API endpoints for SPAs and REST/JSON APIs, adhering to OWASP accessibility attributes (`aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"`).
3. **RO3 — Explainable Risk Fusion, 3-Tier Enforcement & Fail-Open Availability:**
   Formulate an ephemeral session risk accumulator (rule-based + calibrated Logistic Regression baseline; optional lightweight GBDT only if justified) driving **Allow (`200`)**, **Verify (`401` accessible micro-challenge)**, and **Block (`403`)** decisions, with NGINX `auth_request` configured for **`100 ms` fail-open** on infrastructure failures (`500`/`502`/`503`/`504`) while strictly enforcing explicit `401`/`403` security decisions. *(Tarpit is deferred to avoid `auth_request` timeout conflicts and extra proxy module complexity.)*
4. **RO4 — Combined Offline & Exploratory Live Evaluation:**
   Evaluate the central hypothesis—whether privacy-preserving behavioural aggregation fused with request intelligence and honeypot evidence retains useful bot-detection performance—using: (a) participant-split *BeCAPTCHA-Mouse* (mouse-only) for train/validation/test and raw-vs-aggregated ablation, (b) an exploratory, consent-approved 15–30 volunteer study across mouse, trackpad, keyboard-only, and autofill workflows, and (c) 3 controlled bot tiers (`httpx`, Playwright, stealth Playwright).
