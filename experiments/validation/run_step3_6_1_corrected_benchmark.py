"""Milestone 3, Step 3.6.1: Methodology-Corrected Benchmark (Isolated).

Addresses all Step 3.6 methodology audit findings without modifying production
code or overwriting the original Step 3.6 exploratory baseline:
1. Adds legit_burst_5req (5 rapid document GETs) as a symmetric control.
2. Uses waitUntil: "networkidle" symmetrically across all browser scenarios.
3. Aligns Chrome UA to Chrome/158.0.0.0 (matching Sec-CH-UA v="158") and renames
   Tier 3 to tier3_partial_stealth_{login,burst}, recording observed UA/Client Hints.
4. Persists raw per-request concurrency latencies (raw_latencies_ms) for c=1, 10, 50.
"""

import asyncio
import json
import math
import statistics
import subprocess
import time
from collections import Counter
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ORIGIN_URL = "http://127.0.0.1:5000"
NGINX_URL = "http://127.0.0.1:8080"
CHROME_158_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36"
)


def wilson_ci(k: int, n: int, z: float = 1.959963984540054) -> list[float]:
    if n == 0:
        return [0.0, 0.0]
    p = k / n
    denom = 1.0 + (z * z) / n
    center = (p + (z * z) / (2.0 * n)) / denom
    half = (z * math.sqrt((p * (1.0 - p) + (z * z) / (4.0 * n)) / n)) / denom
    return [round(max(0.0, center - half), 4), round(min(1.0, center + half), 4)]


def summarize_lat(lat_ms: list[float]) -> dict:
    if not lat_ms:
        return {"n": 0, "p50_ms": 0.0, "p95_ms": 0.0, "p99_ms": 0.0, "mean_ms": 0.0}
    s = sorted(lat_ms)
    n = len(s)
    return {
        "n": n,
        "p50_ms": round(statistics.median(s), 3),
        "p95_ms": round(s[min(n - 1, max(0, int(0.95 * n) - 1))], 3),
        "p99_ms": round(s[min(n - 1, max(0, int(0.99 * n) - 1))], 3),
        "mean_ms": round(statistics.mean(s), 3),
    }


def classify_status(status: int) -> str:
    if status == 403:
        return "BLOCK"
    if status in (302, 401):
        return "VERIFY"
    if 200 <= status < 300:
        return "ALLOW"
    return f"OTHER_{status}"


def run_tier1_httpx() -> list[dict]:
    records = []
    for i in range(15):
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
            t0 = time.perf_counter()
            r1 = c.get("/login")
            dt1 = (time.perf_counter() - t0) * 1000.0
            statuses = [r1.status_code]
            lats = [dt1]
            if r1.status_code == 200:
                t1 = time.perf_counter()
                r2 = c.post("/login", data={"username": f"t1a_{i}", "password": "pw"})
                lats.append((time.perf_counter() - t1) * 1000.0)
                statuses.append(r2.status_code)
            dec = "BLOCK" if 403 in statuses else ("VERIFY" if (302 in statuses or 401 in statuses) else classify_status(statuses[-1]))
            records.append({
                "category": "tier1_httpx_single",
                "ground_truth": "bot",
                "decision": dec,
                "statuses": statuses,
                "telemetry_posts": 0,
                "latency_ms": lats[-1],
            })

    for _ in range(15):
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
            statuses = []
            lats = []
            for path in ["/", "/login", "/contact", "/search?q=bot", "/login"]:
                t0 = time.perf_counter()
                r = c.get(path)
                lats.append((time.perf_counter() - t0) * 1000.0)
                statuses.append(r.status_code)
            dec = "BLOCK" if 403 in statuses else ("VERIFY" if (302 in statuses or 401 in statuses) else "ALLOW")
            records.append({
                "category": "tier1_httpx_burst",
                "ground_truth": "bot",
                "decision": dec,
                "statuses": statuses,
                "telemetry_posts": 0,
                "latency_ms": statistics.mean(lats),
            })
    return records


