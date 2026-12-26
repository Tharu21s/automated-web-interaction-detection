# Measurement-Only Pilot Report: Accessibility-Stratified Analysis of `Reduced-A11y-CUA`

**Research Question:** *"How does accessibility-mediated interaction affect the availability and statistical characteristics of browser-level behavioural signals used in passive web-bot detection?"*  
**Dataset:** `berkeley-hci/Reduced-A11y-CUA` (Commit SHA: `26ee1103f74436cb7051543ba65d0c57902c0eb6`)  
**Scope:** Strictly measurement-only offline pilot under `experiments/a11y_cua_pilot/`. Zero production code (`pdp/`, `nginx/`, `ssr_app/`, `docker-compose.yml`), schemas, weights, or thresholds were modified.

---

## 1. Methodology & Reproducibility
- **Dependencies:** Python 3.12, `scipy`, `huggingface_hub` (for dataset retrieval).
- **Execution:**
  ```powershell
  python -m pytest -v experiments/a11y_cua_pilot/test_pilot.py
  python experiments/a11y_cua_pilot/run_pilot.py
  ```
- **Unit of Analysis:** Participant-level summaries ($N_{\text{BLVU}} = 8$ vs. $N_{\text{SU}} = 8$) are the primary independent units. Raw `participant × task` (`participant_task_metrics.csv`) and `task_summary.csv` are retained separately without treating repeated tasks/tabs as independent participants.
- **Statistical Methods:** Two-sided Mann-Whitney $U$, Cliff's $\delta$, Holm-Bonferroni correction across the 10-metric primary family, and a deterministic (`seed=42`, $B=2000$) stratified participant-clustered bootstrap computing 95% CIs for the **difference in participant-level medians** ($\text{median}(\text{BLVU}) - \text{median}(\text{SU})$).

---

## 2. Dataset Filtering & Coverage
- **Participants:** `BLVU1`–`BLVU8` ($n=8$) and `SU1`–`SU8` ($n=8$).
- **Executable Evidence Clarification:** Screen-reader executable evidence (`jfw.exe`/`nvda.exe`) appears in `metadata_*.json -> session.applications` for `BLVU1`, `BLVU2`, `BLVU6`, and `BLVU7` within the 17 comparable web tasks. `BLVU8` exhibits `jfw.exe` only in non-comparable tasks, so `participant_summary.csv` records `none_recorded` for `BLVU8` (as well as `BLVU3`–`BLVU5`) within the comparable web-task subset. Group membership (`BLVU`) is kept strictly separate from executable evidence.
- **Comparable Web Tasks (17 tasks):** Tasks `1–11`, `40`, `44`, `45`, `57`, `58`, `59` (all with $\ge 6/8$ participants having `web_logs/web_tab*[0-9].json` in both groups).
- **Task Coverage:** `BLVU4` completed `11/17` comparable tasks with valid web logs (`BLVU1,3,5`: `16/17`; `BLVU2,6,7,8`: `17/17`; `SU1,2`: `16/17`; `SU3–8`: `17/17`).
- **Complete-Case Intersection:** **9 tasks** (`[1, 3, 4, 5, 6, 7, 9, 10, 11]`) were completed with valid web logs by all 16 participants.

---

## 3. Data Quality Findings (`data_quality_summary.json`)

| Metric | `BLVU` | `SU` |
|---|---:|---:|
| `web_tab*.json` files inspected (corrupt) | 512 (0) | 531 (0) |
| Empty `interactions` tabs / Zero-or-invalid span tabs | 9 / 111 | 10 / 106 |
| Valid DOM events | 12,278 | 9,310 |
| Valid timestamps / Invalid timestamps | 12,278 / 0 | 9,310 / 0 |
| Duplicate timestamps ($\Delta t = 0\text{ ms}$) | 91 | 42 |
| Non-monotonic timestamps (out-of-order raw log) | 1,011 | 725 |

---

## 4. Primary Exploratory Results — 17 Comparable Tasks ($N_{\text{BLVU}} = 8$ vs. $N_{\text{SU}} = 8$)

