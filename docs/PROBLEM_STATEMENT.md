# Problem Statement

Modern web applications face a three-way tension between **security against automated bots**, **human usability/accessibility**, and **user privacy**:

1. **Interactive CAPTCHAs Are Both Broken and User-Hostile:**
   - Off-the-shelf deep learning and optimization solvers bypass semantic image CAPTCHAs at 70–83% rates (Sivakorn et al., 2016) and unseen text CAPTCHAs at >20% on a single attempt (Ousat et al., 2024).
   - Meanwhile, legitimate humans spend 3.6s to >42s solving modern CAPTCHAs with 71–81% image-grid accuracy and measurable task abandonment (Searles et al., 2023), while audio fallbacks fail accessibility (Bursztein et al., 2010).

2. **Commercial Passive Bot Detectors Rely on Invasive, Brittle Fingerprinting:**
   - Commercial anti-bot services extensively probe browser DOM/hardware/canvas surfaces (Jonker et al., 2019), conflicting with W3C anti-fingerprinting standards (Doty & Ritter, 2025) and risking GDPR Art. 9 biometric/profiling exposure when raw behavioural streams are uploaded (Krausová, 2018; Khan et al., 2024).
   - Yet empirical audits show static browser fingerprinting is bypassed in up to 82% of tested sites using stealth or alternative automation setups (Vastel et al., 2020; Amin Azad et al., 2020).

3. **Single-Signal Defenses Have Structural Blind Spots:**
   - Proxy-injected honeypots achieved 0 observed false alarms in a 7-month 258-user study but suffered a ~36% bypass rate by skilled attackers (Han et al., 2017), and headless browsers can inspect computed CSS visibility to skip static hidden fields (OWASP).
   - Cursor-only behavioural scoring can be gamed by synthetic/RL trajectories (Akrout et al., 2019) and fails on keyboard-only or mobile users (Khan et al., 2024).
   - Existing adaptive multi-signal proposals either stream raw behavioural data to servers (Iliou et al., 2021) or have only been evaluated in simulated sandboxes (Indukuri et al., 2026).

**Core Problem:** Web applications lack a **reusable, privacy-by-design middleware layer** that fuses non-identifying, edge-aggregated interaction summaries with server-side request intelligence and accessibility-safe deception traps to apply calibrated, graduated bot mitigation without raw biometric collection or device fingerprinting.
