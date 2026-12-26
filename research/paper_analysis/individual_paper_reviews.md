# Individual Paper & Standard Reviews (30 Verified Sources)

Every source below was independently verified against publisher/repository metadata or official standards bodies. Labels: `[VF]` Verified fact, `[AR]` Author-reported result, `[OA]` Own analysis, `[UI]` Unverified/paywalled full-text detail.

---

## A. CAPTCHA Usability, Security & Passive Biometrics

### 1. Bursztein et al. (2010) — *How Good are Humans at Solving CAPTCHAs? A Large Scale Evaluation*
- **Metadata `[VF]`:** Elie Bursztein, Steven Bethard, Celine Fabry, John C. Mitchell, Dan Jurafsky (2010). *IEEE Symposium on Security and Privacy (S&P)*. DOI: `10.1109/SP.2010.31`. [URL](https://doi.org/10.1109/SP.2010.31)
- **Problem & Methodology `[VF]`:** Systematic crowdsourced evaluation of human accuracy and solving time across 21 text/audio CAPTCHA schemes.
- **Dataset & Results `[AR]`:** >318,000 human solves (>1,000 MTurk workers) + 14M eBay CAPTCHAs. Audio CAPTCHAs averaged ~28s with very low success; text averaged ~9.8s; non-native English speakers had lower accuracy.
- **Limitations `[UI/OA]`:** Full IEEE PDF paywalled; pre-CNN 2010 schemes; MTurk bias.
- **Relevance `[OA]`:** Justifies passive verification and warns against audio CAPTCHA fallbacks.

### 2. Chu et al. (2013) — *Blog or Block: Detecting Blog Bots Through Behavioral Biometrics*
- **Metadata `[VF]`:** Zi Chu, Steven Gianvecchio, Aaron Koehl, Haining Wang, Sushil Jajodia (2013). *Computer Networks*, 57(3), 634–646. DOI: `10.1016/j.comnet.2012.10.005`.
- **Problem & Methodology `[VF]`:** Webpage-embedded JS logger for mouse + keystroke dynamics on blog comment forms with server-side classifier.
- **Results `[AR]`:** >99% accuracy with low FAR/FRR.
- **Limitations `[OA]`:** Dated (2013); pre-headless/LLM bots; narrow blog-comment scope.
- **Relevance `[OA]`:** Historical baseline for browser interaction telemetry.

### 3. Sivakorn, Polakis, & Keromytis (2016) — *I am Robot: (Deep) Learning to Break Semantic Image CAPTCHAs*
- **Metadata `[VF]`:** Suphannee Sivakorn, Iasonas Polakis, Angelos D. Keromytis (2016). *IEEE EuroS&P*. DOI: `10.1109/EuroSP.2016.37`.
- **Problem & Methodology `[VF]`:** Two-stage attack: risk-engine probing + pre-trained CNN image-tile classification and semantic tag mapping.
- **Results `[AR]`:** Solved 70.78% of Google reCAPTCHA image challenges (19s avg) and 83.5% of Facebook image CAPTCHAs.
- **Limitations `[UI/OA]`:** Full IEEE PDF paywalled; 2015–16 snapshot.
- **Relevance `[OA]`:** Proves visual semantic puzzles alone fail against off-the-shelf DL.

### 4. Akrout, Feriani, & Akrout (2019) — *Hacking Google reCAPTCHA v3 using Reinforcement Learning*
- **Metadata `[VF]`:** Ismail Akrout, Amal Feriani, Mohamed Akrout (2019). *arXiv:1903.01003* (non-peer-reviewed preprint). [URL](https://arxiv.org/abs/1903.01003)
- **Methodology & Results `[AR]`:** Formulates cursor movement as an MDP in 100x100 and 1000x1000 grids using reCAPTCHA v3 score as reward; 96.7–97.4% bypass rate (~0.9 score).
- **Limitations `[OA]`:** Non-peer-reviewed 2019 snapshot; fragile if automation flags are present.
- **Relevance `[OA]`:** Warns that single-modality cursor scoring can be gamed by synthetic trajectories.

### 5. Iliou et al. (2021) — *Detection of Advanced Web Bots by Combining Web Logs with Mouse Behavioural Biometrics*
- **Metadata `[VF]`:** Christos Iliou, Theodoros Kostoulas, Theodora Tsikrika, Vasilis Katos, Stefanos Vrochidis, Ioannis Kompatsiaris (2021). *ACM DTRAP*, 2(3). DOI: `10.1145/3447815`.
- **Methodology & Dataset `[VF]`:** Dual-module fusion of server-side web logs and client-side mouse biometrics evaluated on BORDaR (humans, moderate bots, advanced bots with human-like mouse).
- **Results `[AR]`:** Improved balanced accuracy and F-score over single-modality baselines.
- **Limitations `[OA]`:** No honeypots; no edge-privacy minimization of raw mouse telemetry.
- **Relevance `[OA]`:** Primary peer-reviewed anchor for server-log + client-behavioural fusion.

### 6. Acien et al. (2022) — *BeCAPTCHA-Mouse: Synthetic mouse trajectories and improved bot detection*
- **Metadata `[VF]`:** Alejandro Acien, Aythami Morales, Julian Fierrez, Ruben Vera-Rodriguez (2022). *Pattern Recognition* (Elsevier). DOI: `10.1016/j.patcog.2022.108643`.
- **Methodology & Dataset `[AR]`:** Neuromotor/delta-lognormal features + heuristic/GAN synthetic bots; *BeCAPTCHA-Mouse* dataset (58 humans + synthetic bots).
- **Results `[AR]`:** 93% average accuracy from a single mouse trajectory; >36% relative improvement over baseline features.
- **Limitations `[UI/OA]`:** Full Elsevier PDF paywalled; hardware/DPI drift; mouse-only.
- **Relevance `[OA]`:** Validates compact single-trajectory kinematic features for edge extraction.

### 7. Searles et al. (2023) — *An Empirical Study & Evaluation of Modern CAPTCHAs*
- **Metadata `[VF]`:** Andrew Searles, Yoshimichi Nakatsuka, Ercan Ozturk, Andrew Paverd, Gene Tsudik, Ai Enkoji (2023). *USENIX Security '23*. DOI: `10.48550/arXiv.2307.12108`.
- **Dataset & Results `[AR]`:** 1,400 participants, 14,000 modern CAPTCHAs; 3.6s to >42s solve times, 71–81% image-grid accuracy, measurable task abandonment.
- **Relevance `[OA]`:** Strongest empirical justification for passive-first, adaptive step-up verification.

### 8. Niu et al. (2024) — *Performance evaluation of lightweight network-based bot detection using mouse movements*
- **Metadata `[VF]`:** Hongfeng Niu, Yuxun Zhou, Jiading Chen, Zhongmin Cai (2024). *Engineering Applications of AI*, 135. DOI: `10.1016/j.engappai.2024.108801`.
- **Methodology & Results `[AR]`:** Lightweight time-series DNNs on position differences + directional velocity outperformed handcrafted ML and heavy image-CNNs.
- **Limitations `[UI]`:** Full Elsevier PDF paywalled; exact numerical accuracy/latency not independently verified.
- **Relevance `[OA]`:** Supports lightweight sequence/tabular models over heavy image-CNNs.

### 9. Ousat et al. (2024) — *The Matter of CAPTCHAs: An Analysis of a Brittle Security Feature on the Modern Web*
- **Metadata `[VF]`:** Behzad Ousat et al. (2024). *ACM WWW '24*. DOI: `10.1145/3589334.3645619`.
- **Results `[AR]`:** >3,100 Tranco sites still use text CAPTCHAs; pre-trained ML + local optimization solves >20% unseen text CAPTCHAs in 1 attempt.
- **Relevance `[OA]`:** Confirms text CAPTCHAs are brittle, though narrow in scope.

### 10. Khan et al. (2024) — *Mouse Dynamics Behavioral Biometrics: A Survey*
- **Metadata `[VF]`:** Simon Khan, Cenk Devlen, Michael Manno, Daqing Hou (2024). *ACM Computing Surveys*, 56(6), Art. 154. DOI: `10.1145/3640311`.
- **Findings `[VF]`:** Comprehensive survey flagging re-identification/cognitive-profiling risks and high FRR under hardware/UI concept drift.
- **Limitations `[UI]`:** Full ACM PDF paywalled.
- **Relevance `[OA]`:** Motivates coarse, non-identifying kinematic summaries rather than raw trajectory uploads.

### 11. Indukuri et al. (2026) — *Designing CAPTCHA Systems with Reinforcement Learning for Adaptive Defense*
- **Metadata `[VF]`:** Meghana Indukuri, Eman Naseerkhan, Joshua Rose, Martin Tran, Younghee Park (2026). *Electronics* (MDPI), 15(11), Art. 2363. DOI: `10.3390/electronics15112363`.
- **Methodology & Results `[AR]`:** POMDP (PPO-LSTM + XGBoost) switching between observe, honeypot, graded CAPTCHA, allow, block in a simulated ticket app; Soft PPO 96.4–98.8% acc, XGBoost 99.48% acc / 1.000 ROC-AUC.
- **Limitations `[OA]`:** MDPI venue; simulated sandbox only (1.000 ROC-AUC is a synthetic generalization red flag).
- **Relevance `[OA]`:** Closest conceptual workflow, proving we must test on real human + stealth-bot traffic rather than synthetic sandboxes.

---

## B. Browser Fingerprinting & Anti-Bot Measurement

### 12. Jonker, Krumnow, & Vlot (2019) — *Fingerprint Surface-based Detection of Web Bot Detectors*
- **Metadata `[VF]`:** Hugo Jonker, Benjamin Krumnow, Gabry Vlot (2019). *ESORICS 2019*. DOI: `10.1007/978-3-030-29962-0_28`.
- **Results `[AR]`:** 12.8% of Alexa Top 1M (>127,700 sites) deployed client-side DOM/JS bot detection.
- **Relevance `[OA]`:** Defines the detectable JS "fingerprint surface" targeted by stealth browsers.

### 13. Vastel et al. (2020) — *FP-Crawlers: Studying the Resilience of Browser Fingerprinting to Block Crawlers*
- **Metadata `[VF]`:** Antoine Vastel, Walter Rudametkin, Romain Rouvoy, Xavier Blanc (2020). *NDSS MADWeb '20*. DOI: `10.14722/madweb.2020.23010`.
- **Results `[AR]`:** 31.96% (93/291) of blocking sites in Alexa Top 10K used fingerprinting, bypassed with minimal spoofing effort.
- **Relevance `[OA]`:** Proves static fingerprinting is brittle.

### 14. Amin Azad et al. (2020) — *Web Runner 2049: Evaluating Third-Party Anti-bot Services*
- **Metadata `[VF]`:** Babak Amin Azad, Oleksii Starov, Pierre Laperdrix, Nick Nikiforakis (2020). *DIMVA 2020*. DOI: `10.1007/978-3-030-52683-2_7`.
- **Results `[AR]`:** Commercial fingerprint-heavy anti-bots blocked >75% of naive scripts, but up to 82% of sites were bypassed via alternative automation setups.
- **Relevance `[OA]`:** Empirical proof that avoiding invasive fingerprinting sacrifices little security.

### 15. Gundelach, Mühlhauser, & Herrmann (2026) — *Detecting Bot Detection: Prevalence, Techniques, and Implications for Web Measurement Research*
- **Metadata `[VF]`:** Ralf Gundelach, Michael Mühlhauser, Dominik Herrmann (2026). *ARES 2026* / `arXiv:2606.14525`. DOI: `10.1007/978-3-032-36874-4_14`.
- **Results `[AR]`:** 40,000 visits across 10,000 sites; 15% Chromium headless soft-block rate; 75% of Chromium-only blocks used header-level signals.
- **Relevance `[OA]`:** Secondary context quantifying header-level vs. JS-level blocking.

---

## C. Honeypots & Web Deception

### 16. Han, Kheir, & Balzarotti (2017) — *Evaluation of Deception-Based Web Attacks Detection*
- **Metadata `[VF]`:** Xiao Han, Nizar Kheir, Davide Balzarotti (2017). *ACM MTD '17*. DOI: `10.1145/3140549.3140555`.
- **Results `[AR]`:** 0 false alarms across 258 users over 7 months; 36% of successful red-team attackers (150 participants) bypassed all traps.
- **Relevance `[OA]`:** Validates proxy-injected HTML traps as a 0-FP signal that must be fused with other evidence.

### 17. Şahin, Hébert, & Cabrera Lozoya (2022) — *An Approach to Generate Realistic HTTP Parameters for Application Layer Deception*
- **Metadata `[VF]`:** Merve Şahin, Cédric Hébert, Rocio Cabrera Lozoya (2022). *ACNS 2022*. DOI: `10.1007/978-3-031-09234-3_17`.
- **Results `[AR]`:** App-corpus word embeddings generated honey parameters indistinguishable from real parameters in human surveys.
- **Limitations `[UI/OA]`:** Paywalled full text; OOV compound identifier issues.
- **Relevance `[OA]`:** Motivates domain-plausible, session-rotated trap names over static `honeypot` fields.

### 18. Ayzenshteyn, Weiss, & Mirsky (2025) — *Cloak, Honey, Trap: Proactive Defenses Against LLM Agents*
- **Metadata `[VF]`:** Daniel Ayzenshteyn, Roy Weiss, Yisroel Mirsky (2025). *USENIX Security '25*, pp. 8095–8114. [URL](https://www.usenix.org/conference/usenixsecurity25/presentation/ayzenshteyn)
- **Results `[AR]`:** CHeaT framework stopped autonomous LLM agents across 11/11 CTF machines using cloaking, honeytokens, and recursive/context traps.
- **Limitations `[OA]`:** Offensive counterattacks carry legal/ethical risks; stick to passive/tarpit traps.
- **Relevance `[OA]`:** Shows modern tarpit/decoy traps against AI agents.

### 19. OWASP Foundation — *OWASP Automated Threat Handbook (v1.2) & Bot Management Cheat Sheet*
- **Metadata `[VF]`:** Official OWASP Standards. [OAT](https://owasp.org/www-project-automated-threats-to-web-applications/) | [Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Bot_Management_and_Anti_Automation_Cheat_Sheet.html)
- **Content `[VF]`:** OAT-001–OAT-021 taxonomy; accessibility-safe trap attributes (`aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"`, off-screen CSS).
- **Relevance `[OA]`:** Mandatory accessibility/autofill safety rules for our honeypot engine.

---

## D. Middleware, Adaptive Control & Request-Level Detection

### 20. Arias-Cabarcos, Krupitzer, & Becker (2019) — *A Survey on Adaptive Authentication*
- **Metadata `[VF]`:** Patricia Arias-Cabarcos, Christian Krupitzer, Christian Becker (2019). *ACM Computing Surveys*, 52(4), 1–30. DOI: `10.1145/3336117`.
- **Architecture `[VF]`:** 4-layer separation: Sensor → Risk Engine → Orchestration → Enforcement.
- **Relevance `[OA]`:** Canonical architecture for our pluggable middleware.

### 21. Wiefling, Lo Iacono, & Dürmuth (2019) — *Is This Really You? An Empirical Study on Risk-Based Authentication Applied in the Wild*
- **Metadata `[VF]`:** Stephan Wiefling, Luigi Lo Iacono, Markus Dürmuth (2019). *IFIP SEC 2019*. DOI: `10.1007/978-3-030-22312-0_10`.
- **Results `[AR]`:** Validated RBA across 8 services and 780 users (1.8 yr); uncovered PII leakage in step-up UIs.
- **Relevance `[OA]`:** Validates graduated step-up and warns against PII leakage in challenges.

### 22. Luo et al. (2019) — *BotGraph: Web Bot Detection Based on Sitemap*
- **Metadata `[VF]`:** Yu Luo et al. (2019). *arXiv:1903.08074* (preprint). [URL](https://arxiv.org/abs/1903.08074)
- **Results `[AR]`:** ~95% precision/recall mapping HTTP sequences to sitemap graphs via CNN.
- **Limitations `[VF/OA]`:** Requires static XML sitemap; cold-start problem.
- **Relevance `[OA]`:** Shows why middleware must avoid static sitemap dependencies.

### 23. Rose et al. (2020) — *Zero Trust Architecture (NIST SP 800-207)*
- **Metadata `[VF]`:** Scott Rose, Oliver Borchert, Stu Mitchell, Sean Connelly (2020). *NIST SP 800-207*. DOI: `10.6028/NIST.SP.800-207`.
- **Architecture `[VF]`:** Decouples Policy Enforcement Point (PEP) from Policy Decision Point (PE + PA).
- **Relevance `[OA]`:** Maps reverse-proxy middleware to PEP and risk/mitigation logic to PE/PA.

### 24. Jarad & Bicakci (2026) — *When Handshakes Tell the Truth: Detecting Web Bad Bots via TLS Fingerprints*
- **Metadata `[VF]`:** G. Jarad, K. Bicakci (2026). *arXiv:2602.09606* (preprint). [URL](https://arxiv.org/abs/2602.09606)
- **Results `[AR]`:** CatBoost on 227,404 JA4DB records achieved 0.998 AUC, 98.63% accuracy.
- **Limitations `[OA]`:** Non-peer-reviewed; requires direct TLS termination; spoofable.
- **Relevance `[OA]`:** Optional proxy-edge signal only.

### 25. Brandner et al. (2026) — *Enforcing Application-Layer Policies in eBPF (Beeline)*
- **Metadata `[VF]`:** L. Brandner et al. (2026). *arXiv:2605.31084* (preprint). [URL](https://arxiv.org/abs/2605.31084)
- **Results `[AR]`:** 89% of L7 Envoy policies fit kernel eBPF fast path (up to 6x latency reduction).
- **Limitations `[OA]`:** Kernel eBPF is out-of-scope for undergraduate implementation; conceptual fast/slow path applies to userspace proxies.

---

## E. Privacy-Preserving Systems & Regulation

### 26. Krausová (2018) — *Online Behavior Recognition: Can We Consider It Biometric Data under GDPR?*
- **Metadata `[VF]`:** Alžběta Solarczyk Krausová (2018). *MUJLT*, 12(2). DOI: `10.5817/MUJLT2018-2-3`.
- **Findings `[VF]`:** Behavioural telemetry processed to uniquely identify a person triggers GDPR Art. 4(14) & Art. 9 special-category protections.
- **Relevance `[OA]`:** Mandates ephemeral human-vs-bot classification without persistent user templates.

### 27. Baig & Eskeland (2022) — *A Generic Privacy-Preserving Protocol For Keystroke Dynamics-Based Continuous Authentication*
- **Metadata `[VF]`:** Ahmed Fraz Baig, Sigurd Eskeland (2022). *SECRYPT 2022* / `arXiv:2209.06557`. DOI: `10.5220/0011141400003283`.
- **Results `[AR]`:** Homomorphic SMD preserves EER with 80–255 ms overhead.
- **Relevance `[OA]`:** Shows homomorphic crypto is overkill when edge aggregation avoids raw uploads.

### 28. Davidson, Iyengar, & Wood (2024) — *The Privacy Pass Architecture (RFC 9576)*
- **Metadata `[VF]`:** Alex Davidson, Jana Iyengar, Christopher A. Wood (2024). *IETF RFC 9576*. DOI: `10.17487/RFC9576`.
- **Architecture `[VF]`:** Blind-signed/VOPRF `PrivateToken` decoupling Attester, Issuer, and Origin.
- **Relevance `[OA]`:** Blueprint for unlinkable ephemeral session pass tokens.

### 29. Doty & Ritter (2025) — *Mitigating Browser Fingerprinting in Web Specifications*
- **Metadata `[VF]`:** Nick Doty, Tom Ritter (2025). *W3C Group Note*. [URL](https://www.w3.org/TR/fingerprinting-guidance/)
- **Content `[VF]`:** Prohibits high-entropy device/canvas/font/timer fingerprinting.
- **Relevance `[OA]`:** Hard design constraint for our client-side collector.

### 30. Martínez Llamas et al. (2025) — *Balancing Security and Privacy: Web Bot Detection, Privacy Challenges, and Regulatory Compliance under the GDPR and AI Act*
- **Metadata `[VF]`:** Javier Martínez Llamas, Koen Vranckaert, Davy Preuveneers, Wouter Joosen (2025). *Open Research Europe*. DOI: `10.12688/openreseurope.19347.1`.
- **Content `[VF]`:** Maps bot-detection telemetry/ML to GDPR Art. 5/6 and EU AI Act risk tiers; recommends PETs.
- **Limitations `[OA]`:** Post-publication peer review model; non-empirical.
- **Relevance `[OA]`:** Useful regulatory framing.