def run_browser_scenarios() -> dict:
    mjs = f"""
const {{ chromium }} = require("playwright-core");

function classify(statuses) {{
  if (statuses.includes(403)) return "BLOCK";
  if (statuses.includes(302) || statuses.includes(401)) return "VERIFY";
  if (statuses.every(s => s >= 200 && s < 300)) return "ALLOW";
  return "OTHER_" + statuses[statuses.length - 1];
}}

(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
  }});
  const out = [];
  let tier3FingerprintSample = null;

  // Bot Tier 2: 20 standard Playwright headless Chrome (waitUntil: networkidle)
  for (let i = 0; i < 20; i++) {{
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    page.on("request", req => {{
      if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1;
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    if (!page.url().includes("/_mw/challenge") && docStatuses[0] === 200) {{
      await page.fill("#username", "t2_" + i);
      await page.fill("#password", "pw2");
      await Promise.all([
        page.waitForNavigation({{ waitUntil: "networkidle" }}),
        page.click("button[type='submit']"),
      ]);
    }}
    out.push({{
      category: "tier2_playwright_standard",
      ground_truth: "bot",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  // Bot Tier 3 Partial Stealth: Chrome/158 UA + webdriver=undefined + window.chrome stub (waitUntil: networkidle)
  for (let i = 0; i < 20; i++) {{
    const ctx = await browser.newContext({{
      userAgent: {json.dumps(CHROME_158_UA)},
      viewport: {{ width: 1366, height: 768 }},
    }});
    await ctx.addInitScript(() => {{
      Object.defineProperty(navigator, "webdriver", {{ get: () => undefined }});
      window.chrome = {{ runtime: {{}} }};
    }});
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    let reqUa = null;
    let reqSecChUa = null;
    page.on("request", req => {{
      if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1;
      if (!reqUa && req.resourceType() === "document") {{
        const h = req.headers();
        reqUa = h["user-agent"] || null;
        reqSecChUa = h["sec-ch-ua"] || null;
      }}
    }});
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    const t0 = Date.now();
    if (i < 10) {{
      await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
      if (!tier3FingerprintSample) {{
        tier3FingerprintSample = await page.evaluate(async () => ({{
          navigatorUserAgent: navigator.userAgent,
          navigatorWebdriver: String(navigator.webdriver),
          webdriverInNavigator: "webdriver" in navigator,
          userAgentDataBrands: navigator.userAgentData ? navigator.userAgentData.brands : null,
        }}));
        tier3FingerprintSample.httpUserAgent = reqUa;
        tier3FingerprintSample.httpSecChUa = reqSecChUa;
      }}
      if (docStatuses[0] === 200 && !page.url().includes("/_mw/challenge")) {{
        await page.mouse.move(10, 10);
        await page.mouse.move(180 + i * 3, 120, {{ steps: 10 }});
        await page.click("#username");
        await page.keyboard.type("t3_" + i, {{ delay: 15 }});
        await page.click("#password");
        await page.keyboard.type("pw3_partial", {{ delay: 15 }});
        await Promise.all([
          page.waitForNavigation({{ waitUntil: "networkidle" }}),
          page.click("button[type='submit']"),
        ]);
      }}
    }} else {{
      for (const p of ["/", "/login", "/contact", "/search?q=stealth", "/login"]) {{
        try {{
          await page.goto("{NGINX_URL}" + p, {{ waitUntil: "networkidle" }});
        }} catch (_e) {{}}
      }}
    }}
    out.push({{
      category: i < 10 ? "tier3_partial_stealth_login" : "tier3_partial_stealth_burst",
      ground_truth: "bot",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  // Legitimate Baselines (symmetric Chrome/158 UA, waitUntil: networkidle)
  // 1. Mouse + keyboard (10)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(CHROME_158_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    page.on("request", req => {{ if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1; }});
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) docStatuses.push(r.status());
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    await page.mouse.move(15, 15);
    await page.mouse.move(150, 95, {{ steps: 8 }});
    await page.click("#username");
    await page.keyboard.type("human_m_" + i, {{ delay: 15 }});
    await page.click("#password");
    await page.keyboard.type("HumanPass!1", {{ delay: 15 }});
    await Promise.all([page.waitForNavigation({{ waitUntil: "networkidle" }}), page.click("button[type='submit']")]);
    out.push({{
      category: "legit_mouse_keyboard",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  // 2. Keyboard-only (10)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(CHROME_158_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    page.on("request", req => {{ if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1; }});
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) docStatuses.push(r.status());
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/contact", {{ waitUntil: "networkidle" }});
    for (let t = 0; t < 5; t++) await page.keyboard.press("Tab");
    await page.keyboard.type("Kbd_" + i, {{ delay: 15 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("kbd" + i + "@example.com", {{ delay: 15 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("Hello", {{ delay: 15 }});
    await page.keyboard.press("Tab");
    await Promise.all([page.waitForNavigation({{ waitUntil: "networkidle" }}), page.keyboard.press("Enter")]);
    out.push({{
      category: "legit_keyboard_only",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  // 3. Non-pointer scroll-only (10)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(CHROME_158_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    page.on("request", req => {{ if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1; }});
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) docStatuses.push(r.status());
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/", {{ waitUntil: "networkidle" }});
    await page.mouse.wheel(0, 250);
    await page.waitForTimeout(100);
    await page.goto("{NGINX_URL}/search?q=hub", {{ waitUntil: "networkidle" }});
    out.push({{
      category: "legit_non_pointer_scroll",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  // 4. NEW: Legitimate 5-request rapid burst control (10)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(CHROME_158_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    let telPosts = 0;
    page.on("request", req => {{ if (req.url().includes("/_mw/api/v1/telemetry")) telPosts += 1; }});
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) docStatuses.push(r.status());
    }});
    const t0 = Date.now();
    for (const p of ["/", "/login", "/contact", "/search?q=hub", "/login"]) {{
      try {{
        await page.goto("{NGINX_URL}" + p, {{ waitUntil: "networkidle" }});
      }} catch (_e) {{}}
    }}
    out.push({{
      category: "legit_burst_5req",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      telemetry_posts: telPosts,
      latency_ms: Date.now() - t0,
    }});
    await ctx.close();
  }}

  await browser.close();
  console.log(JSON.stringify({{ records: out, tier3_fingerprint_sample: tier3FingerprintSample }}));
}})();
"""
    proc = subprocess.run(
        ["node", "-e", mjs],
        cwd=str(REPO_ROOT / "experiments" / "validation"),
        capture_output=True,
        text=True,
    )
    if proc.stderr:
        print("BROWSER STDERR:", proc.stderr)
    proc.check_returncode()
    return json.loads(proc.stdout)


