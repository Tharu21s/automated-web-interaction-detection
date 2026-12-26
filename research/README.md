# Phase 0 Research Foundation: Privacy-Aware Adaptive Passive CAPTCHA Middleware

**Project Domain:** Cybersecurity | Web Security | Bot Detection | Behavioural Analysis | Honeypot-Based Detection | Privacy-Preserving Systems  
**Phase:** Phase 0 — Research & Scientific Foundation (Pre-Implementation)  
**Status:** Drafted for Principal Investigator / Supervisor Review

---

## Epistemic Labeling Convention

Every claim across this research repository is explicitly tagged to separate verified evidence from synthesis and unaccessed details:

- **`[Verified]`** — Directly observed in publisher metadata, DOIs, open-access proceedings, standards, or abstracts retrieved during Phase 0.
- **`[Author-reported]`** — Experimental metrics, dataset counts, or performance claims reported by the original authors in accessible abstracts or preprints.
- **`[Own analysis]`** — Our team's synthesis, architectural mapping, limitations critique, and feasibility assessment.
- **`[Unverified/Paywalled]`** — Details behind publisher paywalls (e.g., internal hyperparameters, exact dataset splits, or full-text proofs) that could not be independently inspected.

---

## Repository Structure

### `research/` — Peer-Reviewed Evidence & Gap Analysis
- [`literature_review/foundational_papers.md`](literature_review/foundational_papers.md) — Foundational studies on CAPTCHA usability/security, web deception, adaptive authentication, and early behavioural biometrics.
- [`literature_review/recent_papers.md`](literature_review/recent_papers.md) — Recent (2020–2026) studies on passive/RL CAPTCHAs, lightweight mouse dynamics, LLM-agent traps, TLS fingerprinting, and privacy-preserving protocols.
- [`literature_review/literature_comparison.md`](literature_review/literature_comparison.md) — Consolidated comparison matrix across detection methodology, signals, ML, privacy, middleware integration, datasets, metrics, and limitations.
- [`paper_analysis/individual_paper_reviews.md`](paper_analysis/individual_paper_reviews.md) — Structured 17-field reviews for all 30 verified sources (26 papers/preprints + 4 standards/notes).
- [`research_gap/existing_limitations.md`](research_gap/existing_limitations.md) — What is already solved, what remains unsolved, and saturated directions.
- [`research_gap/candidate_research_gaps.md`](research_gap/candidate_research_gaps.md) — Evaluation and ranking of the 7 candidate research directions.
- [`research_gap/novelty_assessment.md`](research_gap/novelty_assessment.md) — Adversarial audit of novelty claims and the defensible undergraduate research niche.
- [`privacy/privacy_requirements.md`](privacy/privacy_requirements.md) — GDPR, EU AI Act, W3C Fingerprinting Guidance, and RFC 9576-aligned privacy-by-design requirements.
- [`references/verified_references.md`](references/verified_references.md) — Ranked bibliography (Primary, Supporting, Secondary/Contextual) with verified DOIs and URLs.

### `docs/` — Project Definition & Preliminary Design (Pending Approval)
- [`../docs/PROJECT_OVERVIEW.md`](../docs/PROJECT_OVERVIEW.md) — Scope, motivation, and Phase 0 boundaries.
- [`../docs/PROBLEM_STATEMENT.md`](../docs/PROBLEM_STATEMENT.md) — Grounded problem formulation.
- [`../docs/RESEARCH_OBJECTIVES.md`](../docs/RESEARCH_OBJECTIVES.md) — Refined research objectives and evaluation criteria.
- [`../docs/PROPOSED_CONTRIBUTIONS.md`](../docs/PROPOSED_CONTRIBUTIONS.md) — Defensible contributions and experimental validation plan.
- [`../docs/PRELIMINARY_ARCHITECTURE.md`](../docs/PRELIMINARY_ARCHITECTURE.md) — Candidate 4-layer middleware architecture (not finalized).
- [`../docs/TECHNOLOGY_EVALUATION.md`](../docs/TECHNOLOGY_EVALUATION.md) — Comparative evaluation of candidate technologies and models (no premature lock-in).
- [`../docs/MASTER_SPECIFICATION_DRAFT.md`](../docs/MASTER_SPECIFICATION_DRAFT.md) — Consolidated Phase 0 specification draft and open questions for approval.
