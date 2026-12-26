# Consolidated Literature Comparison Matrix

| Paper / Standard | Detection Methodology | Behavioural Signals | Honeypot Usage | ML / Scoring | Adaptive Response | Privacy Protection | Middleware Integration | Dataset | Evaluation Metrics | Key Limitations |
|---|---|---|---|---|---|---|---|---|---|---|
| **Bursztein et al. (2010)** `IEEE S&P` | Empirical CAPTCHA study | None | None | None | None | None | Standalone study | 318k+ human solves (21 schemes) | Solve accuracy, solve time | Pre-CNN era; MTurk bias `[OA]` |
| **Chu et al. (2013)** `Comput. Netw.` | Passive JS biometrics | Mouse + keystroke | None | Supervised classifier | Binary block | Raw telemetry to server | Embedded JS on blog | Blog comment logs | Accuracy (>99%), FAR/FRR `[AR]` | Dated (2013); narrow blog scope `[OA]` |
| **Sivakorn et al. (2016)** `IEEE EuroS&P` | Attack on semantic CAPTCHAs | Risk-engine probing | None | Deep CNN + semantic map | N/A (attack) | N/A | N/A | reCAPTCHA v2 & FB images | Solve rate (70.78% / 83.5%), latency `[AR]` | Paywalled PDF; 2015–16 snapshot `[UI]` |
| **Han et al. (2017)** `ACM MTD` | Web deception | None | Hidden fields, decoy links, honey params | Deterministic trap match | Alert / block | No PII needed | **Proxy/middleware HTML injection** | 258 users (7 mo) + 150 red-team | FP (0%), bypass rate (36%) `[AR]` | 36% skilled-attacker bypass ceiling `[VF]` |
| **Arias-Cabarcos et al. (2019)** `ACM CSUR` | Adaptive auth survey | Contextual & behavioural | None | Thresholds, Bayesian, ML | **Graduated step-up** | Flags tracking risk | **4-layer PEP/PDP/PA model** | Literature survey | Qualitative taxonomy | No empirical benchmark `[VF]` |
| **Wiefling et al. (2019)** `IFIP SEC` | Risk-based auth audit | 247 login/context features | None | RBA risk scoring | **Allow / step-up / block** | Warns of step-up PII leaks | Auth service layer | 8 services + 780 users (1.8 yr) | Friction vs. block rate | Black-box weights; single-sector `[VF]` |
| **Jonker et al. (2019)** `ESORICS` | Fingerprint surface audit | None | None | Signature matching | N/A (measurement) | Measures tracking surface | Client JS survey | 14 bot tools + Alexa 1M | Prevalence (12.8% Top 1M) `[AR]` | Misses server-side/behavioural `[OA]` |
| **Luo et al. (2019)** `arXiv` *(Preprint)* | Sitemap graph + CNN | Request sequences | None | 2D CNN | Binary | Log-only (no client PII) | Server log pipeline | 35-day Bing/enterprise logs | Precision/Recall (~95%) `[AR]` | Needs static sitemap; cold-start `[VF]` |
| **Akrout et al. (2019)** `arXiv` *(Preprint)* | RL attack on reCAPTCHA v3 | Cursor trajectory MDP | None | RL policy | N/A (attack) | N/A | N/A | 100x100 & 1000x1000 grids | Bypass rate (96.7–97.4%) `[AR]` | Non-peer-reviewed 2019 snapshot `[OA]` |
| **Vastel et al. (2020)** `NDSS MADWeb` | Fingerprinting resilience | None | None | Attribute consistency | Block | Exposes invasive FP | Client JS probing | Alexa Top 10K (291 blocking) | FP usage (31.96%), bypass ease `[AR]` | Low resilience to spoofing `[VF]` |
| **Amin Azad et al. (2020)** `DIMVA` | Third-party anti-bot audit | Mixed JS probes | None | Commercial black-box | Block / challenge | Exposes heavy FP | Third-party JS/CDN | Commercial protected sites | Bypass rate (up to 82%) `[AR]` | 2020 snapshot `[OA]` |
| **Iliou et al. (2021)** `ACM DTRAP` | **Log + Mouse fusion** | Mouse (spatial/temporal) + HTTP logs | None | Supervised ML | Binary / risk | Raw mouse + logs | Dual-module backend | BORDaR (human/mod/adv bots) | Balanced acc, F-score `[AR]` | No honeypots; no edge privacy `[OA]` |
| **Acien et al. (2022)** `Pattern Recognit.` | Passive mouse biometrics | Single mouse trajectory | None | Neuromotor + GAN + ML | Passive score | Raw trajectory benchmark | Client JS + ML | BeCAPTCHA-Mouse (58 humans) | Accuracy (93%) `[AR]` | Hardware/DPI drift; mouse-only `[OA]` |
| **Şahin et al. (2022)** `ACNS` | Realistic honey parameters | None | **Dynamic honey params** | Word embeddings | Trap match | No user PII | App/proxy parameter injection | 2 web app APIs + survey | Indistinguishability `[AR]` | OOV identifiers; static survey `[OA]` |
| **Baig & Eskeland (2022)** `SECRYPT` | Encrypted continuous auth | Keystroke & swipe | None | Homomorphic SMD | Continuous score | **Homomorphic encryption** | Auth server | Public keystroke + swipe | EER, 80–255 ms overhead `[AR]` | Overkill for anonymous bots `[OA]` |
| **Searles et al. (2023)** `USENIX Sec` | Modern CAPTCHA user study | Solving time/perception | None | None | Interactive challenge | None | Standalone study | 1,400 users, 14,000 solves | Time (3.6–42s+), Acc (71–81%) `[AR]` | MTurk bias `[AR]` |
| **Niu et al. (2024)** `Eng. Appl. AI` | Lightweight sequence DL | Mouse diff + velocity | None | Lightweight time-series DNN | Passive score | Compact series | Network/middleware | Balabit + custom | Outperforms image-CNNs `[AR]` | Exact metrics paywalled `[UI]` |
| **Ousat et al. (2024)** `ACM WWW` | Text CAPTCHA brittleness | None | None | Pre-trained ML + local opt | N/A (attack) | N/A | N/A | >3,100 Tranco sites | >20% 1-attempt solve `[AR]` | Narrow text-CAPTCHA focus `[OA]` |
| **Khan et al. (2024)** `ACM CSUR` | Mouse biometrics survey | Trajectories, clicks, scroll | None | ML/DL taxonomy | Passive/continuous | **Flags profiling/drift risks** | Survey | Multi-benchmark review | Qualitative synthesis | Full PDF paywalled `[UI]` |
| **Davidson et al. (2024)** `IETF RFC 9576` | Cryptographic attestation | None | None | Blind RSA / VOPRF | Token redemption | **Unlinkable pass tokens** | Attester/Issuer/Origin | Protocol standard | N/A (standard) | Needs trust split for cross-site `[OA]` |
| **Ayzenshteyn et al. (2025)** `USENIX Sec` | Active LLM deception | Agent tool-use traps | **Cloak, Honey, Trap** | Rule/template traps | **Tarpit / loops** | No user PII | CLI/app instrumentation | 11 CTF machines | 100% agent stop rate `[AR]` | Static templates; counterattack risk `[OA]` |
| **Indukuri et al. (2026)** `Electronics` | POMDP adaptive defense | Mouse, clicks, keys, scroll | **Honeypot action** | PPO-LSTM + XGBoost | **Observe/Honeypot/CAPTCHA/Block** | Not privacy-focused | App-integrated sandbox | Simulated ticket app | 96.4–98.8% (PPO), 1.000 AUC `[AR]` | **Simulated sandbox only; MDPI** `[OA]` |
| **Jarad & Bicakci (2026)** `arXiv` *(Preprint)* | TLS ClientHello ML | None (protocol layer) | None | CatBoost / XGBoost | Pre-JS risk score | **Zero-JS, zero-PII** | **TLS proxy edge** | 227,404 JA4DB records | 0.998 AUC, 98.63% acc `[AR]` | Needs TLS termination; spoofable `[OA]` |

