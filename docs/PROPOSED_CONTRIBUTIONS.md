# Proposed Contributions, Dataset & Evaluation Strategy

In accordance with our Phase 0 / 0.6 adversarial audit (`research/research_gap/novelty_assessment.md`), we do **not** claim that combining existing techniques alone is novel. Our central hypothesis investigates whether **privacy-preserving behavioural aggregation** (7 coarse in-browser summaries, zero raw `(x, y, t)` uploads, zero fingerprinting), when fused with **server-side request intelligence** and **honeypot evidence** in reusable middleware, retains useful bot-detection performance.

---

## 1. Defensible Contributions

1. **C1 — Privacy-Preserving Behavioural Aggregation Ablation:**
   - Quantifying the detection-accuracy vs. data-minimization trade-off between raw kinematic features and our 7 edge-aggregated summary features on participant-split *BeCAPTCHA-Mouse* (Accuracy, Precision, Recall, F1, ROC-AUC, FPR).
2. **C2 — Reusable NGINX PEP + FastAPI PDP Middleware Across Unmodified Architectures:**
   - A Docker-Compose-packaged middleware protecting unmodified SSR (Phase 1) and SPA/REST API (Phase 2) targets, explicitly addressing `sub_filter` limits, session-token correlation, `100 ms` fail-open availability, and accessibility-safe traps.
3. **C3 — Combined Offline + Exploratory Live Modality & Bot-Tier Benchmark:**
   - Pairing participant-split *BeCAPTCHA-Mouse* with an exploratory live volunteer study (mouse, trackpad, keyboard-only, autofill) and 3 controlled bot tiers (`httpx`, standard Playwright, stealth Playwright).

---

## 2. Dataset Compatibility & Limitations

- **What *BeCAPTCHA-Mouse* (Acien et al., 2022) Actually Supports:**
  - Real human **mouse trajectories** + function-based and GAN-generated synthetic bot mouse trajectories.
  - Supports extracting pointer kinematics (`vel_var`, `curv_ent`, `pause_ratio`, `evt_count`, `dwell_ms`).
  - **Does NOT provide:** trackpad data, keyboard-only navigation, browser autofill, scroll events (`scroll_cadence`), keystroke intervals (`key_int_var`), or HTTP request logs.
- **Participant-Level Separation:**
  - *BeCAPTCHA-Mouse* is split strictly by **participant ID** into Train / Validation / Held-Out Test sets so no participant's trajectories appear in multiple splits (zero identity leakage).
- **Exploratory Live Volunteer Study (15–30 Participants):**
  - Kept **strictly separate** from model training; subject to ethics/IRB approval and informed consent.
  - Required specifically to evaluate modalities absent from *BeCAPTCHA-Mouse* (**trackpad, keyboard-only, autofill**) and live end-to-end middleware behaviour.

---

## 3. Evaluation, Benchmarking & Reporting Methodology

### Controlled Bot Tiers
1. **Tier 1 (Naive HTTP):** `curl` / `httpx` scripts (no JS execution; triggers missing-telemetry / cadence / decoy API signals).
2. **Tier 2 (Standard Headless):** Unmodified Playwright headless scripts.
3. **Tier 3 (Stealth / Mimicry):** Stealth-patched Playwright with randomized delays and synthetic Bezier/jitter mouse paths.

### Measurable Reporting Standards (No Absolute "0% FP" Claims)
- **Classification & Error Reporting:** Report Accuracy, Precision, Recall, F1, ROC-AUC, **observed false-positive count**, **sample size ($N$)**, **modality-specific FPR** (mouse, trackpad, keyboard-only, autofill), and **95% Wilson score confidence intervals** where appropriate.
- **Latency Benchmarking Methodology (Targets, Not Guarantees):**
  - Performance targets: NGINX middleware overhead `15–20 ms` p95, PDP inference `<10 ms`, PDP timeout `100 ms`.
  - Protocol: Warm-up phase followed by fixed-concurrency load sweeps (`c = 1, 10, 50`) comparing three baselines: (1) Direct Origin, (2) NGINX Proxy Only, (3) NGINX + FastAPI PDP; report **p50, p95, p99** latency and throughput.
- **Availability & Fail-Open Testing:** Simulate PDP crash, connection refused, and `>100 ms` hang; verify origin availability, aggregate fallback counter increment (zero PII), and continued enforcement of explicit `401`/`403` PDP decisions.
