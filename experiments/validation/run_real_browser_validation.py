"""Real Google Chrome validation of collector.js against a live FastAPI PDP."""

import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import uvicorn
from fastapi import Request
from fastapi.responses import HTMLResponse

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from pdp.app.config import PDPSettings  # noqa: E402
from pdp.app.main import create_app  # noqa: E402

SECRET = "validation-secret-key-32bytes-min-123"
PORT = 18124
CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"


def build_test_app():
    cfg = PDPSettings(
        hmac_secret=SECRET,
        allowed_origins=[f"http://127.0.0.1:{PORT}"],
        trusted_proxy_cidrs=["127.0.0.1/32"],
    )
    app = create_app(settings=cfg)
    captured_telemetry = []

    @app.middleware("http")
    async def capture_mw(request: Request, call_next):
        body_bytes = b""
        if request.url.path == "/_mw/api/v1/telemetry":
            body_bytes = await request.body()
        response = await call_next(request)
        if request.url.path == "/_mw/api/v1/telemetry":
            captured_telemetry.append({
                "status": response.status_code,
                "has_cookie": "_mw_sid" in request.cookies,
                "body": json.loads(body_bytes.decode("utf-8")) if body_bytes else None,
            })
        return response

    @app.get("/test-form", response_class=HTMLResponse)
    async def test_form():
        return """<!DOCTYPE html>
<html lang="en">
<head><meta charset="UTF-8"><title>Collector Validation Harness</title></head>
<body style="height:2000px;">
  <h1>Validation Form</h1>
  <form id="demo-form" method="post" action="/test-submitted">
    <label for="user">User</label>
    <input id="user" name="user" type="text">
    <label for="pass">Password</label>
    <input id="pass" name="pass" type="password">
    <button id="submit-btn" type="submit">Submit</button>
  </form>
  <script src="/_mw/collector.js" defer></script>
</body>
</html>"""

    @app.post("/test-submitted", response_class=HTMLResponse)
    async def test_submitted():
        return "<!DOCTYPE html><html><body><p id='done'>Submitted</p></body></html>"

    @app.get("/_test/captured")
    async def get_captured():
        return {"events": list(captured_telemetry)}

    return app


def main() -> None:
    app = build_test_app()
    config = uvicorn.Config(app, host="127.0.0.1", port=PORT, log_level="warning")
    server = uvicorn.Server(config)
    t = threading.Thread(target=server.run, daemon=True)
    t.start()
    time.sleep(1.2)

    mjs = f"""
const {{ chromium }} = require("playwright-core");

(async () => {{
  const browser = await chromium.launch({{ executablePath: {json.dumps(CHROME_PATH)}, headless: true }});
  const results = [];

  // RB-1: Mouse + keyboard + sensitive password input WITHOUT pre-existing cookie (tests sendBeacon 401 gap!)
  {{
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const pageErrors = [];
    page.on("pageerror", e => pageErrors.push(e.message));
    await page.goto("http://127.0.0.1:{PORT}/test-form", {{ waitUntil: "networkidle" }});
    await page.mouse.move(10, 10);
    await page.mouse.move(120, 80, {{ steps: 8 }});
    await page.click("#user");
    await page.keyboard.type("alice_synth");
    await page.click("#pass");
    await page.keyboard.type("MySecretPass!99");
    await Promise.all([
      page.waitForURL("**/test-submitted"),
      page.click("#submit-btn"),
    ]);
    await page.waitForTimeout(300);
    const cookies = await ctx.cookies();
    results.push({{
      scenario: "RB-1 Mouse+Keyboard Submit (No Pre-Cookie)",
      pageErrors,
      cookiePresent: cookies.some(c => c.name === "_mw_sid"),
    }});
    await ctx.close();
  }}

  // RB-2: Keyboard-only navigation (Tab + Type + Enter) WITH pre-bootstrapped HttpOnly cookie
  {{
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const pageErrors = [];
    page.on("pageerror", e => pageErrors.push(e.message));
    await page.goto("http://127.0.0.1:{PORT}/test-form", {{ waitUntil: "networkidle" }});
    await page.evaluate(async () => {{
      await fetch("/_mw/api/v1/session/init", {{ method: "POST", credentials: "same-origin" }});
    }});
    const cookies = await ctx.cookies();
    const mwCookie = cookies.find(c => c.name === "_mw_sid");
    await page.keyboard.press("Tab");
    await page.keyboard.type("kbd_user", {{ delay: 40 }});
    await page.keyboard.press("Tab");
    await page.keyboard.type("kbd_pass_secret", {{ delay: 60 }});
    await page.keyboard.press("Tab");
    await Promise.all([
      page.waitForURL("**/test-submitted"),
      page.keyboard.press("Enter"),
    ]);
    await page.waitForTimeout(300);
    results.push({{
      scenario: "RB-2 Keyboard-Only Navigation (With Cookie)",
      pageErrors,
      cookieHttpOnly: mwCookie ? mwCookie.httpOnly : false,
      cookieSameSite: mwCookie ? mwCookie.sameSite : null,
    }});
    await ctx.close();
  }}

  // RB-3: Scroll-only + duplicate init guard + network failure + tab close
  {{
    const ctx = await browser.newContext();
    const page = await ctx.newPage();
    const pageErrors = [];
    page.on("pageerror", e => pageErrors.push(e.message));
    await page.goto("http://127.0.0.1:{PORT}/test-form", {{ waitUntil: "networkidle" }});
    const dupFlag = await page.evaluate(async () => {{
      const s = document.createElement("script");
      s.src = "/_mw/collector.js";
      document.body.appendChild(s);
      await new Promise(r => setTimeout(r, 150));
      return window.__mwCollectorInitialized;
    }});
    await page.route("**/_mw/api/v1/telemetry", route => route.abort());
    await page.mouse.wheel(0, 300);
    await Promise.all([
      page.waitForURL("**/test-submitted"),
      page.click("#submit-btn"),
    ]);
    results.push({{
      scenario: "RB-3 Duplicate Init + Network Abort",
      dupFlag,
      pageErrors,
      navigatedToSubmitted: page.url().endsWith("/test-submitted"),
    }});
    await ctx.close();
  }}

  // Fetch server-side captured telemetry payloads
  const capRes = await (await browser.newContext()).request.get("http://127.0.0.1:{PORT}/_test/captured");
  const captured = await capRes.json();
  await browser.close();
  console.log(JSON.stringify({{ results, captured: captured.events }}, null, 2));
}})();
"""
    try:
        proc = subprocess.run(
            ["node", "-e", mjs],
            cwd=str(REPO_ROOT / "experiments" / "validation"),
            capture_output=True,
            text=True,
            check=True,
        )
        print(proc.stdout)
    finally:
        server.should_exit = True


if __name__ == "__main__":
    main()