*(Note: `[VF]` = Verified, `[AR]` = Author-reported, `[OA]` = Own analysis, `[UI]` = Unverified/Paywalled.)*

---

## Synthesis: Solved vs. Unsolved vs. Saturated

### A. What Existing Systems Have Already Solved
1. **Interactive CAPTCHA obsolescence:** Distorted text, audio, and static semantic image puzzles are both user-hostile (Bursztein 2010; Searles 2023) and broken by ML solvers (Sivakorn 2016; Ousat 2024).
2. **Static browser fingerprinting insufficiency:** Probing canvas/WebGL/DOM flags is widely deployed (Jonker 2019) but easily bypassed by stealth automation (Vastel 2020; Amin Azad 2020) and conflicts with W3C anti-fingerprinting standards (Doty & Ritter 2025).
3. **Proxy-injected web deception:** Middleware HTML trap injection achieves near-zero false positives for normal users (Han et al. 2017) and can use domain-plausible parameter names (Şahin et al. 2022) and accessibility-safe attributes (OWASP).
4. **4-layer adaptive middleware & unlinkable tokens:** NIST SP 800-207 (PEP/PDP/PA), Arias-Cabarcos et al. (2019), and IETF RFC 9576 provide mature blueprints for decoupled enforcement and unlinkable session passes.

### B. What Remains Insufficiently Addressed
1. **Privacy-by-design multi-signal fusion:** Existing academic systems (e.g., Iliou et al. 2021; Acien et al. 2022; Indukuri et al. 2026) stream raw behavioural trajectories to servers or omit GDPR/W3C minimization constraints.
2. **Real-world (non-sandbox) evaluation of passive + honeypot + graduated mitigation middleware:** Indukuri et al. (2026) tested adaptive honeypot/CAPTCHA switching only in a simulated ticket app; Han et al. (2017) tested honeypots without behavioural fusion.
3. **Resilience across input modalities & hardware drift:** Mouse-only detectors fail on keyboard-only/accessibility and mobile touch users and suffer false positives under trackpad/DPI changes (Khan et al. 2024).

### C. Saturated Research Directions (Avoid)
- Building yet another CNN/ViT solver or generator for distorted text/image CAPTCHAs.
- Proposing standalone browser fingerprinting scripts (high privacy cost, low evasion resilience).
- Standalone static `display:none` form honeypots without rendering-aware bot testing.

### D. Realistically Achievable Contributions for an Undergraduate Team
- **Not** kernel-space eBPF (Brandner 2026) or homomorphic encryption (Baig 2022).
- **Yes:** A **reusable, reverse-proxy/middleware layer** combining (1) in-browser coarse kinematic/interaction feature extraction (zero raw `(x,y,t)` uploads, zero fingerprinting), (2) server-side HTTP cadence + session-rotated accessibility-safe honeypots, (3) explainable/lightweight risk scoring with ephemeral RFC-9576-inspired session tokens, and (4) graduated mitigation—benchmarked against single-signal baselines using real human volunteers and headless Playwright/stealth bots.
