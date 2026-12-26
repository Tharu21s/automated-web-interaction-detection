# Recent Literature Review (2020–2026)

This document synthesizes recent peer-reviewed advances, standards, and notable preprints shaping modern passive bot detection, deception, middleware, and privacy-preserving design.

---

## 1. Modern CAPTCHA Fragility & User Cost

- **Human Cost & Abandonment:** Searles et al. (2023, *USENIX Security '23*, `10.48550/arXiv.2307.12108`) evaluated 1,400 participants across 14,000 modern CAPTCHA challenges, finding solving times of 3.6s to >42s, 71–81% image-grid accuracy, and measurable task abandonment `[Author-reported]`.
- **Text CAPTCHA Brittleness:** Ousat et al. (2024, *ACM WWW '24*, `10.1145/3589334.3645619`) found >3,100 Tranco sites still using text CAPTCHAs, with pre-trained ML + local optimization solving >20% of unseen text CAPTCHAs in a single attempt `[Author-reported]`.

## 2. Collapse of Static Browser Fingerprinting

- **Fingerprint Evasion:** Vastel et al. (2020, *NDSS MADWeb*, `10.14722/madweb.2020.23010`) crawled the Alexa Top 10K (finding 291 blocking sites, 93 using fingerprinting) and demonstrated that attribute spoofing bypasses basic fingerprinting with minimal effort `[Author-reported]`.
- **Commercial Anti-Bot Bypass:** Amin Azad et al. (2020, *DIMVA*, `10.1007/978-3-030-52683-2_7`) tested commercial fingerprint-heavy anti-bot services and found up to 82% of protected sites were bypassed using alternative browser/mobile automation setups `[Author-reported]`.
- **Header vs. JS Measurement:** Gundelach, Mühlhauser, & Herrmann (2026, *ARES / arXiv:2606.14525*) measured 40,000 page visits across 10,000 sites, reporting a 15% soft-block rate for headless Chromium where 75% of Chromium-only blocks stemmed from header-level checks `[Author-reported]`.

## 3. Passive Behavioural Biometrics & Adaptive Defense

- **Multi-Modal Log + Mouse Fusion:** Iliou et al. (2021, *ACM DTRAP*, `10.1145/3447815`) fused server-side web logs with client-side mouse behavioural biometrics on the BORDaR dataset against human, moderate, and advanced (fingerprint + human-like mouse) bots, demonstrating improved balanced accuracy over single-modality baselines `[Verified]`.
- **Single-Trajectory Kinematic Detection:** Acien et al. (2022, *Pattern Recognition*, `10.1016/j.patcog.2022.108643`) introduced *BeCAPTCHA-Mouse* (58 humans + heuristic/GAN synthetic bots), achieving 93% average detection accuracy from a single mouse trajectory `[Author-reported]`.
- **Lightweight Sequence Models:** Niu et al. (2024, *Engineering Applications of AI*, `10.1016/j.engappai.2024.108801`) showed compact time-series neural models on position-difference and directional-velocity sequences outperform heavy image-CNN pipelines `[Author-reported; exact metrics paywalled]`.
- **Survey of Drift & Privacy:** Khan, Devlen, Manno, & Hou (2024, *ACM Computing Surveys*, `10.1145/3640311`) highlighted that mouse trajectories carry re-identification/cognitive-profiling risks and suffer false-positive drift across hardware (mouse vs. trackpad) and UI layouts `[Verified]`.
- **RL-Driven Adaptive Defense (Caveated):** Indukuri et al. (2026, *Electronics*, `10.3390/electronics15112363`) modeled adaptive bot defense (observe, honeypot, graded CAPTCHA, allow, block) as a POMDP with PPO-LSTM and XGBoost, reporting 96.4–98.8% (PPO) and 99.48% / 1.000 ROC-AUC (XGBoost) `[Author-reported]`. *Caveat:* Evaluated solely in a simulated ticket-app sandbox; 1.000 ROC-AUC indicates synthetic separability rather than production generalization `[Own analysis]`.

## 4. Modern Deception & Middleware Signals

- **Domain-Plausible Honeytokens:** Şahin, Hébert, & Cabrera Lozoya (2022, *ACNS*, `10.1007/978-3-031-09234-3_17`) used app-corpus word embeddings to generate realistic HTTP honey parameters indistinguishable from real parameters in human surveys `[Author-reported]`.
- **Defending Against LLM Agents:** Ayzenshteyn, Weiss, & Mirsky (2025, *USENIX Security '25*) introduced *CHeaT*, using cloaking, LLM-specific honeytokens, and recursive/context-exhaustion traps to stop autonomous LLM agents across 11 CTF machines `[Author-reported]`.
- **Protocol & Edge Signals (Preprints):** Jarad & Bicakci (2026, `arXiv:2602.09606`) trained CatBoost/XGBoost on 227,404 JA4 TLS fingerprint records (0.998 AUC) `[Author-reported]`, though JA4 requires direct TLS termination visibility and can be spoofed `[Own analysis]`. Brandner et al. (2026, *Beeline*, `arXiv:2605.31084`) demonstrated an eBPF fast-path / userspace slow-path proxy split; while kernel eBPF is out of scope for an undergraduate project, the architectural fast-path/slow-path pattern transfers cleanly to userspace reverse proxies `[Own analysis]`.

## 5. Privacy-Preserving Protocols & Standards

- **Privacy Pass:** IETF RFC 9576 (Davidson, Iyengar, & Wood, 2024, `10.17487/RFC9576`) standardizes blind-signed/VOPRF `PrivateToken` issuance and redemption to prevent cross-site tracking after human attestation `[Verified]`.
- **Anti-Fingerprinting:** W3C *Mitigating Browser Fingerprinting in Web Specifications* (Doty & Ritter, 2025) restricts high-entropy device/canvas/font/timer APIs `[Verified]`.
- **Cryptographic vs. Edge Privacy:** Baig & Eskeland (2022, *SECRYPT*, `10.5220/0011141400003283`) applied homomorphic encryption to keystroke templates (80–255 ms overhead) `[Author-reported]`—unnecessary for anonymous bot detection if coarse features are extracted in-browser `[Own analysis]`.
- **GDPR & EU AI Act:** Martínez Llamas et al. (2025, *Open Research Europe*, `10.12688/openreseurope.19347.1`) mapped bot-detection telemetry to GDPR data minimization and EU AI Act risk tiers `[Verified]`.
