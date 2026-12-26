# Project Overview: Privacy-Aware Adaptive Passive CAPTCHA Middleware

**Domain:** Cybersecurity | Web Security | Bot Detection | Behavioural Analysis | Honeypot-Based Detection | Privacy-Preserving Systems  
**Current Phase:** Phase 0.6 — Specification & Technical Feasibility Audit (Pre-Implementation)

---

## 1. Purpose
This project investigates and designs a **reusable, privacy-aware reverse-proxy middleware** (`NGINX PEP` + `FastAPI PDP`) that protects unmodified web applications (SSR HTML apps first, followed by SPAs and REST/JSON APIs) against automated bot traffic without subjecting legitimate users to constant interactive CAPTCHAs or invasive browser fingerprinting.

## 2. Why Middleware (Not a Standalone CAPTCHA Website)
By operating as an HTTP reverse-proxy Policy Enforcement Point (modeled on NIST SP 800-207), the system:
- Monitors request cadence and session behaviour without modifying backend application business logic.
- Injects a lightweight edge collector and accessibility-safe honeypots into supported SSR HTML responses (and dynamically in SPAs via the collector script).
- Accumulates ephemeral session evidence and enforces a 3-tier mitigation ladder (**Allow**, **Verify**, **Block**) with a `100 ms` fail-open availability guard.

## 3. Phase 0.6 Status & Boundaries
Phase 0 architectural, privacy, and technology decisions have been **selected and documented** in `docs/` pending final Phase 0.6 approval. **No application code, dependencies, Docker configurations, or Git repositories have been created.** Implementation begins only after explicit approval of Phase 0.6.
