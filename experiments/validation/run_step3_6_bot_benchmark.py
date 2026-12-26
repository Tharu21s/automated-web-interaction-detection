"""Milestone 3, Step 3.6: Controlled Bot-Tier 1/2/3, Legitimate Modality Baselines,
and Concurrency Sweep (c = 1, 10, 50) against the live local Docker Compose stack.

Strictly local (127.0.0.1:5000 and 127.0.0.1:8080 only; zero external network calls).
Does NOT count VERIFY (302 challenge) as BLOCK (403); reports ALLOW, VERIFY, and BLOCK separately.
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
BROWSER_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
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
    """Bot Tier 1: httpx automation (15 single-flow + 15 burst-flow sessions)."""
    records = []
    # Tier 1a: 15 slow/single-flow httpx sessions (GET /login -> POST /login)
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
            final_decision = classify_status(statuses[-1])
            if 403 in statuses:
                final_decision = "BLOCK"
            elif 302 in statuses or 401 in statuses:
                final_decision = "VERIFY"
            records.append({
                "category": "tier1_httpx_single",
                "ground_truth": "bot",
                "decision": final_decision,
                "statuses": statuses,
                "latency_ms": lats[-1],
            })

    # Tier 1b: 15 burst httpx sessions (5 rapid requests)
    for i in range(15):
        with httpx.Client(base_url=NGINX_URL, timeout=5.0, follow_redirects=False) as c:
            statuses = []
            lats = []
            for path in ["/", "/login", "/contact", "/search?q=bot", "/login"]:
                t0 = time.perf_counter()
                r = c.get(path)
                lats.append((time.perf_counter() - t0) * 1000.0)
                statuses.append(r.status_code)
            if 403 in statuses:
                dec = "BLOCK"
            elif 302 in statuses or 401 in statuses:
                dec = "VERIFY"
            else:
                dec = "ALLOW"
            records.append({
                "category": "tier1_httpx_burst",
                "ground_truth": "bot",
                "decision": dec,
                "statuses": statuses,
                "latency_ms": statistics.mean(lats),
            })
    return records


def run_browser_scenarios() -> list[dict]:
    """Runs Bot Tier 2 (20), Bot Tier 3 (20), and Legitimate Baselines (30) in real Chrome."""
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

  // Bot Tier 2: 20 standard Playwright headless Chrome sessions (default HeadlessChrome UA, webdriver=true)
  for (let i = 0; i < 20; i++) {{
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const docStatuses = [];
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "domcontentloaded" }});
    if (!page.url().includes("/_mw/challenge") && docStatuses[0] === 200) {{
      await page.fill("#username", "t2_" + i);
      await page.fill("#password", "pw2");
      await Promise.all([
        page.waitForNavigation({{ waitUntil: "domcontentloaded" }}),
        page.click("button[type='submit']"),
      ]);
    }}
    const dt = Date.now() - t0;
    out.push({{
      category: "tier2_playwright_standard",
      ground_truth: "bot",
      decision: classify(docStatuses),
      statuses: docStatuses,
      latency_ms: dt,
    }});
    await ctx.close();
  }}

  // Bot Tier 3: 20 Playwright sessions with evasion (desktop UA, webdriver masked, Bezier-like mouse steps + typing)
  // 10 single-flow login + 10 rapid 5-page navigation burst
  for (let i = 0; i < 20; i++) {{
    const ctx = await browser.newContext({{
      userAgent: {json.dumps(BROWSER_UA)},
      viewport: {{ width: 1366, height: 768 }},
    }});
    await ctx.addInitScript(() => {{
      Object.defineProperty(navigator, "webdriver", {{ get: () => undefined }});
      window.chrome = {{ runtime: {{}} }};
    }});
    const page = await ctx.newPage();
    const docStatuses = [];
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    const t0 = Date.now();
    if (i < 10) {{
      await page.goto("{NGINX_URL}/login", {{ waitUntil: "domcontentloaded" }});
      if (docStatuses[0] === 200 && !page.url().includes("/_mw/challenge")) {{
        await page.mouse.move(10, 10);
        await page.mouse.move(180 + i * 3, 120, {{ steps: 10 }});
        await page.click("#username");
        await page.keyboard.type("t3_" + i, {{ delay: 20 }});
        await page.click("#password");
        await page.keyboard.type("pw3_stealth", {{ delay: 20 }});
        await Promise.all([
          page.waitForNavigation({{ waitUntil: "domcontentloaded" }}),
          page.click("button[type='submit']"),
        ]);
      }}
    }} else {{
      for (const p of ["/", "/login", "/contact", "/search?q=stealth", "/login"]) {{
        try {{
          await page.goto("{NGINX_URL}" + p, {{ waitUntil: "domcontentloaded" }});
        }} catch (_e) {{}}
      }}
    }}
    const dt = Date.now() - t0;
    out.push({{
      category: i < 10 ? "tier3_stealth_login" : "tier3_stealth_burst",
      ground_truth: "bot",
      decision: classify(docStatuses),
      statuses: docStatuses,
      latency_ms: dt,
    }});
    await ctx.close();
  }}

  // Legitimate Baseline 1: 10 mouse + keyboard /login sessions
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    await page.mouse.move(15, 15);
    await page.mouse.move(150, 95, {{ steps: 8 }});
    await page.click("#username");
    await page.keyboard.type("human_m_" + i, {{ delay: 15 }});
    await page.click("#password");
    await page.keyboard.type("HumanPass!1", {{ delay: 15 }});
    await Promise.all([
      page.waitForNavigation({{ waitUntil: "networkidle" }}),
      page.click("button[type='submit']"),
    ]);
    const dt = Date.now() - t0;
    out.push({{
      category: "legit_mouse_keyboard",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      latency_ms: dt,
    }});
    await ctx.close();
  }}

  // Legitimate Baseline 2: 10 keyboard-only /contact sessions (zero pointer events)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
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
    await Promise.all([
      page.waitForNavigation({{ waitUntil: "networkidle" }}),
      page.keyboard.press("Enter"),
    ]);
    const dt = Date.now() - t0;
    out.push({{
      category: "legit_keyboard_only",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      latency_ms: dt,
    }});
    await ctx.close();
  }}

  // Legitimate Baseline 3: 10 non-pointer scroll-only sessions (/ -> /search?q=hub)
  for (let i = 0; i < 10; i++) {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const docStatuses = [];
    page.on("response", r => {{
      if (r.request().resourceType() === "document" && r.url().startsWith("{NGINX_URL}")) {{
        docStatuses.push(r.status());
      }}
    }});
    const t0 = Date.now();
    await page.goto("{NGINX_URL}/", {{ waitUntil: "networkidle" }});
    await page.mouse.wheel(0, 250);
    await page.waitForTimeout(100);
    await page.goto("{NGINX_URL}/search?q=hub", {{ waitUntil: "networkidle" }});
    const dt = Date.now() - t0;
    out.push({{
      category: "legit_non_pointer_scroll",
      ground_truth: "legit",
      decision: classify(docStatuses),
      statuses: docStatuses,
      latency_ms: dt,
    }});
    await ctx.close();
  }}

  await browser.close();
  console.log(JSON.stringify(out));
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


async def _concurrency_worker(
    base_url: str,
    total_requests: int,
    concurrency: int,
) -> dict:
    sem = asyncio.Semaphore(concurrency)
    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency)
    headers = {"User-Agent": BROWSER_UA}
    lat_ms: list[float] = []
    status_counts: Counter = Counter()
    errors = 0

    async with httpx.AsyncClient(base_url=base_url, timeout=10.0, limits=limits) as client:
        # Warmup
        for _ in range(min(10, concurrency * 2)):
            await client.get("/login", headers=headers)
            client.cookies.clear()

        async def _one():
            nonlocal errors
            async with sem:
                t0 = time.perf_counter()
                try:
                    # Stateless fresh-session GET /login: ensure no shared _mw_sid cookie is sent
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

    # Overall bot vs legit summary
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
    browsers = run_browser_scenarios()
    all_records = t1 + browsers
    agg = aggregate_categories(all_records)
    sweep = asyncio.run(run_concurrency_sweep())

    out = {
        "classification_summary": agg,
        "concurrency_sweep": sweep,
        "raw_session_records": all_records,
    }
    out_path = REPO_ROOT / "experiments" / "validation" / "step3_6_results.json"
    out_path.write_text(json.dumps(out, indent=2), encoding="utf-8")

    print("=== CLASSIFICATION SUMMARY ===")
    print(json.dumps(agg, indent=2))
    print("\n=== CONCURRENCY SWEEP (c=1, 10, 50) ===")
    print(json.dumps(sweep, indent=2))


if __name__ == "__main__":
    main()
