"""Measurement-only Accessibility-Stratified Pilot on Reduced-A11y-CUA.

Strictly isolated under experiments/a11y_cua_pilot/. Does not touch production
middleware, schemas, weights, or thresholds.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics
from collections import defaultdict
from pathlib import Path
from typing import Any

from scipy.stats import mannwhitneyu

DATASET_REPO = "berkeley-hci/Reduced-A11y-CUA"
DATASET_REVISION = "26ee1103f74436cb7051543ba65d0c57902c0eb6"
DEFAULT_DATA_DIR = Path(
    r"C:\Users\Tharun\.gemini\antigravity\brain\ff209e7e-6843-44f9-93ca-ef8231232f0b\scratch\a11y_cua_audit"
)
OUT_DIR = Path(__file__).resolve().parent

COMPARABLE_TASKS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 40, 44, 45, 57, 58, 59]
GROUPS = ("BLVU", "SU")
PARTICIPANTS = {
    "BLVU": [f"BLVU{i}" for i in range(1, 9)],
    "SU": [f"SU{i}" for i in range(1, 9)],
}


def is_valid_timestamp(ts: Any) -> bool:
    """Validate finite numeric positive timestamp, explicitly rejecting booleans."""
    if isinstance(ts, bool):
        return False
    if not isinstance(ts, (int, float)):
        return False
    return math.isfinite(ts) and ts > 0


def analyze_tab(tab_data: dict[str, Any]) -> dict[str, Any]:
    """Extract event counts, timestamp quality, and tab-scoped rates from one web_tab."""
    interactions = tab_data.get("interactions") or []
    valid_dom_events = 0
    invalid_ts_events = 0
    valid_ts_records: list[tuple[int, float, str]] = []

    has_mouse_click = False
    has_keyboard = False
    has_scroll = False
    has_focus_blur = False

    scroll_count = 0
    focus_blur_count = 0

    for idx, ev in enumerate(interactions):
        if not isinstance(ev, dict):
            continue
        etype = ev.get("type")
        if not isinstance(etype, str) or not etype.strip():
            continue
        valid_dom_events += 1
        el = etype.lower()

        if "click" in el or "mouse_down" in el or "mouse_up" in el:
            has_mouse_click = True
        if el in {"key_press", "input"} or "key" in el:
            has_keyboard = True
        if "scroll" in el or "wheel" in el:
            has_scroll = True
            scroll_count += 1
        if el in {"focus", "blur"}:
            has_focus_blur = True
            focus_blur_count += 1

        ts = ev.get("timestamp")
        if is_valid_timestamp(ts):
            valid_ts_records.append((idx, float(ts), el))
        else:
            invalid_ts_events += 1

    # Count non-monotonicity in raw recorded order
    non_monotonic_ts = 0
    for i in range(1, len(valid_ts_records)):
        if valid_ts_records[i][1] < valid_ts_records[i - 1][1]:
            non_monotonic_ts += 1

    # Sort chronologically within this tab only (never across tabs)
    sorted_ts = sorted(valid_ts_records, key=lambda x: (x[1], x[0]))

    duplicate_ts = 0
    intervals_ms: list[float] = []
    for i in range(1, len(sorted_ts)):
        dt = sorted_ts[i][1] - sorted_ts[i - 1][1]
        if dt == 0.0:
            duplicate_ts += 1
        intervals_ms.append(dt)

    # Inter-key_press intervals within this tab
    key_ts = [t for _, t, el in sorted_ts if el == "key_press"]
    iki_ms = [key_ts[i] - key_ts[i - 1] for i in range(1, len(key_ts))]

    # Tab-scoped span and rates (exclude zero/invalid spans from rate denominators)
    tab_span_s: float | None = None
    scroll_rate_hz: float | None = None
    focus_blur_rate_hz: float | None = None
    zero_or_invalid_span = False

    if len(sorted_ts) >= 2:
        span_ms = sorted_ts[-1][1] - sorted_ts[0][1]
        if span_ms > 0.0:
            tab_span_s = span_ms / 1000.0
            scroll_rate_hz = scroll_count / tab_span_s
            focus_blur_rate_hz = focus_blur_count / tab_span_s
        else:
            zero_or_invalid_span = True
    elif valid_dom_events > 0:
        zero_or_invalid_span = True

    pause_ratio_200 = (
        sum(1 for dt in intervals_ms if dt > 200.0) / len(intervals_ms)
        if intervals_ms
        else None
    )
    pause_ratio_500 = (
        sum(1 for dt in intervals_ms if dt > 500.0) / len(intervals_ms)
        if intervals_ms
        else None
    )
    pause_ratio_1000 = (
        sum(1 for dt in intervals_ms if dt > 1000.0) / len(intervals_ms)
        if intervals_ms
        else None
    )

    return {
        "valid_dom_events": valid_dom_events,
        "valid_ts_events": len(valid_ts_records),
        "invalid_ts_events": invalid_ts_events,
        "duplicate_ts": duplicate_ts,
        "non_monotonic_ts": non_monotonic_ts,
        "zero_or_invalid_span": zero_or_invalid_span,
        "has_mouse_click": has_mouse_click,
        "has_keyboard": has_keyboard,
        "has_scroll": has_scroll,
        "has_focus_blur": has_focus_blur,
        "scroll_count": scroll_count,
        "focus_blur_count": focus_blur_count,
        "tab_span_s": tab_span_s,
        "scroll_rate_hz": scroll_rate_hz,
        "focus_blur_rate_hz": focus_blur_rate_hz,
        "iki_ms": iki_ms,
        "pause_ratio_200": pause_ratio_200,
        "pause_ratio_500": pause_ratio_500,
        "pause_ratio_1000": pause_ratio_1000,
    }


def cliffs_delta(x: list[float], y: list[float]) -> float:
    """Compute non-parametric Cliff's delta effect size (x vs y)."""
    if not x or not y:
        return 0.0
    gt = sum(1 for xi in x for yj in y if xi > yj)
    lt = sum(1 for xi in x for yj in y if xi < yj)
    return (gt - lt) / (len(x) * len(y))


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Return Holm-Bonferroni adjusted p-values preserving original order."""
    m = len(p_values)
    indexed = sorted(enumerate(p_values), key=lambda t: t[1])
    adjusted = [0.0] * m
    running_max = 0.0
    for rank, (orig_idx, p) in enumerate(indexed):
        val = min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adjusted[orig_idx] = running_max
    return adjusted


def stratified_participant_bootstrap_median_diff(
    blvu_task_rows: dict[str, list[dict[str, Any]]],
    su_task_rows: dict[str, list[dict[str, Any]]],
    metric: str,
    n_boot: int = 2000,
    seed: int = 42,
) -> dict[str, Any]:
    """Resample participants independently within BLVU and SU, preserving each
    selected participant's task-level observations, and compute the 95% CI for
    the difference in participant-level medians: median(BLVU) - median(SU).
    """
    rng = random.Random(seed)
    blvu_pids = sorted(blvu_task_rows.keys())
    su_pids = sorted(su_task_rows.keys())

    def _p_median(rows: list[dict[str, Any]]) -> float | None:
        vals = [r[metric] for r in rows if r[metric] is not None]
        return statistics.median(vals) if vals else None

    obs_b = [v for pid in blvu_pids if (v := _p_median(blvu_task_rows[pid])) is not None]
    obs_s = [v for pid in su_pids if (v := _p_median(su_task_rows[pid])) is not None]
    if not obs_b or not obs_s:
        return {"diff_medians": None, "ci_low": None, "ci_high": None}

    obs_diff = statistics.median(obs_b) - statistics.median(obs_s)
    boot_diffs: list[float] = []
    for _ in range(n_boot):
        b_sample = [rng.choice(blvu_pids) for _ in blvu_pids]
        s_sample = [rng.choice(su_pids) for _ in su_pids]
        b_vals = [v for pid in b_sample if (v := _p_median(blvu_task_rows[pid])) is not None]
        s_vals = [v for pid in s_sample if (v := _p_median(su_task_rows[pid])) is not None]
        if b_vals and s_vals:
            boot_diffs.append(statistics.median(b_vals) - statistics.median(s_vals))

    boot_diffs.sort()
    lo_idx = max(0, int(0.025 * len(boot_diffs)))
    hi_idx = min(len(boot_diffs) - 1, int(0.975 * len(boot_diffs)))
    return {
        "diff_medians": round(obs_diff, 4),
        "ci_low": round(boot_diffs[lo_idx], 4),
        "ci_high": round(boot_diffs[hi_idx], 4),
    }


def _safe_median(vals: list[float]) -> float | None:
    return round(statistics.median(vals), 4) if vals else None


def run_pilot(data_dir: Path, out_dir: Path) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    quality = {
        "dataset_repo": DATASET_REPO,
        "dataset_revision": DATASET_REVISION,
        "comparable_tasks": COMPARABLE_TASKS,
        "groups": {
            grp: {
                "valid_dom_events": 0,
                "valid_ts_events": 0,
                "invalid_ts_events": 0,
                "duplicate_ts": 0,
                "non_monotonic_ts": 0,
                "web_tab_files": 0,
                "empty_interaction_tabs": 0,
                "zero_or_invalid_span_tabs": 0,
                "corrupt_tabs": 0,
            }
            for grp in GROUPS
        },
    }

    pt_rows: list[dict[str, Any]] = []
    by_participant: dict[str, list[dict[str, Any]]] = defaultdict(list)
    by_task: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    at_evidence: dict[str, set[str]] = defaultdict(set)

    for grp in GROUPS:
        for pid in PARTICIPANTS[grp]:
            for tid in COMPARABLE_TASKS:
                t_dir = data_dir / grp / pid / str(tid)
                m_file = t_dir / f"metadata_{tid}.json"
                if m_file.exists():
                    m = json.loads(m_file.read_text(encoding="utf-8"))
                    for app_info in m.get("session", {}).get("applications", []):
                        an = (app_info.get("app") or "").lower()
                        if an in {"jfw.exe", "nvda.exe"}:
                            at_evidence[pid].add(an)

                tabs_dir = t_dir / "web_logs"
                tab_files = sorted(tabs_dir.glob("web_tab*[0-9].json")) if tabs_dir.exists() else []
                if not tab_files:
                    continue

                tab_results: list[dict[str, Any]] = []
                for tf in tab_files:
                    quality["groups"][grp]["web_tab_files"] += 1
                    try:
                        td = json.loads(tf.read_text(encoding="utf-8"))
                    except Exception:
                        quality["groups"][grp]["corrupt_tabs"] += 1
                        continue
                    tr = analyze_tab(td)
                    if tr["valid_dom_events"] == 0:
                        quality["groups"][grp]["empty_interaction_tabs"] += 1
                    if tr["zero_or_invalid_span"]:
                        quality["groups"][grp]["zero_or_invalid_span_tabs"] += 1
                    quality["groups"][grp]["valid_dom_events"] += tr["valid_dom_events"]
                    quality["groups"][grp]["valid_ts_events"] += tr["valid_ts_events"]
                    quality["groups"][grp]["invalid_ts_events"] += tr["invalid_ts_events"]
                    quality["groups"][grp]["duplicate_ts"] += tr["duplicate_ts"]
                    quality["groups"][grp]["non_monotonic_ts"] += tr["non_monotonic_ts"]
                    tab_results.append(tr)

                if not tab_results:
                    continue

                total_dom = sum(r["valid_dom_events"] for r in tab_results)
                if total_dom == 0:
                    continue

                all_iki = [x for r in tab_results for x in r["iki_ms"]]
                scroll_rates = [r["scroll_rate_hz"] for r in tab_results if r["scroll_rate_hz"] is not None]
                fb_rates = [r["focus_blur_rate_hz"] for r in tab_results if r["focus_blur_rate_hz"] is not None]
                p200 = [r["pause_ratio_200"] for r in tab_results if r["pause_ratio_200"] is not None]
                p500 = [r["pause_ratio_500"] for r in tab_results if r["pause_ratio_500"] is not None]
                p1000 = [r["pause_ratio_1000"] for r in tab_results if r["pause_ratio_1000"] is not None]

                row = {
                    "group": grp,
                    "participant_id": pid,
                    "task_id": tid,
                    "tab_count": len(tab_results),
                    "valid_dom_events": total_dom,
                    "valid_ts_events": sum(r["valid_ts_events"] for r in tab_results),
                    "has_mouse_click": int(any(r["has_mouse_click"] for r in tab_results)),
                    "has_keyboard": int(any(r["has_keyboard"] for r in tab_results)),
                    "has_scroll": int(any(r["has_scroll"] for r in tab_results)),
                    "has_focus_blur": int(any(r["has_focus_blur"] for r in tab_results)),
                    "scroll_count": sum(r["scroll_count"] for r in tab_results),
                    "focus_blur_count": sum(r["focus_blur_count"] for r in tab_results),
                    "iki_median_ms": _safe_median(all_iki),
                    "pause_ratio_200": _safe_median(p200),
                    "pause_ratio_500": _safe_median(p500),
                    "pause_ratio_1000": _safe_median(p1000),
                    "scroll_rate_hz": _safe_median(scroll_rates),
                    "focus_blur_rate_hz": _safe_median(fb_rates),
                }
                pt_rows.append(row)
                by_participant[pid].append(row)
                by_task[(grp, tid)].append(row)

    # Write participant_task_metrics.csv
    if pt_rows:
        with (out_dir / "participant_task_metrics.csv").open("w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(pt_rows[0].keys()))
            writer.writeheader()
            writer.writerows(pt_rows)

    # Participant-level summaries (preserving counts and proportions, never booleans)
    p_rows: list[dict[str, Any]] = []
    for grp in GROUPS:
        for pid in PARTICIPANTS[grp]:
            rows = by_participant[pid]
            n_obs = len(rows)
            tot_dom = sum(r["valid_dom_events"] for r in rows)
            tot_ts = sum(r["valid_ts_events"] for r in rows)
            p_rows.append({
                "group": grp,
                "participant_id": pid,
                "at_executable_evidence": ",".join(sorted(at_evidence[pid])) or "none_recorded",
                "tasks_with_valid_web_logs": n_obs,
                "tasks_with_mouse_click": sum(r["has_mouse_click"] for r in rows),
                "mouse_click_prop": round(sum(r["has_mouse_click"] for r in rows) / n_obs, 4) if n_obs else 0.0,
                "tasks_with_keyboard": sum(r["has_keyboard"] for r in rows),
                "keyboard_prop": round(sum(r["has_keyboard"] for r in rows) / n_obs, 4) if n_obs else 0.0,
                "tasks_with_scroll": sum(r["has_scroll"] for r in rows),
                "scroll_prop": round(sum(r["has_scroll"] for r in rows) / n_obs, 4) if n_obs else 0.0,
                "tasks_with_focus_blur": sum(r["has_focus_blur"] for r in rows),
                "focus_blur_prop": round(sum(r["has_focus_blur"] for r in rows) / n_obs, 4) if n_obs else 0.0,
                "timestamp_completeness": round(tot_ts / tot_dom, 4) if tot_dom else 0.0,
                "median_web_evt_count": _safe_median([float(r["valid_dom_events"]) for r in rows]),
                "median_focus_blur_count": _safe_median([float(r["focus_blur_count"]) for r in rows]),
                "median_iki_ms": _safe_median([r["iki_median_ms"] for r in rows if r["iki_median_ms"] is not None]),
                "median_pause_ratio_200": _safe_median([r["pause_ratio_200"] for r in rows if r["pause_ratio_200"] is not None]),
                "median_scroll_rate_hz": _safe_median([r["scroll_rate_hz"] for r in rows if r["scroll_rate_hz"] is not None]),
                "median_focus_blur_rate_hz": _safe_median([r["focus_blur_rate_hz"] for r in rows if r["focus_blur_rate_hz"] is not None]),
            })

    with (out_dir / "participant_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(p_rows[0].keys()))
        writer.writeheader()
        writer.writerows(p_rows)

    # Task-wise summary
    t_rows: list[dict[str, Any]] = []
    for tid in COMPARABLE_TASKS:
        for grp in GROUPS:
            rows = by_task[(grp, tid)]
            t_rows.append({
                "task_id": tid,
                "group": grp,
                "participants_observed": len(rows),
                "mouse_click_prop": round(sum(r["has_mouse_click"] for r in rows) / len(rows), 4) if rows else 0.0,
                "keyboard_prop": round(sum(r["has_keyboard"] for r in rows) / len(rows), 4) if rows else 0.0,
                "median_web_evt_count": _safe_median([float(r["valid_dom_events"]) for r in rows]),
                "median_iki_ms": _safe_median([r["iki_median_ms"] for r in rows if r["iki_median_ms"] is not None]),
                "median_pause_ratio_200": _safe_median([r["pause_ratio_200"] for r in rows if r["pause_ratio_200"] is not None]),
            })
    with (out_dir / "task_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(t_rows[0].keys()))
        writer.writeheader()
        writer.writerows(t_rows)

    # Complete-case task intersection across all 16 participants
    task_sets = [{r["task_id"] for r in by_participant[pid]} for grp in GROUPS for pid in PARTICIPANTS[grp]]
    common_tasks = sorted(set.intersection(*task_sets)) if task_sets else []

    # Primary statistical comparisons (N=8 BLVU vs N=8 SU)
    metrics_to_test = [
        "mouse_click_prop",
        "keyboard_prop",
        "scroll_prop",
        "focus_blur_prop",
        "median_web_evt_count",
        "median_focus_blur_count",
        "median_iki_ms",
        "median_pause_ratio_200",
        "median_scroll_rate_hz",
        "median_focus_blur_rate_hz",
    ]
    pt_map_to_raw = {
        "mouse_click_prop": "has_mouse_click",
        "keyboard_prop": "has_keyboard",
        "scroll_prop": "has_scroll",
        "focus_blur_prop": "has_focus_blur",
        "median_web_evt_count": "valid_dom_events",
        "median_focus_blur_count": "focus_blur_count",
        "median_iki_ms": "iki_median_ms",
        "median_pause_ratio_200": "pause_ratio_200",
        "median_scroll_rate_hz": "scroll_rate_hz",
        "median_focus_blur_rate_hz": "focus_blur_rate_hz",
    }

    blvu_p = [r for r in p_rows if r["group"] == "BLVU"]
    su_p = [r for r in p_rows if r["group"] == "SU"]
    blvu_task_dict = {pid: by_participant[pid] for pid in PARTICIPANTS["BLVU"]}
    su_task_dict = {pid: by_participant[pid] for pid in PARTICIPANTS["SU"]}

    stat_results: list[dict[str, Any]] = []
    raw_pvals: list[float] = []
    for m_name in metrics_to_test:
        b_vals = [float(r[m_name]) for r in blvu_p if r[m_name] is not None]
        s_vals = [float(r[m_name]) for r in su_p if r[m_name] is not None]
        u_stat, p_val = mannwhitneyu(b_vals, s_vals, alternative="two-sided")
        delta = cliffs_delta(b_vals, s_vals)
        raw_pvals.append(float(p_val))
        boot = stratified_participant_bootstrap_median_diff(
            blvu_task_dict,
            su_task_dict,
            pt_map_to_raw[m_name],
        )
        stat_results.append({
            "metric": m_name,
            "blvu_n": len(b_vals),
            "blvu_median": round(statistics.median(b_vals), 4),
            "su_n": len(s_vals),
            "su_median": round(statistics.median(s_vals), 4),
            "mann_whitney_u": float(u_stat),
            "p_raw": round(float(p_val), 6),
            "cliffs_delta": round(delta, 4),
            "boot_diff_medians": boot["diff_medians"],
            "boot_95ci_low": boot["ci_low"],
            "boot_95ci_high": boot["ci_high"],
        })

    adj = holm_bonferroni(raw_pvals)
    for idx, row in enumerate(stat_results):
        row["p_holm"] = round(adj[idx], 6)

    summary_out = {
        "data_quality": quality,
        "common_tasks_all_16": common_tasks,
        "statistical_comparisons": stat_results,
    }
    (out_dir / "data_quality_summary.json").write_text(
        json.dumps(summary_out, indent=2), encoding="utf-8"
    )
    return summary_out


def main() -> None:
    parser = argparse.ArgumentParser(description="Run A11y-CUA Measurement-Only Pilot")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR)
    args = parser.parse_args()
    res = run_pilot(args.data_dir, args.out_dir)
    print("Common tasks across all 16 participants:", res["common_tasks_all_16"])
    print("Data quality:", json.dumps(res["data_quality"]["groups"], indent=2))
    for s in res["statistical_comparisons"]:
        print(
            f"{s['metric']:26s} | BLVU={s['blvu_median']:8.3f} | SU={s['su_median']:8.3f} "
            f"| delta={s['cliffs_delta']:+6.3f} | p_raw={s['p_raw']:.5f} | p_holm={s['p_holm']:.5f} "
            f"| boot_CI=[{s['boot_95ci_low']}, {s['boot_95ci_high']}]"
        )


if __name__ == "__main__":
    main()
