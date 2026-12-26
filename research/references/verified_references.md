# Verified References (Ranked)

All 30 unique sources below (26 academic papers/preprints and 4 technical standards/guidelines) were independently verified against publisher records, DOI registries, or official standards bodies. Duplicates across research tracks (*Vastel et al., 2020* and *OWASP Automated Threat Handbook*) have been deduplicated.

---

## Tier 1: Primary Reference Papers & Standards (Core Foundation)

These sources directly ground our problem statement, multi-signal fusion, deception model, privacy architecture, and middleware pattern.

1. **Iliou, C., Kostoulas, T., Tsikrika, T., Katos, V., Vrochidis, S., & Kompatsiaris, I. (2021).** *Detection of Advanced Web Bots by Combining Web Logs with Mouse Behavioural Biometrics.* **ACM Digital Threats: Research and Practice (DTRAP)**, 2(3). DOI: `10.1145/3447815` | [Publisher](https://doi.org/10.1145/3447815) `[Verified]`
   - *Why primary:* Directly validates fusing server-side HTTP/log signals with client-side mouse behavioural biometrics against advanced bots.
2. **Han, X., Kheir, N., & Balzarotti, D. (2017).** *Evaluation of Deception-Based Web Attacks Detection.* **Proceedings of the 4th ACM Workshop on Moving Target Defense (MTD '17)**. DOI: `10.1145/3140549.3140555` | [Publisher](https://doi.org/10.1145/3140549.3140555) `[Verified]`
   - *Why primary:* Empirically proves proxy-injected HTML traps achieve 0% false positives over 7 months while quantifying a ~36% skilled-attacker bypass ceiling, proving deception must be fused with other signals.
3. **Acien, A., Morales, A., Fierrez, J., & Vera-Rodriguez, R. (2022).** *BeCAPTCHA-Mouse: Synthetic mouse trajectories and improved bot detection.* **Pattern Recognition** (Elsevier). DOI: `10.1016/j.patcog.2022.108643` | [Publisher](https://doi.org/10.1016/j.patcog.2022.108643) `[Verified]`
   - *Why primary:* Demonstrates ~93% passive bot-detection accuracy from a single mouse trajectory using compact kinematic/neuromotor features and provides a public benchmark (*BeCAPTCHA-Mouse*).
4. **Searles, A., Nakatsuka, Y., Ozturk, E., Paverd, A., Tsudik, G., & Enkoji, A. (2023).** *An Empirical Study & Evaluation of Modern CAPTCHAs.* **32nd USENIX Security Symposium (USENIX Security 23)**. DOI: `10.48550/arXiv.2307.12108` | [Publisher](https://www.usenix.org/conference/usenixsecurity23/presentation/searles) `[Verified]`
   - *Why primary:* Provides rigorous empirical evidence (1,400 users, 14,000 challenges) of modern interactive CAPTCHA friction, frustration, and task abandonment.
5. **Vastel, A., Rudametkin, W., Rouvoy, R., & Blanc, X. (2020).** *FP-Crawlers: Studying the Resilience of Browser Fingerprinting to Block Crawlers.* **NDSS Workshop on Measurements, Attacks, and Defenses for the Web (MADWeb 2020)**. DOI: `10.14722/madweb.2020.23010` | [Publisher](https://doi.org/10.14722/madweb.2020.23010) `[Verified]`
   - *Why primary:* Proves static browser fingerprinting is easily bypassed by stealth automation, justifying our pivot away from invasive device fingerprinting.
6. **Amin Azad, B., Starov, O., Laperdrix, P., & Nikiforakis, N. (2020).** *Web Runner 2049: Evaluating Third-Party Anti-bot Services.* **DIMVA 2020** (Springer LNCS). DOI: `10.1007/978-3-030-52683-2_7` | [Publisher](https://doi.org/10.1007/978-3-030-52683-2_7) `[Verified]`
   - *Why primary:* Shows commercial fingerprint-heavy anti-bot services are bypassed in up to 82% of tested sites, reinforcing non-fingerprinting multi-signal detection.
7. **Arias-Cabarcos, P., Krupitzer, C., & Becker, C. (2019).** *A Survey on Adaptive Authentication.* **ACM Computing Surveys**, 52(4), 1–30. DOI: `10.1145/3336117` | [Publisher](https://doi.org/10.1145/3336117) `[Verified]`
   - *Why primary:* Establishes the canonical 4-layer adaptive security architecture (Sensor → Risk Engine → Orchestrator → Enforcement).
8. **Davidson, A., Iyengar, J., & Wood, C. A. (2024).** *The Privacy Pass Architecture.* **IETF RFC 9576**. DOI: `10.17487/RFC9576` | [Standard](https://www.rfc-editor.org/info/rfc9576) `[Verified]`
   - *Why primary:* Defines unlinkable ephemeral pass tokens for human attestation without cross-session tracking.
9. **Doty, N., & Ritter, T. (2025).** *Mitigating Browser Fingerprinting in Web Specifications.* **W3C Group Note**. [Standard](https://www.w3.org/TR/fingerprinting-guidance/) `[Verified]`
   - *Why primary:* Sets hard privacy boundaries prohibiting canvas/WebGL/audio/font fingerprinting.
10. **Rose, S., Borchert, O., Mitchell, S., & Connelly, S. (2020).** *Zero Trust Architecture.* **NIST SP 800-207**. DOI: `10.6028/NIST.SP.800-207` | [Standard](https://doi.org/10.6028/NIST.SP.800-207) `[Verified]`
    - *Why primary:* Defines the Policy Enforcement Point (PEP) / Policy Decision Point (PDP) decoupling used for our reverse-proxy middleware.

---

## Tier 2: Supporting Reference Papers & Standards

11. **Bursztein, E., Bethard, S., Fabry, C., Mitchell, J. C., & Jurafsky, D. (2010).** *How Good are Humans at Solving CAPTCHAs? A Large Scale Evaluation.* **IEEE S&P 2010**. DOI: `10.1109/SP.2010.31` `[Verified]`
12. **Sivakorn, S., Polakis, I., & Keromytis, A. D. (2016).** *I am Robot: (Deep) Learning to Break Semantic Image CAPTCHAs.* **IEEE EuroS&P 2016**. DOI: `10.1109/EuroSP.2016.37` `[Verified]`
13. **Ousat, B., Schafir, E., Hoang, D. C., Tofighi, M. A., Nguyen, C. V., Arshad, S., Uluagac, A. S., & Kharraz, A. (2024).** *The Matter of CAPTCHAs: An Analysis of a Brittle Security Feature on the Modern Web.* **ACM WWW '24**. DOI: `10.1145/3589334.3645619` `[Verified]`
14. **Khan, S., Devlen, C., Manno, M., & Hou, D. (2024).** *Mouse Dynamics Behavioral Biometrics: A Survey.* **ACM Computing Surveys**, 56(6), Art. 154. DOI: `10.1145/3640311` `[Verified]`
15. **Şahin, M., Hébert, C., & Cabrera Lozoya, R. (2022).** *An Approach to Generate Realistic HTTP Parameters for Application Layer Deception.* **ACNS 2022** (Springer LNCS). DOI: `10.1007/978-3-031-09234-3_17` `[Verified]`
16. **Ayzenshteyn, D., Weiss, R., & Mirsky, Y. (2025).** *Cloak, Honey, Trap: Proactive Defenses Against LLM Agents.* **34th USENIX Security Symposium**, pp. 8095–8114. [Publisher](https://www.usenix.org/conference/usenixsecurity25/presentation/ayzenshteyn) `[Verified]`
17. **Wiefling, S., Lo Iacono, L., & Dürmuth, M. (2019).** *Is This Really You? An Empirical Study on Risk-Based Authentication Applied in the Wild.* **IFIP SEC 2019** (Springer). DOI: `10.1007/978-3-030-22312-0_10` `[Verified]`
18. **Krausová, A. S. (2018).** *Online Behavior Recognition: Can We Consider It Biometric Data under GDPR?* **Masaryk University Journal of Law and Technology**, 12(2). DOI: `10.5817/MUJLT2018-2-3` `[Verified]`
19. **Martínez Llamas, J., Vranckaert, K., Preuveneers, D., & Joosen, W. (2025).** *Balancing Security and Privacy: Web Bot Detection, Privacy Challenges, and Regulatory Compliance under the GDPR and AI Act.* **Open Research Europe**. DOI: `10.12688/openreseurope.19347.1` `[Verified]` *(Note: post-publication peer review model; non-empirical regulatory framing).*
20. **Niu, H., Zhou, Y., Chen, J., & Cai, Z. (2024).** *Performance evaluation of lightweight network-based bot detection using mouse movements.* **Engineering Applications of Artificial Intelligence**, 135. DOI: `10.1016/j.engappai.2024.108801` `[Verified]` *(Note: exact numerical metrics paywalled).*
21. **OWASP Foundation (2018–Present).** *OWASP Automated Threat Handbook - Web Applications (v1.2)* & *Bot Management and Anti-Automation Cheat Sheet*. [Standard](https://owasp.org/www-project-automated-threats-to-web-applications/) `[Verified]`

---

## Tier 3: Related / Contextual / Caveated Sources

22. **Indukuri, M., Naseerkhan, E., Rose, J., Tran, M., & Park, Y. (2026).** *Designing CAPTCHA Systems with Reinforcement Learning for Adaptive Defense.* **Electronics** (MDPI), 15(11), Art. 2363. DOI: `10.3390/electronics15112363` `[Verified]` *(Caveat: MDPI venue; 1.000 ROC-AUC on simulated sandbox only).*
23. **Chu, Z., Gianvecchio, S., Koehl, A., Wang, H., & Jajodia, S. (2013).** *Blog or Block: Detecting Blog Bots Through Behavioral Biometrics.* **Computer Networks** (Elsevier), 57(3), 634–646. DOI: `10.1016/j.comnet.2012.10.005` `[Verified]` *(Dated 2013 baseline).*
24. **Jonker, H., Krumnow, B., & Vlot, G. (2019).** *Fingerprint Surface-based Detection of Web Bot Detectors.* **ESORICS 2019** (Springer LNCS). DOI: `10.1007/978-3-030-29962-0_28` `[Verified]`
25. **Baig, A. F., & Eskeland, S. (2022).** *A Generic Privacy-Preserving Protocol For Keystroke Dynamics-Based Continuous Authentication.* **SECRYPT 2022** / arXiv:2209.06557. DOI: `10.5220/0011141400003283` `[Verified]` *(Homomorphic encryption overkill for unauthenticated passive CAPTCHA).*
26. **Akrout, I., Feriani, A., & Akrout, M. (2019).** *Hacking Google reCAPTCHA v3 using Reinforcement Learning.* **arXiv preprint** `arXiv:1903.01003` `[Verified]` *(Non-peer-reviewed 2019 snapshot).*
27. **Luo, Y., She, G., Cheng, P., & Xiong, Y. (2019).** *BotGraph: Web Bot Detection Based on Sitemap.* **arXiv preprint** `arXiv:1903.08074` `[Verified]` *(Non-peer-reviewed; static sitemap assumption).*
28. **Jarad, G., & Bicakci, K. (2026).** *When Handshakes Tell the Truth: Detecting Web Bad Bots via TLS Fingerprints.* **arXiv preprint** `arXiv:2602.09606` `[Verified]` *(Non-peer-reviewed; optional proxy-edge signal only).*
29. **Brandner, L., Mishra, A., Miano, S., Panda, A., Antichi, G., & Vanbever, L. (2026).** *Enforcing Application-Layer Policies in eBPF (Beeline).* **arXiv preprint** `arXiv:2605.31084` `[Verified]` *(Non-peer-reviewed; kernel eBPF out of undergraduate implementation scope, conceptual fast/slow path only).*
30. **Gundelach, R., Mühlhauser, M., & Herrmann, D. (2026).** *Detecting Bot Detection: Prevalence, Techniques, and Implications for Web Measurement Research.* **ARES 2026** / `arXiv:2606.14525`. DOI: `10.1007/978-3-032-36874-4_14` `[Verified]` *(Secondary measurement context).*
