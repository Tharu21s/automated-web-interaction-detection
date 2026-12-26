"""Real Google Chrome E2E validation through NGINX (http://127.0.0.1:8080)."""

import json
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NGINX_URL = "http://127.0.0.1:8080"


def main() -> None:
    mjs = f"""
const {{ chromium }} = require("playwright-core");

(async () => {{
  const browser = await chromium.launch({{ executablePath: {json.dumps(CHROME_PATH)}, headless: true }});
  const results = [];

  // E2E-1: First page load without cookie -> NGINX sets HttpOnly _mw_sid -> mouse+kbd submit -> sendBeacon 200 OK!
  {{
    const ctx = await browser.newContext({{ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36" }});
    const page = await ctx.newPage();
    const pageErrors = [];
    const mwResponses = [];
    page.on("pageerror", e => pageErrors.push(e.message));
    ctx.on("response", res => {{
      if (res.url().includes("/_mw/")) {{
        mwResponses.push({{ url: res.url(), status: res.status() }});
      }}
    }});

    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const cookies = await ctx.cookies();
    const mwCookie = cookies.find(c => c.name === "_mw_sid");
    const hasCollector = await page.evaluate(() => Boolean(window.__mwCollectorInitialized));

    await page.mouse.move(15, 15);
    await page.mouse.move(140, 90, {{ steps: 8 }});
    await page.click("#username");
    await page.keyboard.type("alice_e2e");
    await page.click("#password");
    await page.keyboard.type("MySecretPass!99");
    await Promise.all([
      page.waitForLoadState("networkidle"),
      page.click("button[type='submit']"),
    ]);
    await page.waitForTimeout(300);

    const telRes = mwResponses.filter(r => r.url.includes("/telemetry"));
    results.push({{
      scenario: "E2E-1 First Load + Cookie + Collector + sendBeacon 200",
      pageErrors,
      cookiePresent: Boolean(mwCookie),
      cookieHttpOnly: mwCookie ? mwCookie.httpOnly : false,
      cookieSameSite: mwCookie ? mwCookie.sameSite : null,
      hasCollector,
      telemetryStatuses: telRes.map(r => r.status),
      signedInVisible: await page.locator("text=Signed in as alice_e2e").isVisible(),
    }});
    await ctx.close();
  }}

  // E2E-2: Keyboard-only navigation through NGINX -> telemetry 200 OK
  {{
    const ctx = await browser.newContext({{ userAgent: "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36" }});
    const page = await ctx.newPage();
    const mwResponses = [];
    ctx.on("response", res => {{
      if (res.url().includes("/_mw/api/v1/telemetry")) mwResponses.push(res.status());
    }});
    await page.goto("{NGINX_URL}/contact", {{ waitUntil: "networkidle" }});
    // Tab past 4 nav links + 3 inputs + submit
    for (let i = 0; i < 5; i++) await page.keyboard.press("Tab");
    await page.keyboard.type("KbdUser", {{ delay: 30 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("kbd@example.com", {{ delay: 30 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("Hello via keyboard", {{ delay: 30 }});
    await page.keyboard.press("Tab");
    await Promise.all([
      page.waitForLoadState("networkidle"),
      page.keyboard.press("Enter"),
    ]);
    await page.waitForTimeout(300);
    results.push({{
      scenario: "E2E-2 Keyboard-Only Contact Submit",
      telemetryStatuses: mwResponses,
      thankYouVisible: await page.locator("text=Thank you, KbdUser").isVisible(),
    }});
    await ctx.close();
  }}

  // E2E-3: Challenge redirect + keyboard completion + session rotation in Chrome
  {{
    const ctx = await browser.newContext({{ userAgent: "HeadlessChrome/99.0" }});
    const page = await ctx.newPage();
    await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const onChallenge = page.url().includes("/_mw/challenge");
    const preCookie = (await ctx.cookies()).find(c => c.name === "_mw_sid")?.value;
    await page.keyboard.press("Tab");
    await page.keyboard.press("Space");
    await page.keyboard.press("Tab");
    await Promise.all([
      page.waitForURL("**/login"),
      page.keyboard.press("Enter"),
    ]);
    const postCookie = (await ctx.cookies()).find(c => c.name === "_mw_sid")?.value;
    results.push({{
      scenario: "E2E-3 Challenge Redirect + Keyboard Verify + Rotation",
      onChallenge,
      restoredToLogin: page.url().endsWith("/login"),
      sessionRotated: Boolean(preCookie && postCookie && preCookie !== postCookie),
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
    if proc.stdout:
        print(proc.stdout)
    if proc.stderr:
        print("STDERR:", proc.stderr)
    proc.check_returncode()


if __name__ == "__main__":
    main()
