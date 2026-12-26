"""Step 3.9 Phase 4: Real Chrome Accessibility, Keyboard, Focus, and Responsive Zoom Validation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

CHROME_PATH = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
NGINX_URL = "http://127.0.0.1:8080"
BOT_UA = "python-httpx/0.28.1"
OUT_PATH = Path(__file__).resolve().parent / "step3_9_a11y_results.json"


def run_chrome_a11y_audit() -> dict[str, Any]:
    mjs = f"""
const {{ chromium }} = require("playwright-core");
(async () => {{
  const browser = await chromium.launch({{
    executablePath: {json.dumps(CHROME_PATH)},
    headless: true,
    args: ["--no-sandbox"]
  }});

  // 1. Accessibility tree, keyboard-only completion, forward & reverse Tab, visible focus
  const ctx = await browser.newContext({{ userAgent: {json.dumps(BOT_UA)} }});
  const page = await ctx.newPage();
  const pageErrors = [];
  page.on("pageerror", e => pageErrors.push(e.message));

  await page.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
  const redirectedToChallenge = page.url().includes("/_mw/challenge");

  const cdp = await ctx.newCDPSession(page);
  const rawAx = await cdp.send("Accessibility.getFullAXTree");
  const axNodes = (rawAx.nodes || [])
    .filter(n => !n.ignored && n.role && n.role.value !== "none" && n.role.value !== "generic")
    .map(n => ({{ role: n.role.value, name: n.name ? n.name.value : null }}));

  const semantics = await page.evaluate(() => {{
    const main = document.querySelector("main");
    const h1 = document.querySelector("h1");
    const status = document.querySelector("#verify-status");
    const form = document.querySelector("form");
    const cb = document.querySelector("#human_confirm");
    const label = document.querySelector('label[for="human_confirm"]');
    const btn = document.querySelector('button[type="submit"]');
    return {{
      hasLangEn: document.documentElement.lang === "en",
      hasMainRole: main?.getAttribute("role") === "main",
      hasAriaLabelledBy: main?.getAttribute("aria-labelledby") === "verify-heading",
      h1Text: h1?.textContent?.trim() || null,
      ariaLive: status?.getAttribute("aria-live") || null,
      formAriaLabel: form?.getAttribute("aria-label") || null,
      checkboxRequired: Boolean(cb && cb.hasAttribute("required")),
      labelText: label?.textContent?.trim() || null,
      buttonText: btn?.textContent?.trim() || null
    }};
  }});

  // Forward Tab order
  await page.keyboard.press("Tab");
  const focus1 = await page.evaluate(() => ({{
    tag: document.activeElement?.tagName,
    id: document.activeElement?.id,
    outlineStyle: getComputedStyle(document.activeElement).outlineStyle
  }}));
  await page.keyboard.press("Tab");
  const focus2 = await page.evaluate(() => ({{
    tag: document.activeElement?.tagName,
    type: document.activeElement?.getAttribute("type"),
    outlineStyle: getComputedStyle(document.activeElement).outlineStyle
  }}));
  // Reverse Tab back to checkbox
  await page.keyboard.press("Shift+Tab");
  const focusBack = await page.evaluate(() => document.activeElement?.id || null);

  // Unchecked submit attempt -> browser native validation blocks navigation and focuses checkbox
  await page.keyboard.press("Tab");
  await page.keyboard.press("Enter");
  const stayedOnChallengeWhenUnchecked = page.url().includes("/_mw/challenge");

  // Ensure checkbox is focused, check it via Space, Tab to Continue, press Enter
  await page.focus("#human_confirm");
  await page.keyboard.press("Space");
  const isChecked = await page.evaluate(() => Boolean(document.querySelector("#human_confirm")?.checked));
  await page.keyboard.press("Tab");
  await Promise.all([
    page.waitForNavigation({{ waitUntil: "networkidle" }}),
    page.keyboard.press("Enter")
  ]);
  const restoredToLogin = page.url() === "{NGINX_URL}/login";
  await ctx.close();

  // 2. Responsive & Zoom (320px mobile width and 200% zoom desktop)
  const zoomResults = [];
  for (const vp of [
    {{ name: "mobile_320", width: 320, height: 568, zoom: 1 }},
    {{ name: "desktop_1280_zoom_200", width: 640, height: 400, zoom: 2 }}
  ]) {{
    const zctx = await browser.newContext({{
      userAgent: {json.dumps(BOT_UA)},
      viewport: {{ width: vp.width, height: vp.height }}
    }});
    const zpage = await zctx.newPage();
    await zpage.goto("{NGINX_URL}/login", {{ waitUntil: "networkidle" }});
    const layout = await zpage.evaluate(() => ({{
      scrollWidth: document.documentElement.scrollWidth,
      innerWidth: window.innerWidth,
      noHorizontalOverflow: document.documentElement.scrollWidth <= window.innerWidth
    }}));
    zoomResults.push({{ name: vp.name, ...layout }});
    await zctx.close();
  }}

  await browser.close();
  console.log(JSON.stringify({{
    pageErrors,
    redirectedToChallenge,
    semantics,
    axNodes,
    focusOrder: {{ focus1, focus2, focusBack }},
    stayedOnChallengeWhenUnchecked,
    isChecked,
    restoredToLogin,
    zoomResults
  }}, null, 2));
}})();
"""
    proc = subprocess.run(
        ["node", "-e", mjs],
        cwd=str(Path(__file__).resolve().parents[1]),
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Node failed ({proc.returncode}): {proc.stderr}")
    data = json.loads(proc.stdout)
    OUT_PATH.write_text(json.dumps(data, indent=2), encoding="utf-8")
    return data


if __name__ == "__main__":
    print(json.dumps(run_chrome_a11y_audit(), indent=2))
