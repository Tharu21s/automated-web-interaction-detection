"""Milestone 3, Step 3.4: Integration, Accessibility-Modality, and Latency Matrix.

Runs against the live Docker Compose stack (ssr-app, pdp-service, nginx-pep)
using real Google Chrome via playwright-core and fair interleaved HTTP latency
benchmarking.
"""

import json
import statistics
import subprocess
import time
from pathlib import Path

import httpx

REPO_ROOT = Path(__file__).resolve().parents[2]
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
ORIGIN_URL = "http://127.0.0.1:5000"
NGINX_URL = "http://127.0.0.1:8080"
BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def run_chrome_a11y_matrix() -> list[dict]:
    mjs = f"""
const {{ chromium }} = require("playwright-core");

(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
  }});
  const results = [];

  // A1: Conventional mouse + keyboard login
  {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", e => errs.push(e.message));
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const ck = (await ctx.cookies()).find(c => c.name === "_mw_sid");
    await page.mouse.move(20, 20);
    await page.mouse.move(160, 110, {{ steps: 8 }});
    await page.click("#username");
    await page.keyboard.type("alice_34");
    await page.click("#password");
    await page.keyboard.type("Pass34!Safe");
    await Promise.all([
      page.waitForLoadState("networkidle"),
      page.click("button[type='submit']"),
    ]);
    results.push({{
      id: "A1_mouse_keyboard_login",
      pageErrors: errs,
      cookieHttpOnly: Boolean(ck && ck.httpOnly),
      cookieSameSite: ck ? ck.sameSite : null,
      collectorInit: await page.evaluate(() => Boolean(window.__mwCollectorInitialized)),
      signedInVisible: await page.locator("text=Signed in as alice_34").isVisible(),
    }});
    await ctx.close();
  }}

  // A2: Keyboard-only navigation & form submit (zero pointer events)
  {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", e => errs.push(e.message));
    await page.goto("{NGINX_URL}/contact", {{ waitUntil: "networkidle" }});
    for (let i = 0; i < 5; i++) await page.keyboard.press("Tab");
    await page.keyboard.type("Kbd34", {{ delay: 25 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("kbd34@example.com", {{ delay: 25 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("Keyboard-only test", {{ delay: 25 }});
    await page.keyboard.press("Tab");
    await Promise.all([
      page.waitForNavigation({{ waitUntil: "networkidle" }}),
      page.keyboard.press("Enter"),
    ]);
    results.push({{
      id: "A2_keyboard_only_contact",
      pageErrors: errs,
      thankYouVisible: await page.locator("text=Thank you, Kbd34").isVisible(),
    }});
    await ctx.close();
  }}

  // A3: Scroll-only browsing (no pointer clicks, no keystrokes)
  {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", e => errs.push(e.message));
    const r1 = await page.goto("{NGINX_URL}/", {{ waitUntil: "networkidle" }});
    await page.mouse.wheel(0, 300);
    await page.waitForTimeout(200);
    const r2 = await page.goto("{NGINX_URL}/search?q=hub", {{ waitUntil: "networkidle" }});
    results.push({{
      id: "A3_scroll_only_browsing",
      pageErrors: errs,
      homeStatus: r1.status(),
      searchStatus: r2.status(),
    }});
    await ctx.close();
  }}

  // A4: Autofill-style instant programmatic fill + immediate submit
  {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    const errs = [];
    page.on("pageerror", e => errs.push(e.message));
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    await page.fill("#username", "autofill_34");
    await page.fill("#password", "AutoPass!34");
    await Promise.all([
      page.waitForLoadState("networkidle"),
      page.click("button[type='submit']"),
    ]);
    results.push({{
      id: "A4_autofill_instant_submit",
      pageErrors: errs,
      finalUrl: page.url(),
      signedInVisible: await page.locator("text=Signed in as autofill_34").isVisible(),
    }});
    await ctx.close();
  }}

  // A5: Accessible challenge semantics + keyboard-only completion + session rotation
  {{
    const ctx = await browser.newContext({{ userAgent: "HeadlessChrome/99.0" }});
    const page = await ctx.newPage();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const onChallenge = page.url().includes("/_mw/challenge");
    const preCookie = (await ctx.cookies()).find(c => c.name === "_mw_sid")?.value;
    const a11yAudit = await page.evaluate(() => {{
      const h1 = document.querySelector("h1, h2");
      const cb = document.querySelector("input[type='checkbox']");
      const label = cb ? document.querySelector(`label[for='${{cb.id}}']`) || cb.closest("label") : null;
      const btn = document.querySelector("button[type='submit']");
      return {{
        hasHeading: Boolean(h1),
        hasCheckbox: Boolean(cb),
        checkboxHasLabel: Boolean(label),
        hasSubmitButton: Boolean(btn),
      }};
    }});
    await page.keyboard.press("Tab");
    await page.keyboard.press("Space");
    await page.keyboard.press("Tab");
    await Promise.all([
      page.waitForURL("**/login"),
      page.keyboard.press("Enter"),
    ]);
    const postCookie = (await ctx.cookies()).find(c => c.name === "_mw_sid")?.value;
    results.push({{
      id: "A5_accessible_challenge_and_rotation",
      onChallenge,
      a11yAudit,
      restoredToLogin: page.url().endsWith("/login"),
      sessionRotated: Boolean(preCookie && postCookie && preCookie !== postCookie),
    }});
    await ctx.close();
  }}

  // A6: Keyboard Tab traversal (no focus trap) on /login
  {{
    const ctx = await browser.newContext({{ userAgent: {json.dumps(BROWSER_UA)} }});
    const page = await ctx.newPage();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const visited = [];
    for (let i = 0; i < 8; i++) {{
      await page.keyboard.press("Tab");
      visited.push(await page.evaluate(() => {{
        const el = document.activeElement;
        return el ? (el.tagName + (el.id ? "#" + el.id : "")) : "NONE";
      }}));
    }}
    results.push({{
      id: "A6_tab_traversal_no_focus_trap",
      distinctFocusedElements: new Set(visited).size,
      visited,
    }});
    await ctx.close();
  }}

  await browser.close();
  console.log(JSON.stringify(results, null, 2));
}})();
"""
    proc = subprocess.run(
        ["node", "-e", mjs],
        cwd=str(REPO_ROOT / "experiments" / "validation"),
        capture_output=True,
        text=True,
    )
    if proc.stderr:
        print("CHROME STDERR:", proc.stderr)
    proc.check_returncode()
    return json.loads(proc.stdout)


