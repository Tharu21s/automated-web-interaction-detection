# Existing Limitations & Saturated Directions

Based on our verified literature review (30 sources) and adversarial audit, this document summarizes what prior work has already solved, where current approaches fail, and which research directions are saturated.

---

## 1. What Existing Systems Have Already Solved

1. **Automated Defeat of Visual/Text/Audio CAPTCHAs:** Deep learning and VLM solvers routinely defeat distorted text and semantic image-grid puzzles (Sivakorn et al., 2016; Ousat et al., 2024), while human users suffer 3.6–42s+ delays and task abandonment (Bursztein et al., 2010; Searles et al., 2023).
2. **Proxy-Level HTML Trap Injection:** Injecting hidden form fields and decoy links at a reverse-proxy/middleware layer without modifying backend application code is proven to achieve ~0% false positives among normal GUI users (Han et al., 2017).
3. **Domain-Plausible Honeytokens & Accessibility Safety:** Using domain-specific parameter names (Şahin et al., 2022) and `aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"` (OWASP) prevents screen-reader and browser-autofill collisions.
4. **Server-Log + Mouse Biometrics Fusion:** Combining server-side HTTP logs with client-side mouse behavioural features is already demonstrated in peer-reviewed work (Iliou et al., 2021).
5. **Decoupled Adaptive Enforcement & Unlinkable Tokens:** NIST SP 800-207 (PEP/PDP/PA), Arias-Cabarcos et al. (2019), and IETF RFC 9576 (Privacy Pass) establish the architectural patterns for graduated step-up and unlinkable attestation tokens.

---

## 2. What Remains Insufficiently Addressed

1. **Privacy-Preserving Multi-Signal Middleware:**
   - Academic behavioural bot detectors (Chu et al., 2013; Iliou et al., 2021; Acien et al., 2022) assume raw pointer/keystroke telemetry is streamed to the server.
   - Krausová (2018) and Khan et al. (2024) show raw behavioural trajectories risk GDPR Art. 9 biometric classification and cognitive/identity profiling.
   - W3C Fingerprinting Guidance (2025) and Vastel et al. (2020) / Amin Azad et al. (2020) show invasive device fingerprinting is both privacy-hostile and bypassable (up to 82%).
   - **Gap:** Practical, lightweight **in-browser coarse feature aggregation** fused with server-side request/honeypot signals—eliminating raw trajectory uploads and device fingerprinting—lacks rigorous empirical benchmarking in reusable middleware.

2. **Real-World Validation of Honeypot + Behavioural + Adaptive Step-Up Fusion:**
   - Han et al. (2017) proved honeypots alone suffer a ~36% bypass rate by skilled attackers, and headless Playwright/Puppeteer bots inspect `getComputedStyle` to skip static hidden fields.
   - Indukuri et al. (2026) proposed POMDP switching between observation, honeypots, and CAPTCHAs, but evaluated *only* in a simulated sandbox (reporting 1.000 ROC-AUC).
   - **Gap:** Empirical evaluation against real human users (including keyboard/trackpad diversity) and modern stealth headless browsers (Playwright/Puppeteer) in a real reverse-proxy middleware.

3. **False-Positive Mitigation Across Input Modalities & Hardware Drift:**
   - Mouse-only detectors fail on keyboard-only navigation, assistive technologies, and mobile touch, and suffer drift across mouse vs. trackpad/DPI (Khan et al., 2024).
   - **Gap:** Graceful risk calibration when pointer telemetry is absent or noisy, using request cadence, honeypot non-triggering, and low-friction step-up instead of hard blocking.

---

## 3. Saturated Directions (Explicitly Avoided)

- **New visual/text CAPTCHA puzzles or CNN/ViT CAPTCHA solvers.**
- **Standalone browser-fingerprinting scripts** (canvas/WebGL/audio/font enumeration).
- **Standalone static `display:none` form honeypots** without rendering-aware bot evaluation.
- **Heavy cryptographic protocols (e.g., homomorphic encryption)** for unauthenticated anonymous bot checks.
- **Kernel-space eBPF L7 proxies** (excessive engineering complexity for an undergraduate team without adding bot-detection novelty).
