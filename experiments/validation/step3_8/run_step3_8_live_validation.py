"""Step 3.8 live validation: S4 rolling-window GET cadence + concurrency benchmark."""

from __future__ import annotations

import asyncio
import json
import statistics
import subprocess
import time
from pathlib import Path
from typing import Any

import httpx

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NGINX_URL = "http://127.0.0.1:8080"
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
OUT_PATH = Path(__file__).resolve().parent / "step3_8_results.json"


def _percentile(sorted_vals: list[float], pct: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = (len(sorted_vals) - 1) * (pct / 100.0)
    lo = int(idx)
    hi = min(lo + 1, len(sorted_vals) - 1)
    frac = idx - lo
    return sorted_vals[lo] * (1.0 - frac) + sorted_vals[hi] * frac


def run_legit_burst_5req_chrome(n_trials: int = 10) -> dict[str, Any]:
    """Run 10 independent Chrome sessions performing 5 rapid GET navigations."""
    mjs = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
    args: ["--no-sandbox"]
  }});
  const outcomes = [];
  const latencies_ms = [];
  const paths = ["/", "/login", "/contact", "/?q=test", "/login"];
  for (let i = 0; i < {n_trials}; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    let trialOutcome = "ALLOW";
    const t0 = performance.now();
    for (const p of paths) {{
      const resp = await page.goto("{NGINX_URL}" + p, {{ waitUntil: "domcontentloaded" }});
      if (page.url().includes("/_mw/challenge")) {{
        trialOutcome = "VERIFY";
        break;
      }}
      if (resp && resp.status() === 403) {{
        trialOutcome = "BLOCK";
        break;
      }}
    }}
    latencies_ms.push(Math.round((performance.now() - t0) * 100) / 100);
    outcomes.push(trialOutcome);
    await ctx.close();
  }}
  await browser.close();
  console.log(JSON.stringify({{ outcomes, latencies_ms }}));
}})();
"""
    res = subprocess.run(
        ["node", "-e", mjs],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
        check=True,
    )
    data = json.loads(res.stdout.strip())
    outcomes = data["outcomes"]
    latencies_ms = data["latencies_ms"]
    return {
        "n_trials": n_trials,
        "allow": outcomes.count("ALLOW"),
        "verify": outcomes.count("VERIFY"),
        "block": outcomes.count("BLOCK"),
        "outcomes": outcomes,
        "mean_trial_ms": round(statistics.mean(latencies_ms), 2),
    }


def run_get_burst_probe(n_requests: int, delay_s: float = 0.0) -> dict[str, Any]:
    """Run an independent browser-UA GET sequence through NGINX to verify S4 thresholds."""
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    }
    statuses: list[int] = []
    locations: list[str] = []
    with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as client:
        for i in range(n_requests):
            if i > 0 and delay_s > 0:
                time.sleep(delay_s)
            r = client.get("/login", headers=headers)
            statuses.append(r.status_code)
            locations.append(r.headers.get("location", ""))
    return {
        "n_requests": n_requests,
        "delay_s": delay_s,
        "statuses": statuses,
        "final_status": statuses[-1],
        "triggered_verify": any(s == 302 and "/_mw/challenge" in loc for s, loc in zip(statuses, locations)),
    }


async def _bench_level(concurrency: int, total_requests: int = 100) -> dict[str, Any]:
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
        )
    }
    sem = asyncio.Semaphore(concurrency)
    latencies_ms: list[float] = []
    statuses: dict[int, int] = {}
    errors = 0

    async with httpx.AsyncClient(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as client:
        async def _one() -> None:
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                try:
                    client.cookies.clear()
                    r = await client.get("/login", headers=headers)
                    latencies_ms.append((time.perf_counter() - t0) * 1000.0)
                    statuses[r.status_code] = statuses.get(r.status_code, 0) + 1
                except Exception:
                    errors += 1

        t_start = time.perf_counter()
        await asyncio.gather(*(_one() for _ in range(total_requests)))
        elapsed_s = time.perf_counter() - t_start

    latencies_ms.sort()
    return {
        "concurrency": concurrency,
        "total_requests": total_requests,
        "errors": errors,
        "statuses": statuses,
        "throughput_rps": round(total_requests / max(elapsed_s, 1e-6), 2),
        "p50_ms": round(_percentile(latencies_ms, 50), 2),
        "p95_ms": round(_percentile(latencies_ms, 95), 2),
        "p99_ms": round(_percentile(latencies_ms, 99), 2),
        "mean_ms": round(statistics.mean(latencies_ms), 2) if latencies_ms else 0.0,
    }


def main() -> None:
    legit_5req = run_legit_burst_5req_chrome(10)
    probe_6get = run_get_burst_probe(6, delay_s=0.0)
    probe_8get = run_get_burst_probe(8, delay_s=0.0)
    probe_6get_slow = run_get_burst_probe(6, delay_s=0.65)  # ~3.25s span -> <= 2.0 rps -> ALLOW
    bench = [
        asyncio.run(_bench_level(1, 100)),
        asyncio.run(_bench_level(10, 100)),
        asyncio.run(_bench_level(50, 100)),
    ]
    results = {
        "legit_burst_5req_chrome": legit_5req,
        "probe_6get_rapid": probe_6get,
        "probe_8get_rapid": probe_8get,
        "probe_6get_slow": probe_6get_slow,
        "concurrency_benchmark": bench,
    }
    OUT_PATH.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
