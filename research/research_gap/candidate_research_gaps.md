# Candidate Research Gaps Evaluation & Ranking

We evaluated the 7 candidate research directions against verified literature, competing approaches, feasibility for an undergraduate research team, and experimental validation requirements.

---

## Evaluation of the 7 Candidate Directions

| # | Candidate Direction | Closest Competing Work | What Remains Unresolved | Potential Technical Contribution | Feasibility | Experimental Validation Needed | Rank |
|---|---|---|---|---|---|---|---|
| **1** | **Privacy-aware multi-signal bot detection** | Iliou et al. (2021); Acien et al. (2022); Doty & Ritter (2025) | Existing multi-signal detectors stream raw trajectories or use device fingerprinting; privacy-preserving edge aggregation vs. accuracy trade-off is unmeasured in middleware. | In-browser coarse kinematic/interaction summary extraction (zero raw `(x,y,t)`, zero fingerprinting) fused with HTTP cadence & honeypot signals. | **High** | Ablation comparing raw vs. edge-aggregated features (ROC-AUC, F1, FPR) + payload/entropy privacy audit. | **1 (Core)** |
| **2** | **Middleware-based passive bot protection** | NIST SP 800-207; Han et al. (2017); Arias-Cabarcos et al. (2019) | Academic detectors are mostly app-embedded; reusable reverse-proxy middleware combining passive JS injection + trap injection + ephemeral tokens needs end-to-end validation. | Transparent HTTP reverse-proxy (PEP) injecting passive collector + rotated traps and enforcing policy profiles with zero backend code changes. | **High** | Latency overhead (<10–20 ms p95), throughput, and drop-in deployment across 2+ heterogeneous web apps (e.g., SSR + SPA). | **2 (Core)** |
| **3** | **Honeypot interaction as one component of an explainable risk model** | Han et al. (2017); Şahin et al. (2022); OWASP | Honeypots alone have ~36% bypass by skilled/headless bots; integrating session-rotated, accessibility-safe traps as a weighted signal in an explainable risk model is under-evaluated against headless bots. | Polymorphic/session-rotated hidden fields & decoy endpoints (`aria-hidden`, `tabindex="-1"`, `autocomplete="off"`) feeding an interpretable risk score. | **High** | Measure trap trigger rate vs. stealth Playwright bypass rate and screen-reader/autofill 0% FP verification. | **3 (Core)** |
| **4** | **Adaptive risk-based mitigation** | Wiefling et al. (2019); Indukuri et al. (2026) | Indukuri et al. (2026) used RL only in a simulated sandbox; deterministic/calibrated graduated mitigation (allow / tarpit / step-up / block) in real middleware is needed. | Calibrated 4-tier risk-to-action controller with ephemeral RFC-9576-inspired pass tokens to prevent repeated friction. | **High** | Measure human friction rate (% challenged), task completion, and bot containment across tiers. | **4 (Core)** |
| **6** | **False-positive reduction for legitimate users** | Searles et al. (2023); Khan et al. (2024) | Hardware drift (mouse vs. trackpad) and keyboard-only/mobile users trigger FPs in cursor-only models. | Modality-aware risk calibration (do not penalize missing pointer data if HTTP cadence + traps are clean; step-up instead of hard block). | **Medium-High** | Stratified FPR across mouse, trackpad, keyboard-only, and mobile users. | **5 (Supporting)** |
| **7** | **Lightweight detection with limited computational resources** | Niu et al. (2024); Brandner et al. (2026) | Heavy CNNs/homomorphic crypto add latency; lightweight tabular/tree or logistic models on compact summaries are practical. | Benchmark lightweight tabular models (e.g., Logistic Regression / LightGBM / small MLP) on edge-aggregated features for <10 ms inference. | **High** | CPU, memory, and p95 inference latency benchmarks under concurrent load. | **6 (Supporting)** |
| **5** | **Behavioural detection under changing bot behaviour** | Akrout et al. (2019); Vastel et al. (2020) | Continual adversarial RL/LLM adaptation requires large-scale live adversarial red-teaming and online retraining loops. | Evaluating robustness against a fixed suite of bot tiers (naive HTTP, headless Playwright, human-like Bezier/jitter bots) rather than full continual learning. | **Low-Medium** | Multi-tier bot benchmark (scripted, headless, synthetic-mouse bots); continual online retraining deferred to future work. | **7 (Scope-limited)** |

---

## Selection Decision (Do Not Force All 7)

Following our Phase 0 discipline, we **do not** force all 7 directions into the final project:
- **Core Focus (Directions 1 + 2 + 3 + 4 integrated):** A **privacy-aware, reverse-proxy middleware** fusing edge-aggregated interaction summaries, server-side request cadence, and accessibility-safe polymorphic honeypots into an explainable risk score with graduated mitigation and ephemeral pass tokens.
- **Built-in Engineering Constraints (Directions 6 & 7):** Modality-aware FP reduction and lightweight (<10 ms) inference are treated as mandatory evaluation criteria, not separate standalone theses.
- **Explicitly Scoped Out (Direction 5 continual adaptation):** Evaluated against tiered synthetic/headless bot adversaries rather than claiming unsolved continual online adversarial RL adaptation.
