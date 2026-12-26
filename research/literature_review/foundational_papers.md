# Foundational Literature Review (2010–2019)

This document synthesizes the foundational peer-reviewed research establishing why traditional CAPTCHAs fail, how behavioural biometrics and web deception emerged, and how adaptive risk-based architectures are structured.

---

## 1. Failure of Traditional Interactive CAPTCHAs

- **Usability & Accessibility Failures:** Bursztein et al. (2010, *IEEE S&P*, `10.1109/SP.2010.31`) conducted a large-scale evaluation of 318,000+ human solving attempts across 21 schemes `[Author-reported]`. Audio CAPTCHAs exhibited severe accessibility failures (~28s average solve time vs. ~9.8s for text, with very low success rates), and non-native English speakers suffered lower accuracy `[Author-reported]`.
- **Deep Learning Solvers:** Sivakorn, Polakis, & Keromytis (2016, *IEEE EuroS&P*, `10.1109/EuroSP.2016.37`) demonstrated that semantic image-grid CAPTCHAs (reCAPTCHA v2, Facebook) could be bypassed by off-the-shelf CNNs paired with risk-engine probing, solving 70.78% of Google reCAPTCHA challenges (19s avg) and 83.5% of Facebook image challenges `[Author-reported]`.

## 2. Early Behavioural Biometrics & Passive Detection

- **Blog/Form Behavioural Biometrics:** Chu et al. (2013, *Computer Networks*, `10.1016/j.comnet.2012.10.005`) introduced webpage-embedded JavaScript logging of mouse and keystroke dynamics for blog comment forms, reporting >99% accuracy `[Author-reported]`. While valid as an early baseline, it pre-dates headless browsers (Puppeteer/Playwright) and LLM agents `[Own analysis]`.
- **Single-Modality Vulnerability:** Akrout et al. (2019, `arXiv:1903.01003`, non-peer-reviewed preprint) showed that passive scoring systems relying heavily on cursor trajectories (2019-era reCAPTCHA v3) could be gamed by Reinforcement Learning agents trained in a grid MDP (~96.7–97.4% success) `[Author-reported]`. Even as a dated snapshot, this illustrates why passive systems should fuse multiple independent signals rather than trusting cursor movement alone `[Own analysis]`.

## 3. Web Deception & Honeypot Foundations

- **Empirical Deception Evaluation:** Han, Kheir, & Balzarotti (2017, *ACM MTD '17*, `10.1145/3140549.3140555`) deployed a proxy/middleware HTML deception framework (hidden form fields, decoy links, honeytokens, honey parameters) for 7 months in production (258 regular users) and against 150 red-team attackers `[Verified]`. They observed **0 false positives** over 7 months, but **36% of successful attackers** bypassed all traps `[Author-reported]`. This proves deception is a near-zero-FP positive indicator that cannot stand alone `[Own analysis]`.

## 4. Browser Fingerprinting Surfaces & Adaptive Middleware

- **Fingerprint Surfaces:** Jonker, Krumnow, & Vlot (2019, *ESORICS*, `10.1007/978-3-030-29962-0_28`) reverse-engineered 14 bot frameworks and scanned the Alexa Top 1M, finding 12.8% (>127,700 sites) deployed client-side DOM/JS bot detection `[Author-reported]`.
- **Adaptive Risk-Based Architecture:** Arias-Cabarcos, Krupitzer, & Becker (2019, *ACM Computing Surveys*, `10.1145/3336117`) formalized the 4-layer adaptive authentication model (**Sensor → Risk Engine → Orchestrator → Enforcement**) `[Verified]`. Wiefling, Lo Iacono, & Dürmuth (2019, *IFIP SEC*, `10.1007/978-3-030-22312-0_10`) empirically audited 8 major services and 780 users, validating graduated step-up friction while warning that step-up UIs can accidentally leak user PII `[Verified]`.
- **Structural Session Graphs:** Luo et al. (2019, *BotGraph*, `arXiv:1903.08074`, preprint) mapped HTTP sessions onto site sitemaps for CNN classification (~95% precision/recall on 35-day production traces) `[Author-reported]`, though dependence on static XML sitemaps limits reusability for dynamic SPAs `[Own analysis]`.

## 5. Early Privacy & Legal Framing

- **GDPR Biometric Classification:** Krausová (2018, *MUJLT*, `10.5817/MUJLT2018-2-3`) analyzed when online behavioural telemetry (typing/mouse patterns) becomes **biometric data** under GDPR Art. 4(14) and **special category data** under Art. 9: whenever processed to uniquely identify a natural person or build a persistent biometric template `[Verified]`.
