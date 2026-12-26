# Technology Stack & Evaluation

Finalized Phase 0.6 technology stack (no application code or dependencies installed yet; awaiting Phase 0.6 approval).

---

## 1. Selected Technology Stack

| Layer | Selected Technology | Rationale |
|---|---|---|
| **Reverse Proxy (PEP)** | **NGINX** (`auth_request`, `sub_filter`, `proxy_pass`, `error_page`) | Production-grade L7 proxy for unmodified apps; supports `100 ms` `proxy_read_timeout` and `error_page 500 502 503 504 = @pdp_fail_open` without extra modules. |
| **Policy Decision Service (PDP)** | **Python 3.11+ with FastAPI (ASGI / Uvicorn)** | Clean REST API (`/api/v1/evaluate`, `/telemetry`, `/trap/*`, `/challenge`, `/metrics`) with native Python ML integration. |
| **Session Evidence Store** | **In-process TTL Cache** + **Redis Adapter Interface** | Sub-ms in-memory TTL store (15–30 min) for Phase 1; clean Redis adapter (disk persistence disabled) for future multi-worker scaling. |
| **Risk Scoring & ML** | **Rule-Based Baseline + Calibrated Logistic Regression** (`scikit-learn`); optional lightweight GBDT (*LightGBM*) only if justified | Fast, interpretable weights for ablation; avoids synthetic overfitting. |
| **Client Edge Collector** | **Vanilla ES6 JavaScript** (`<5 KB`) | Zero runtime dependencies, zero fingerprinting APIs, supports SSR and SPA targets. |
| **Target Testbed Apps** | **Phase 1:** Unmodified SSR HTML Form App <br> **Phase 2:** Unmodified SPA + REST/JSON API | Validates zero-modification protection across architectures. |
| **Packaging & Testing** | **Docker Compose** + `pytest` + `Playwright` + `httpx` | Reproducible local testbed, fail-open/latency benchmarks, accessibility checks, and 3-tier bot evaluation. |

---

## 2. Explicitly Deferred / Rejected Alternatives

- **Tarpit Mitigation Tier:** **Deferred** — NGINX `auth_request` cannot reliably inject per-request artificial delays on `200 OK` without risking the `100 ms` PDP timeout or adding `njs`/Lua complexity. Using a 3-tier **Allow / Verify / Block** model (with standard NGINX `limit_req` available if needed) is cleaner and safer.
- **FastAPI as Standalone Reverse Proxy:** Rejected — not suited for L7 proxying of arbitrary websites.
- **Kernel eBPF (Beeline-style) & Homomorphic Encryption:** Rejected — out of scope and unnecessary when raw trajectories remain in-browser.
- **Online Reinforcement Learning:** Deferred — unstable in live traffic; calibrated rules + Logistic Regression provide reproducible baselines.