async def _concurrency_worker(base_url: str, total_requests: int, concurrency: int) -> dict:
    sem = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency)
    headers = {"User-Agent": CHROME_158_UA}
    lat_ms: list[float] = []
    status_counts: Counter = Counter()
    errors = 0

    async with httpx.AsyncClient(base_url=base_url, timeout=10.0, limits=limits) as client:
        for _ in range(min(10, concurrency * 2)):
            await client.get("/login", headers=headers)
            client.cookies.clear()

        async def _one():
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                try:
                    r = await client.get("/login", headers={**headers, "Cookie": ""})
                    client.cookies.clear()
                    lat_ms.append((time.perf_counter() - t0) * 1000.0)
                    status_counts[str(r.status_code)] += 1
                except httpx.HTTPError:
                    errors += 1

        t_start = time.perf_counter()
        await asyncio.gather(*[_one() for _ in range(total_requests)])
        elapsed = time.perf_counter() - t_start

    stats = summarize_lat(lat_ms)
    stats["concurrency"] = concurrency
    stats["throughput_rps"] = round(total_requests / elapsed, 2) if elapsed > 0 else 0.0
    stats["errors"] = errors
    stats["status_counts"] = dict(status_counts)
    stats["raw_latencies_ms"] = [round(x, 4) for x in lat_ms]
    return stats


async def run_concurrency_sweep() -> list[dict]:
    plan = [(1, 100), (10, 200), (50, 300)]
    sweep = []
    for c, total in plan:
        direct = await _concurrency_worker(ORIGIN_URL, total, c)
        nginx = await _concurrency_worker(NGINX_URL, total, c)
        sweep.append({"concurrency": c, "total_requests": total, "direct_origin": direct, "nginx_pdp_pep": nginx})
    return sweep