def summarize(target: str, latencies_ms: list[float]) -> dict:
    latencies_ms.sort()
    n = len(latencies_ms)
    return {
        "target": target,
        "n": n,
        "p50_ms": round(statistics.median(latencies_ms), 3),
        "p95_ms": round(latencies_ms[max(0, int(0.95 * n) - 1)], 3),
        "p99_ms": round(latencies_ms[max(0, int(0.99 * n) - 1)], 3),
        "mean_ms": round(statistics.mean(latencies_ms), 3),
    }


def run_latency_benchmark(warmup: int = 20, iterations: int = 200) -> dict:
    """Interleaved Connection: close benchmark matching Milestone 1 methodology."""
    limits = httpx.Limits(max_connections=10, max_keepalive_connections=0)
    headers = {"Connection": "close", "User-Agent": BROWSER_UA}
    origin_lat: list[float] = []
    nginx_lat: list[float] = []

    with (
        httpx.Client(base_url=ORIGIN_URL, timeout=5.0, limits=limits, headers=headers) as c_origin,
        httpx.Client(base_url=NGINX_URL, timeout=5.0, limits=limits, headers=headers) as c_nginx,
    ):
        for _ in range(warmup):
            c_origin.get("/login").raise_for_status()
            r = c_nginx.get("/login")
            r.raise_for_status()
            c_nginx.cookies.clear()

        for i in range(iterations):
            if i % 2 == 0:
                t0 = time.perf_counter()
                c_origin.get("/login").raise_for_status()
                origin_lat.append((time.perf_counter() - t0) * 1000.0)

                t0 = time.perf_counter()
                c_nginx.get("/login").raise_for_status()
                nginx_lat.append((time.perf_counter() - t0) * 1000.0)
                c_nginx.cookies.clear()
            else:
                t0 = time.perf_counter()
                c_nginx.get("/login").raise_for_status()
                nginx_lat.append((time.perf_counter() - t0) * 1000.0)
                c_nginx.cookies.clear()

                t0 = time.perf_counter()
                c_origin.get("/login").raise_for_status()
                origin_lat.append((time.perf_counter() - t0) * 1000.0)

    o = summarize(f"{ORIGIN_URL}/login", origin_lat)
    n = summarize(f"{NGINX_URL}/login", nginx_lat)
    return {
        "direct_origin": o,
        "nginx_pdp_pep": n,
        "overhead_p50_ms": round(n["p50_ms"] - o["p50_ms"], 3),
        "overhead_mean_ms": round(n["mean_ms"] - o["mean_ms"], 3),
    }


def check_internal_metrics_privacy() -> dict:
    proc = subprocess.run(
        [
            "docker",
            "exec",
            "captcha-ssr-app",
            "python",
            "-c",
            "import urllib.request; print(urllib.request.urlopen('http://pdp-service:8000/_mw/api/v1/metrics', timeout=3).read().decode())",
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    payload = json.loads(proc.stdout.strip())
    forbidden_keys = {"session_id", "token", "ip", "client_ip", "ip_hash", "raw_events"}
    leaked = forbidden_keys.intersection(payload.keys())
    return {"status": "ok" if not leaked else "leaked", "keys": sorted(payload.keys()), "sample": payload}


def main():
    chrome_results = run_chrome_a11y_matrix()
    latency_results = run_latency_benchmark()
    metrics_check = check_internal_metrics_privacy()
    print("=== CHROME A11Y & MODALITY MATRIX ===")
    print(json.dumps(chrome_results, indent=2))
    print("\n=== INTERLEAVED LATENCY BENCHMARK (N=200, Connection: close) ===")
    print(json.dumps(latency_results, indent=2))
    print("\n=== INTERNAL METRICS PRIVACY CHECK ===")
    print(json.dumps(metrics_check, indent=2))


if __name__ == "__main__":
    main()
