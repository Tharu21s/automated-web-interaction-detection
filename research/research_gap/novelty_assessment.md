# Novelty Assessment & Adversarial Audit

This document records the objections raised by `@independent_verifier` during Phase 0 and Phase 0.6 to prevent premature or indefensible novelty claims.

---

## 1. Claims Explicitly Rejected as Non-Novel

Combining existing techniques does **not** automatically constitute scientific novelty. Based on our verified literature, the following claims **must NOT be made**:

1. *"We are the first to fuse server-side HTTP logs with client-side mouse behavioural biometrics."*
   - **Already solved:** Iliou et al. (2021, *ACM DTRAP*, `10.1145/3447815`) already demonstrated dual-module fusion of web logs and mouse behavioural biometrics.
2. *"We are the first to combine passive observation, honeypots, and adaptive CAPTCHA switching."*
   - **Already proposed:** Indukuri et al. (2026, *Electronics*, `10.3390/electronics15112363`) modeled this exact workflow as a POMDP (albeit in a simulated sandbox).
3. *"We are the first to inject hidden-field/decoy honeypots via a web proxy."*
   - **Already solved:** Han, Kheir, & Balzarotti (2017, *ACM MTD*, `10.1145/3140549.3140555`) deployed and evaluated proxy-injected HTML deception over 7 months.
4. *"We invented unlinkable human-attestation pass tokens."*
   - **Already standardized:** IETF RFC 9576–9578 (2024) standardizes Privacy Pass.
5. *"We invented the 4-layer adaptive PEP/PDP/PA security architecture."*
   - **Already established:** Arias-Cabarcos et al. (2019, *ACM CSUR*) and NIST SP 800-207 (2020) formalize this architecture.

---

## 2. What IS Genuinely Defensible & Measurable

Our defensible contribution lies in **privacy-by-design integration, edge-feature minimization, and rigorous real-world (non-sandbox) ablation** of a reusable middleware system:

1. **Central Hypothesis (Privacy-Preserving Aggregation + Multi-Signal Fusion):**
   - Investigating whether **privacy-preserving behavioural aggregation** (7 coarse in-browser summary features, zero raw `(x, y, t)` uploads, zero device fingerprinting), when fused with **server-side request intelligence** and **accessibility-safe honeypot evidence** in reusable middleware, can retain useful bot-detection performance compared to raw-trajectory and single-signal baselines.
2. **Reusable Reverse-Proxy Middleware (NGINX PEP + FastAPI PDP):**
   - Demonstrating drop-in protection across unmodified SSR (Phase 1) and SPA/JSON API (Phase 2) applications with a `100 ms` fail-open availability guard and ephemeral single-origin HMAC tokens.
3. **Empirical Evaluation Beyond Simulated Sandboxes:**
   - Evaluating offline generalization on participant-split *BeCAPTCHA-Mouse* (mouse-only) alongside an exploratory, consent-approved volunteer study (15–30 participants across mouse, trackpad, keyboard-only, and autofill) and 3 controlled bot tiers, reporting observed FP counts, sample sizes, modality-specific results, and confidence intervals.

---

## 3. Verifier Caveats Carried Forward

- **No unverified paywalled metrics:** We will not cite exact numerical accuracies from paywalled papers (e.g., *Niu et al., 2024*) where only the abstract was accessible.
- **Preprints treated as secondary:** Non-peer-reviewed arXiv preprints (*Akrout 2019*, *BotGraph 2019*, *Jarad & Bicakci 2026*, *Beeline 2026*) inform architectural options only and are not treated as settled empirical benchmarks.
- **No over-claiming on RL/JA4/Privacy:** Deterministic/calibrated risk scoring is preferred over unstable online RL; JA4 TLS fingerprinting is out of scope for NGINX `auth_request` Phase 1; and single-origin HMAC tokens are ephemeral and cookie-free rather than cryptographically unlinkable.