def aggregate_categories(records: list[dict]) -> dict:
    by_cat: dict[str, list[dict]] = {}
    for rec in records:
        by_cat.setdefault(rec["category"], []).append(rec)

    summary = {}
    for cat, items in by_cat.items():
        n = len(items)
        gt = items[0]["ground_truth"]
        c = Counter(r["decision"] for r in items)
        allow_n, verify_n, block_n = c["ALLOW"], c["VERIFY"], c["BLOCK"]
        status_dist = Counter(s for r in items for s in r["statuses"])
        lats = [float(r["latency_ms"]) for r in items]

        entry = {
            "ground_truth": gt,
            "n": n,
            "ALLOW": allow_n,
            "VERIFY": verify_n,
            "BLOCK": block_n,
            "allow_rate": round(allow_n / n, 4),
            "verify_rate": round(verify_n / n, 4),
            "block_rate": round(block_n / n, 4),
            "block_rate_wilson_95ci": wilson_ci(block_n, n),
            "verify_rate_wilson_95ci": wilson_ci(verify_n, n),
            "status_distribution": {str(k): v for k, v in sorted(status_dist.items())},
            "latency": summarize_lat(lats),
        }
        if gt == "bot":
            entry["strict_bot_detection_rate_block_only"] = round(block_n / n, 4)
            entry["challenge_escalation_rate_verify"] = round(verify_n / n, 4)
            entry["fnr_strict_block_only"] = round((n - block_n) / n, 4)
            entry["fnr_allowing_through_allow_only"] = round(allow_n / n, 4)
        else:
            entry["fpr_strict_block_only"] = round(block_n / n, 4)
            entry["false_verify_rate"] = round(verify_n / n, 4)
        summary[cat] = entry

    bots = [r for r in records if r["ground_truth"] == "bot"]
    legits = [r for r in records if r["ground_truth"] == "legit"]
    nb, nl = len(bots), len(legits)
    tp_block = sum(1 for r in bots if r["decision"] == "BLOCK")
    tp_verify_or_block = sum(1 for r in bots if r["decision"] in ("VERIFY", "BLOCK"))
    fp_block = sum(1 for r in legits if r["decision"] == "BLOCK")
    fp_verify_or_block = sum(1 for r in legits if r["decision"] in ("VERIFY", "BLOCK"))

    def _prf(tp: int, fp: int, fn: int) -> dict:
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        return {"precision": round(prec, 4), "recall": round(rec, 4), "f1": round(f1, 4)}

    return {
        "per_category": summary,
        "overall": {
            "n_bot": nb,
            "n_legit": nl,
            "strict_block_only": {
                "tp": tp_block,
                "fp": fp_block,
                "fn": nb - tp_block,
                "tn": nl - fp_block,
                **_prf(tp_block, fp_block, nb - tp_block),
            },
            "mitigation_verify_or_block_reported_separately": {
                "tp": tp_verify_or_block,
                "fp": fp_verify_or_block,
                "fn": nb - tp_verify_or_block,
                "tn": nl - fp_verify_or_block,
                **_prf(tp_verify_or_block, fp_verify_or_block, nb - tp_verify_or_block),
            },
        },
    }


def main():
    t1 = run_tier1_httpx()
    br = run_browser_scenarios()
    all_records = t1 + br["records"]
    agg = aggregate_categories(all_records)
    sweep = asyncio.run(run_concurrency_sweep())

    out = {
        "classification_summary": agg,
        "tier3_fingerprint_sample": br["tier3_fingerprint_sample"],
        "concurrency_sweep": sweep,
        "raw_session_records": all_records,
    }
    out_path = REPO_ROOT / "experiments" / "validation" / "step3_6_1_results.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")

    # Print summary (excluding large raw_latencies_ms arrays from stdout)
    sweep_compact = [
        {
            "concurrency": s["concurrency"],
            "total_requests": s["total_requests"],
            "direct_origin": {k: v for k, v in s["direct_origin"].items() if k != "raw_latencies_ms"},
            "nginx_pdp_pep": {k: v for k, v in s["nginx_pdp_pep"].items() if k != "raw_latencies_ms"},
        }
        for s in sweep
    ]
    print("=== TIER 3 FINGERPRINT SAMPLE ===")
    print(json.dumps(br["tier3_fingerprint_sample"], indent=2))
    print("\n=== CLASSIFICATION SUMMARY ===")
    print(json.dumps(agg, indent=2))
    print("\n=== CONCURRENCY SWEEP (c=1, 10, 50) ===")
    print(json.dumps(sweep_compact, indent=2))


if __name__ == "__main__":
    main()