| Metric | BLVU Median | SU Median | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{holm}}$ | 95% Clustered Boot CI ($\Delta_{\text{med}}$) |
|---|---:|---:|---:|---:|---:|---|
| `mouse_click_prop` | **0.000** | **0.910** | **-1.000** | 0.00039 | **0.00387** | `[-1.0, -1.0]` |
| `keyboard_prop` | **0.818** | **0.500** | **+0.906** | 0.00270 | **0.02162** | `[0.0, 1.0]` |
| `scroll_prop` | 0.636 | 0.618 | +0.125 | 0.71074 | 1.00000 | `[0.0, 1.0]` |
| `focus_blur_prop` | 0.923 | 0.939 | -0.094 | 0.78586 | 1.00000 | `[0.0, 0.0]` |
| `median_web_evt_count` | 43.000 | 63.000 | -0.172 | 0.59789 | 1.00000 | `[-49.5, 29.0]` |
| `median_focus_blur_count` | 11.000 | 7.000 | +0.453 | 0.14060 | 0.70302 | `[-3.0, 13.5]` |
| `median_iki_ms` | **685.375** | **200.500** | **+0.938** | 0.00062 | **0.00559** | `[130.5, 975.25]` |
| `median_pause_ratio_200` | 0.536 | 0.448 | +0.500 | 0.10490 | 0.62937 | `[-0.0119, 0.2079]` |
| `median_scroll_rate_hz` | 0.005 | 0.019 | -0.250 | 0.40016 | 1.00000 | `[-0.1223, 0.0255]` |
| `median_focus_blur_rate_hz` | **0.245** | **0.570** | **-0.781** | 0.00699 | **0.04895** | `[-0.6652, -0.0712]` |

> **DOM Recording Scope Note:** `mouse_click_prop = 0.000` reflects the absence of recorded DOM `mouse_click` events inside `web_tab*.json` logs; it does **not** establish complete physical mouse non-use outside instrumented webpage DOMs (e.g., browser chrome or OS-level interactions).

---

## 5. Nine-Task Complete-Case Sensitivity Analysis (`[1, 3, 4, 5, 6, 7, 9, 10, 11]`)

To check whether uneven task completion (`BLVU4` = `11/17`) drives the primary findings, we evaluated the 5 core metrics on the exact 9-task complete-case intersection across all 16 participants, with separate 5-metric Holm-Bonferroni correction (`p_holm_5`):

| Metric | BLVU (9-Task Med) | SU (9-Task Med) | Mann-Whitney $U$ | Cliff's $\delta$ | $p_{\text{raw}}$ | $p_{\text{holm\_5}}$ |
|---|---:|---:|---:|---:|---:|---:|
| `mouse_click_prop` | **0.000** | **0.944** | 0.0 | **-1.000** | 0.00035 | **0.00175** |
| `median_iki_ms` | **929.250** | **209.875** | 59.0 | **+0.844** | 0.00295 | **0.01181** |
| `keyboard_prop` | **0.778** | **0.556** | 59.0 | **+0.844** | 0.00353 | **0.01181** |
| `median_focus_blur_rate_hz` | **0.193** | **0.477** | 7.0 | **-0.781** | 0.00699 | **0.01399** |
| `median_pause_ratio_200` | 0.536 | 0.488 | 45.5 | +0.422 | 0.17059 | 0.17059 |

- **Task-Selection Sensitivity:** While `median_iki_ms` magnitude shifts with task selection (`685.375 ms` vs. `200.500 ms` [~3.4x] on 17 tasks vs. `929.250 ms` vs. `209.875 ms` [~4.4x] on 9 tasks), all four Holm-significant directional differences remain consistent.

---

## 6. Key Limitations
1. **Small Sample Size ($N=8$ per group):** Exploratory statistical power only; non-significant results (e.g., `pause_ratio_200`, `web_evt_count`) do not imply equivalence.
2. **Missing Modalities in `web_tab` Logs:** `0` DOM `mouse_move` events and `0` `key_release` events in both groups.
3. **Uneven Task Coverage:** `BLVU4` has `11/17` comparable tasks vs. `16–17/17` for others; `9` tasks form the complete-case intersection.
4. **No Bot-Detection Claims:** Dataset contains no HTTP logs, `User-Agent`s, or honeypot traps.

---

## 7. Conclusion & Continuation Recommendation
This pilot establishes cohort differences in recorded browser interaction signals (`mouse_click_prop`, `keyboard_prop`, `median_iki_ms`, `median_focus_blur_rate_hz` under both 17-task and 9-task Holm-corrected analyses). **It does not establish detector false-positive rates, causal effects of accessibility, or production detector performance.**

**Recommendation:** **Continue** to Milestone 3 (NGINX `auth_request`, accessible micro-challenge, scoped `sub_filter` collector/honeypots) and subsequent live/volunteer evaluations, carrying forward the empirically grounded requirement to avoid penalizing absent DOM pointer/click events or slower inter-keystroke intervals.
