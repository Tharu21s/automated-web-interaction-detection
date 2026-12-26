# Testing & Validation Evidence Log — Milestone 3, Step 3.2

**Audit Scope:** Independent validation of `pdp/app/static/collector.js`, `pdp/app/routes/collector.py`, `pdp/app/routes/telemetry.py`, `pdp/app/risk/engine.py`, `pdp/app/store/memory_ttl.py`, and `pdp/app/config.py` *(note: `pdp/app/routes/session.py` does not exist; session init lives in `telemetry.py`)*.  
**Strict Boundary:** Zero production files, schemas, weights, thresholds, or A11y-CUA pilot outputs were modified.

---

## A. Environment
- **OS:** Microsoft Windows 11 Home Single Language `10.0.26300` 64-bit
- **Python:** `3.12.10`
- **Node.js / npm:** `v24.13.1` / `11.8.0`
- **Browsers Installed:** Google Chrome `158.0.8127.108` (`C:\Program Files\Google\Chrome\Application\chrome.exe`), Microsoft Edge (`msedge.exe`)
- **Docker:** `29.10.1` (`captcha-nginx-pep`, `captcha-pdp-service`, `captcha-ssr-app` all `Up (healthy)` on Milestone 2 state)

---

## B. Testing Tools & Independent Scripts
- `pytest 9.2.0`, `httpx 0.28.1`, `fastapi 0.139.0`, `uvicorn 0.51.0`
- `playwright-core` (installed strictly inside `experiments/validation/node_modules/` with `PLAYWRIGHT_SKIP_BROWSER_DOWNLOAD=1`) driving real Google Chrome `158.0.8127.108`
- [validate_pdp_and_semantics.py](file:///d:/captcha/experiments/validation/validate_pdp_and_semantics.py) — Risk-engine decision matrix + 14 Node.js VM `collector.js` scenarios
- [run_real_browser_validation.py](file:///d:/captcha/experiments/validation/run_real_browser_validation.py) — Real Google Chrome automation against live FastAPI PDP on `127.0.0.1:18124`

---

## C. Testing Methods Classification
- **Static Code Inspection:** Manual inspection of `collector.js`, `collector.py`, `telemetry.py`, `engine.py`, `features.py`, `memory_ttl.py`, `config.py`.
- **Unit & Integration Testing:** `pytest` suite (`49` tests across Milestone 1, Steps 2.1–2.4, Step 3.1, Step 3.2, and A11y-CUA pilot).
- **JavaScript VM Testing:** Node.js `vm` harness (`validate_pdp_and_semantics.py`, 14 scenarios).
- **Real-Browser Testing (Direct PDP):** Headless Google Chrome `158.0.8127.108` via `playwright-core` against live Uvicorn/FastAPI (`run_real_browser_validation.py`), capturing actual HTTP requests, `HttpOnly` cookies, and server-received JSON payloads. *(Not NGINX-proxied E2E, as Step 3.3 is not yet implemented.)*

---

## D. Test Execution Summary

| # | Scenario | Method | Expected Result | Actual Result | Status |
|---|---|---|---|---|---|
| 1–14 | All 14 `collector.js` lifecycle/edge scenarios (mouse+key, kbd-only, scroll-only, no pointer, minimal, 400-evt cap, long session flushes, hidden/restored tab, submit, closure keepalive, network fail, 401 recovery, dup init, buffer reset) | JS VM Testing | Valid 7-field output, bounded buffers, 0 leaks, 401→init→retry | All 14 scenarios returned `ok: true` | **PASS** |
| RB-1 | Mouse + keyboard + password (`MySecretPass!99`) submit without pre-cookie | Real-Browser (Chrome) | `sendBeacon` fires, 0 PII/coords leaked; `sendBeacon` does not auto-retry 401 | `telemetry` received `401` (`has_cookie: false`), 0 `pageErrors`, 0 PII/coords leaked | **WARNING** |
| RB-2 | Keyboard-only (`Tab` + `type` + `Enter`, 0 mouse) with `HttpOnly` cookie | Real-Browser (Chrome) | `200 OK` accepted by PDP, `vel_var=0, curv_ent=0`, `HttpOnly; SameSite=Lax` | `200 OK` (`has_cookie: true`, `evt_count=27`, `key_int_var=527.71`), 0 `pageErrors` | **PASS** |
| RB-3 | Scroll-only + duplicate `<script>` injection + network abort | Real-Browser (Chrome) | `__mwCollectorInitialized=true`, form submits cleanly on aborted telemetry | `dupFlag=true`, `pageErrors=[]`, `navigatedToSubmitted=true` | **PASS** |
| RE-1..12 | Risk-engine decision matrix (mouse, kbd-only, scroll-only, no telemetry, delayed normal/burst, short/long, repeated, invalid, expired, rotated) | Integration / Unit | Fair `ALLOW` for kbd/scroll/normal; `VERIFY` on burst+missing telemetry | All 12 scenarios matched expected scores/decisions | **PASS** *(see Warning on burst)* |
| REG-1..49 | Full `pytest` suite (`tests/` + `test_pilot.py`) | Unit + Integration | 49 passed, 0 failed, 0 skipped | **49 passed, 0 failed, 0 skipped** | **PASS** |

---

## E. Captured Evidence (Synthetic Payloads)

1. **Real Chrome `RB-1` (`sendBeacon` on submit, mouse+keyboard, no pre-cookie → `401`):**
   ```json
   {"window_ms": 759, "summary": {"vel_var": 0.448996, "curv_ent": 0.468996, "pause_ratio": 0, "scroll_cadence": 0, "key_int_var": 111.939936, "evt_count": 38, "dwell_ms": 759}}
   ```
2. **Real Chrome `RB-2` (keyboard-only `Tab`+`Enter`, with `_mw_sid` `HttpOnly` cookie → `200`):**
   ```json
   {"window_ms": 2025, "summary": {"vel_var": 0, "curv_ent": 0, "pause_ratio": 0, "scroll_cadence": 0, "key_int_var": 527.706686, "evt_count": 27, "dwell_ms": 2025}}
   ```

---

## F. Limitations
- **Direct PDP Only (No NGINX):** NGINX `auth_request` and `sub_filter` are Step 3.3; browser tests ran against a live FastAPI test harness (`127.0.0.1:18124`).
- **Simulated vs. Real Assistive Tech:** Chrome `Tab`+`Enter` automation tests keyboard-only navigation, **not** real JAWS/NVDA/VoiceOver screen-reader users.
- **`sendBeacon` 401 Recovery Gap:** `navigator.sendBeacon` is fire-and-forget and cannot trigger `401 -> /session/init` retry if `_mw_sid` cookie was not already set on page load.

---

## G. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\validate_pdp_and_semantics.py
python d:\captcha\experiments\validation\run_real_browser_validation.py
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```


---

# Independent & E2E Validation Log — Milestone 3, Step 3.3 (NGINX `auth_request` + Scoped `sub_filter`)

## A. Environment & Stack
- **Docker Compose Services:** `captcha-ssr-app` (Flask/Gunicorn), `captcha-pdp-service` (FastAPI/Uvicorn), `captcha-nginx-pep` (`nginx:1.25-alpine`, port `8080`).
- **Browser Engine:** Google Chrome `158.0.8127.108` via `playwright-core` (Node.js `v24.13.1`).
- **Integration Suite:** `pytest` (`tests/test_step3_3_nginx_integration.py`) + full regression (`tests/` + `experiments/a11y_cua_pilot/test_pilot.py`).

## B. Step 3.3 Integration & Real-Browser Results

| Check | Scope | Result | Key Verified Behaviour |
|---|---|---|---|
| `test_cookie_bootstrap_and_scoped_subfilter_injection` | HTTP via NGINX | **PASSED** | `GET /login` bootstraps `HttpOnly`, `SameSite=Lax` `_mw_sid` cookie via `auth_request_set`; `sub_filter` injects `<script src="/_mw/collector.js" defer></script>` once before `</body>` on `text/html` only; `/healthz`, `/_mw/collector.js`, and `/_mw/api/v1/trap/decoy_step33` remain uninjected. |
| `test_nginx_verify_challenge_rotation_and_post_reverify_and_block` | HTTP via NGINX | **PASSED** | `VERIFY` (`HeadlessChrome` UA) redirects `302` to `/_mw/challenge?next=/login&reason=verify`; `POST /_mw/challenge/verify` validates CSRF + Origin, rotates `_mw_sid`, and `303` redirects to `/login`; subsequent `GET`/`POST` succeed; `BLOCK` (`curl/8.0.1` + high cadence) returns `403` without challenge interception. |
| `test_nginx_fail_open_when_pdp_stopped` | Docker stop PDP | **PASSED** | Stopping `pdp-service` causes NGINX `auth_request` to fail-open (`GET /login` returns `200 OK`) and logs the fallback event to `/var/log/nginx/pdp_fallback.log` (`log_subrequest on;` in `@pdp_fail_open`). |
| `E2E-1` (`run_step3_3_nginx_chrome.py`) | Real Chrome (`Chrome/131`) | **PASSED** | First `GET /login` without prior cookie receives `_mw_sid` (`HttpOnly`, `SameSite=Lax`) and `collector.js`; mouse+keyboard submit succeeds (`Signed in as alice_e2e`), `pageErrors: []`; NGINX access log confirms `POST /_mw/api/v1/telemetry HTTP/1.1" 200 21` (**Step 3.2 `RB-1` resolved**). |
| `E2E-2` (`run_step3_3_nginx_chrome.py`) | Real Chrome (Keyboard-only) | **PASSED** | `Tab`+`Enter` contact submission succeeds (`Thank you, KbdUser`); NGINX access log confirms `POST /_mw/api/v1/telemetry HTTP/1.1" 200 21`. |
| `E2E-3` (`run_step3_3_nginx_chrome.py`) | Real Chrome (`HeadlessChrome/99.0`) | **PASSED** | Redirected to `/_mw/challenge`, completed via keyboard (`Tab`+`Space`+`Tab`+`Enter`), restored to `/login`, `_mw_sid` rotated. |
| Full `pytest` Regression | `tests/` + `test_pilot.py` | **51 passed, 1 skipped** | `test_milestone1.py::test_nginx_passthrough_if_running` skipped when Step 3.3 `auth_request`/`sub_filter` is active (Milestone 1 pure pass-through superseded). |

## C. Root-Cause Fixes Applied During Step 3.3 Validation
1. Added `python-multipart>=0.0.20` to `pdp/requirements.txt` so `POST /_mw/challenge/verify` (`await request.form()`) succeeds without `AssertionError` (`500`).
2. Added `log_subrequest on;` inside `location @pdp_fail_open` in `nginx/nginx.conf` so `auth_request` fail-open subrequests write to `/var/log/nginx/pdp_fallback.log`, and removed redundant `sub_filter_types text/html;` to eliminate the NGINX duplicate MIME warning.
3. Updated `tests/test_milestone1.py::test_nginx_passthrough_if_running` to `pytest.skip(...)` when Step 3.3 `auth_request`/`sub_filter` is active.

## D. Reproducibility Commands
```powershell
docker compose up -d --build
python -m pytest -v d:\captcha\tests\test_step3_3_nginx_integration.py
python d:\captcha\experiments\validation\run_step3_3_nginx_chrome.py
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```


---

# Read-Only Audit — Milestone 3, Step 3.3 (NGINX Integration)

## A. Audit Summary (Categories A–H)
- **A. Regression Test (`tests/test_milestone1.py::test_nginx_passthrough_if_running`):** **WARNING** — Skipping when Step 3.3 is active drops automated pass-through comparison for `/`, `/search?q=hub`, `/contact`, and `/healthz` body integrity; a replacement assertion verifying exact SSR HTML parity modulo the single `collector.js` injection (and verbatim `/healthz` JSON) is recommended before Step 3.4.
- **B. NGINX Authentication Correctness (`nginx/nginx.conf`):** **WARNING** — `GET /_pdp_evaluate` returns `404` (`internal;`), `/nginx-healthz` & `/healthz` & static assets & `/_mw/` bypass `auth_request`, `X-Client-IP` is overwritten with `$remote_addr`, and request bodies are not forwarded (`proxy_pass_request_body off`). However, `location ^~ /_mw/` exposes `GET /_mw/api/v1/metrics` (`200 OK`) on port `8080`.
- **C. Fail-Open & Fail-Closed Behaviour:** **WARNING** — PDP stopped (`200`), PDP restarted (`[200, 200, 200, 200, 200, 200]`), PDP connection refused (`111`, logged `pdp_fail_open=1`), and PDP paused/timeout (`GET /login -> 200` in `396.7ms`, `POST /login -> 200` in `365.0ms`) all fail open and log `pdp_fail_open=1`. **However:** (1) `POST /login` fails open identically to `GET /login`; (2) `location = /_pdp_evaluate` lacks `proxy_intercept_errors on;`, so an upstream HTTP `500` from FastAPI would not trigger `error_page 500 502 503 504 = @pdp_fail_open`; (3) stopping `ssr-app` caused a `5.0s` client `ReadTimeout` (`499` in NGINX log) due to NGINX's default `60s` `proxy_connect_timeout`.
- **D. Cookie & Session Security:** **PASS** — Initial `GET /login` sets `HttpOnly; SameSite=Lax; Path=/` `_mw_sid`; subsequent `GET /contact` does not overwrite it; challenge verification rotates `_mw_sid`; reusing the old `_mw_sid` redirects to `/_mw/challenge`; no secrets appear in `collector.js` or URLs.
- **E. Collector Injection:** **PASS** — HTML responses with `Accept-Encoding: gzip, deflate, br` receive `<script src="/_mw/collector.js" defer></script>` once; `/healthz` JSON and `/_mw/collector.js` receive zero injection; `CSP=None`. Note: when `pdp-service` is hung/paused, `<script defer src="/_mw/collector.js">` blocks Chrome's `DOMContentLoaded`/`load` events up to NGINX's `60s` `/_mw/` timeout (verified via Playwright `domcontentloaded` timeout vs `commit` `200 OK`).
- **F. Challenge & POST Security:** **PASS** — Invalid CSRF (`403`), missing `Origin`/`Referer` (`403`), invalid `Origin` (`403`), and open-redirect payloads (`https://evil.example/steal`, `//evil.example/steal`, `/\evil.example`) are all rejected/sanitized; automated `POST /login` redirects `302` to `reason=post_reverify` without leaking password in `Location`.
- **G. Real-Browser Testing (Chrome `158.0.8127.108` + `playwright-core`):** **PASS** — `E2E-1`, `E2E-2`, and `E2E-3` passed; `waitUntil: "commit"` during paused PDP confirmed `200 OK` SSR HTML delivery (`title: "Login - SSR Demo App"`, `hasForm: 1`).
- **H. Full Regression:** **51 passed, 1 skipped** (`python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py`).


---

# Hardening Patch Validation — Milestone 3, Step 3.3 (Pre-Step 3.4)

## A. Exact Changes Applied
1. **`nginx/nginx.conf`**:
   - Added `proxy_intercept_errors on;` in `location = /_pdp_evaluate` and `location = /_pdp_evaluate_fail_closed` so upstream HTTP `500`/`502`/`503`/`504` responses from FastAPI trigger `error_page`, while `200`, `401`, and `403` pass through to `ngx_http_auth_request_module`.
   - Implemented route-specific failure policy: `location = /login` routes `POST /login` (via `recursive_error_pages on;` + `error_page 418 = @login_post;`) to `auth_request /_pdp_evaluate_fail_closed;` + `error_page 500 = @pdp_503;` (HTTP `503`), while `GET /login` and `location /` (including non-credential `POST /contact`) fail open (`200`) via `@pdp_fail_open`.
   - Restricted `location = /_mw/api/v1/metrics` to `127.0.0.1` and `::1` (`deny all;`), returning `403` to host/public clients while preserving internal Docker network monitoring (`http://pdp-service:8000/_mw/api/v1/metrics`).
   - Changed injected collector tag from `defer` to `<script src="/_mw/collector.js" async></script>` and added `location = /_mw/collector.js` with `proxy_connect_timeout 200ms;` and `proxy_read_timeout 500ms;`.
2. **`tests/test_milestone1.py`**:
   - Replaced the `pytest.skip(...)` in `test_nginx_passthrough_if_running` with proxy-parity assertions verifying verbatim `/healthz` JSON and exact HTML parity for `/`, `/login`, `/search?q=hub`, and `/contact` modulo the single `<script src="/_mw/collector.js" async></script>` injection.
3. **`tests/test_step3_3_nginx_integration.py`**:
   - Updated `async` script and `pdp_fallback=1` log assertions; added `POST /login -> 503` vs `GET /login -> 200` and `POST /contact -> 200` fail-closed/fail-open checks and `test_metrics_restricted_publicly_and_allowed_internally`.

## B. Before / After Hardening Results

| Scenario | Before Hardening | After Hardening |
|---|---|---|
| `GET /_mw/api/v1/metrics` (via NGINX `127.0.0.1:8080`) | `200 OK` (publicly exposed) | **`403 Forbidden`** (`200 OK` internally via `pdp-service:8000`) |
| `POST /login` during PDP outage/timeout/500 | `200 OK` (failed open) | **`503 Service Temporarily Unavailable`** (fail-closed) |
| `GET /login` & `POST /contact` during PDP outage/timeout/500 | `200 OK` (`500` on upstream 5xx) | **`200 OK`** (fail-open, including upstream HTTP `500`) |
| Real Chrome `DOMContentLoaded` when PDP/collector paused | Timed out (`>5000 ms`) | **`144 ms`** (`status: 200`, form input interactive) |
| `tests/test_milestone1.py::test_nginx_passthrough_if_running` | `SKIPPED` | **`PASSED`** (proxy-parity restored) |
| Full `pytest` suite (`tests/` + `test_pilot.py`) | `51 passed, 1 skipped` | **`53 passed, 0 skipped`** |

## C. Verification Evidence (Real Chrome, Docker, & Ephemeral Upstream 500)
- **Full `pytest` suite:** `53 passed` in `19.60s`.
- **Real Chrome E2E (`run_step3_3_nginx_chrome.py`):** `E2E-1`, `E2E-2`, and `E2E-3` all passed (`pageErrors: []`, `_mw_sid` `HttpOnly; SameSite=Lax`, keyboard-only `/contact`, `HeadlessChrome` challenge + session rotation).
- **Real Chrome paused PDP/collector:** `DOMContentLoaded` in `144 ms` (`status: 200`, `usernameTyped: "hardening_user"`); `GET /login -> 200`, `POST /login -> 503`.
- **PDP restart during traffic:** 6 sequential `GET /login` requests during `docker restart captcha-pdp-service` returned `[200, 200, 200, 200, 200, 200]`.
- **Upstream PDP HTTP `500` (ephemeral mock PDP returning `500` with mounted `nginx/nginx.conf`):** `GET /login -> 200`, `POST /login -> 503`, `POST /contact -> 200`.

## D. Remaining Limitations
- Ephemeral HTTP `500` test used an isolated Python mock server rather than injecting a `500` fault into `pdp-service` production code (to keep production PDP code unmodified).
- Non-credential `POST /contact` is configured to fail open (`200`) for availability; if stricter protection is desired later, it can be routed to `@pdp_fail_closed` like `POST /login`.
- Real Chrome E2E automates keyboard navigation (`Tab`+`Enter`/`Space`), not live JAWS/NVDA/VoiceOver screen-reader sessions.


---

# Step 3.4 — Integration, Accessibility-Modality, and Latency Matrix

## A. Environment, Tools & Versions
- **OS:** Windows (`win32`), Python `3.12.10`, `pytest 9.2.0`, `anyio 4.14.2`, Node.js `v24.13.1`.
- **Docker Compose:** `captcha-ssr-app` (Flask/Gunicorn), `captcha-pdp-service` (FastAPI/Uvicorn), `captcha-nginx-pep` (`nginx:1.25-alpine`, port `8080`), Docker Engine `29.10.1`.
- **Browser Engine:** Google Chrome `158.0.8127.108` via `playwright-core`.
- **Script:** `experiments/validation/run_step3_4_matrix.py`.

## B. Real Google Chrome Accessibility & Modality Matrix (`playwright-core`)

| Scenario | Modality / Condition | Observed Result |
|---|---|---|
| `A1_mouse_keyboard_login` | Mouse + keyboard `/login` submit | **PASSED** — `pageErrors: []`, `_mw_sid` `HttpOnly; SameSite=Lax`, `collectorInit: true`, `signedInVisible: true`. |
| `A2_keyboard_only_contact` | Keyboard-only `Tab`+`Enter` `/contact` (zero pointer events) | **PASSED** — `pageErrors: []`, `thankYouVisible: true`. |
| `A3_scroll_only_browsing` | Scroll-only `/` -> `/search?q=hub` (no clicks/keys) | **PASSED** — `pageErrors: []`, `homeStatus: 200`, `searchStatus: 200`. |
| `A4_autofill_instant_submit` | Programmatic `page.fill` + immediate submit `/login` | **PASSED** — `pageErrors: []`, `finalUrl: http://127.0.0.1:8080/login`, `signedInVisible: true`. |
| `A5_accessible_challenge_and_rotation` | `HeadlessChrome/99.0` -> `/_mw/challenge` -> keyboard `Tab`+`Space`+`Tab`+`Enter` | **PASSED** — `hasHeading: true`, `hasCheckbox: true`, `checkboxHasLabel: true`, `hasSubmitButton: true`, `restoredToLogin: true`, `sessionRotated: true`. |
| `A6_tab_traversal_no_focus_trap` | 8 sequential `Tab` presses on `/login` | **PASSED** — `distinctFocusedElements: 5` (`A`, `INPUT#username`, `INPUT#password`, `BUTTON`, `BODY`), no focus trap. |

## C. Interleaved Latency Benchmark (`N=200`, `warmup=20`, `Connection: close`, `GET /login`)

| Target | `n` | `p50` (ms) | `p95` (ms) | `p99` (ms) | `mean` (ms) |
|---|---|---|---|---|---|
| Direct Origin (`http://127.0.0.1:5000/login`) | 200 | 5.763 | 26.022 | 28.531 | 9.573 |
| NGINX + PDP PEP (`http://127.0.0.1:8080/login`) | 200 | 9.415 | 29.615 | 31.318 | 13.150 |
| **Middleware Overhead (NGINX + PDP + `sub_filter`)** | — | **+3.652** | — | — | **+3.577** |

## D. Internal Metrics Trust Boundary & Regression
- **Internal Metrics Check (`http://pdp-service:8000/_mw/api/v1/metrics` from `captcha-ssr-app` on `captcha_net`):** `status: "ok"`, 13 aggregate integer counters only (`requests_total`, `allow_count`, `verify_count`, `block_count`, `evaluate_timeouts`, `telemetry_accepted`, `telemetry_rejected`, `trap_shadow_hits`, `challenge_served`, `challenge_verified`, `challenge_failed`, `sessions_created`, `active_sessions`). Public/container access via NGINX remains `403 Forbidden`; direct access from containers on `captcha_net` to `pdp-service:8000` is possible as documented.
- **Full `pytest` Regression Suite:** **53 passed, 0 skipped** in `20.50s` (`python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py`).

## E. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\run_step3_4_matrix.py
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```

## F. Limitations
- **Simulated vs. Real Assistive Technology:** Chrome `playwright-core` scenarios (`A1`–`A6`) validate real browser rendering, keyboard-only navigation, programmatic fill, and challenge DOM semantics, **not** live JAWS, NVDA, or VoiceOver screen-reader user sessions or real password-manager browser extensions.
- **Stateless Benchmark Mode:** The `N=200` latency benchmark cleared `_mw_sid` between requests to measure steady-state first-request PDP evaluation overhead without triggering `req_count >= 4` burst rules.
- **Mock-PDP 500 Scope:** As noted in the pre-Step 3.4 hardening log, the upstream HTTP `500` check used an isolated mock PDP rather than fault-injecting production `pdp-service`.


---

# Targeted Verification — PDP 100 ms Timeout, Hang Behaviour, & Benchmark Review

## A. NGINX Timeout Inspection (`nginx/nginx.conf`)
- Both `location = /_pdp_evaluate` (`L97-L99`) and `location = /_pdp_evaluate_fail_closed` (`L117-L119`) configure:
  - `proxy_connect_timeout 30ms;`
  - `proxy_send_timeout 50ms;`
  - `proxy_read_timeout 100ms;`
- **100 ms Deadline Assessment:** **Not strictly satisfied as a total wall-clock cap.** In NGINX, `proxy_connect_timeout` (`30 ms`) + `proxy_send_timeout` (`50 ms`) + `proxy_read_timeout` (`100 ms`) are separate phase/per-read timeouts (summing to `180 ms`+ across phases, and `proxy_read_timeout` resets on each read).

## B. Controlled PDP-Hang Test (`300 ms` Delay > `100 ms`)
- **Setup:** Isolated Docker network (`captcha_hang_test_net`) running `nginx:1.25-alpine` with mounted `nginx/nginx.conf` against an isolated Python mock PDP/SSR (`300 ms` sleep on `POST /api/v1/evaluate` when `X-Test-Mode: hang`).
- **Explicit Decision Preservation:**
  - `ALLOW` (`X-Test-Mode: allow`) -> **`200`** (`SSR_OK` present)
  - `VERIFY` (`X-Test-Mode: verify`) -> **`302`** (`Location: /_mw/challenge?next=/test&reason=verify`)
  - `BLOCK` (`X-Test-Mode: block`) -> **`403`**
- **Controlled Hang Measurements (`300 ms` PDP delay):**
  - `GET /test` (`n=10`): all `10/10` returned `200 OK` (`SSR_OK` — origin remained available); measured client wall-clock latency: **`min = 408.36 ms`, `median = 485.71 ms`, `max = 710.27 ms`** (`[563.9, 710.3, 686.0, 507.6, 433.2, 475.2, 435.4, 408.4, 496.2, 419.7] ms`).
  - `POST /login` (`n=1`): **`503`** (fail-closed) in **`501.60 ms`**.
  - **Fallback Logging / Counter:** `/var/log/nginx/pdp_fallback.log` recorded **`11` entries** (`pdp_fallback=1`: 10 `GET /test` + 1 `POST /login`). Note: PDP's internal `evaluate_timeouts` counter only increments when PDP's own `80 ms` `asyncio.wait_for` fires; when PDP hangs past NGINX's timeout or is unreachable, fallback events are recorded in NGINX's `pdp_fallback.log`.

## C. `N=200` Latency Benchmark Review
- Clearing `_mw_sid` between iterations in `run_step3_4_matrix.py` measures **fresh-session** request overhead (new session creation + HMAC cookie minting + PDP evaluation + `sub_filter`), not warm-session reuse.
- **Paired Per-Request Limitation:** `run_step3_4_matrix.py` only printed group summary statistics (`direct_origin` `p50=5.763 ms, p95=26.022 ms, p99=28.531 ms, mean=9.573 ms`; `nginx_pdp_pep` `p50=9.415 ms, p95=29.615 ms, p99=31.318 ms, mean=13.150 ms`) and did **not** persist the 200 raw paired per-request latencies. Therefore, per-request paired `NGINX - origin` `p50`, `p95`, and `p99` are **unavailable** from that run.

## D. Reproducibility Command
```powershell
python C:\Users\Tharun\.gemini\antigravity\brain\ff209e7e-6843-44f9-93ca-ef8231232f0b\scratch\test_pdp_hang_100ms.py
```


---

# Timeout Root-Cause Investigation & Bounded 100 ms Correction

## A. Root-Cause Analysis
1. **Test-Harness Measurement Artifact:** The earlier `test_pdp_hang_100ms.py` script used stateless `httpx.get(...)`, which instantiated a fresh `httpx.Client` (`SSLContext` + TCP handshake via Docker Desktop's Windows-to-WSL2 forwarder) on every call, adding `~450–600 ms` per call (`569–743 ms` total). Measuring with a pooled `httpx.Client` isolated true NGINX+PDP+SSR latency at **`104.88–111.09 ms`** under the `300 ms` PDP hang.
2. **NGINX Subrequest Configuration:** In `nginx/nginx.conf`, `location = /_pdp_evaluate` and `location = /_pdp_evaluate_fail_closed` used `proxy_read_timeout 100ms` without `proxy_http_version 1.1` / `Connection ""` (preventing `keepalive 16` reuse to `pdp_backend`) and without `proxy_next_upstream off`. Because `100 ms` PDP timeout + SSR proxy overhead (`~5–11 ms`) exceeded `100 ms` total client latency, `proxy_read_timeout` needed to be tighter than `100 ms` while staying above PDP's internal `evaluate_deadline_ms = 80 ms`.

## B. Exact Changes Applied (`nginx/nginx.conf`)
In both `location = /_pdp_evaluate` and `location = /_pdp_evaluate_fail_closed`:
- Added `proxy_http_version 1.1;` and `proxy_set_header Connection "";` to reuse `upstream pdp_backend` (`keepalive 16`).
- Added `proxy_next_upstream off;` to prevent any upstream retry.
- Tuned timeouts to `proxy_connect_timeout 15ms;`, `proxy_send_timeout 15ms;`, `proxy_read_timeout 90ms;` (aligned above PDP's `80 ms` `asyncio.wait_for` deadline and below the `100 ms` target).

## C. Independent Multi-Delay Validation (`N=15` per scenario, pooled `httpx.Client`, mounted `nginx/nginx.conf`)
- **Explicit Decisions:** `ALLOW -> 200`, `VERIFY -> 302 (/_mw/challenge?next=/test&reason=verify)`, `BLOCK -> 403`.

| Scenario | `GET /test` Status | `GET /test` `p50` (ms) | `GET /test` `p95` (ms) | `GET /test` `max` (ms) | `POST /login` | Cumulative `pdp_fallback.log` lines |
|---|---|---|---|---|---|---|
| `delay_20ms` | `[200]` | 25.41 | 27.58 | 27.71 | `200` (52.84 ms) | 0 |
| `delay_80ms` | `[200]` | 86.24 | 86.91 | 87.69 | `200` (85.49 ms) | 0 |
| `delay_150ms` | `[200]` | 97.23 | 124.64 | 136.14 | `503` (94.88 ms) | 16 (+16) |
| `delay_300ms` | `[200]` | 96.38 | 101.49 | 102.47 | `503` (94.85 ms) | 32 (+16) |
| `delay_1000ms` | `[200]` | 95.94 | 97.68 | 122.92 | `503` (93.01 ms) | 48 (+16) |
| `upstream_500` | `[200]` | 4.06 | 4.75 | 8.53 | `503` (3.27 ms) | 64 (+16) |
| `conn_refused` | `[200]` | 3.38 | 6.64 | 8.19 | `503` (15.11 ms) | 80 (+16) |

## D. Full Regression & Real-Browser Verification (Post-Fix)
- **Full `pytest` Suite:** **53 passed, 0 skipped** in `21.35s` (`python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py`).
- **Real Chrome 3.3 E2E (`run_step3_3_nginx_chrome.py`):** `E2E-1`, `E2E-2`, `E2E-3` all passed.
- **Real Chrome 3.4 Matrix (`run_step3_4_matrix.py`):** `A1`–`A6` all passed; `N=200` fresh-session benchmark: Direct Origin `p50=6.399 ms, mean=10.968 ms` vs NGINX+PDP `p50=9.801 ms, mean=13.657 ms` (`+3.402 ms` p50 overhead); internal metrics privacy check `status: "ok"`.

## E. Remaining Limitations
- Open-source NGINX `proxy_connect_timeout` (`15 ms`), `proxy_send_timeout` (`15 ms`), and `proxy_read_timeout` (`90 ms`) are per-phase/per-read directives rather than a single wall-clock request timer; a strict total-wall-clock cap across arbitrary multi-chunk reads would require OpenResty/Lua (`ngx.timer`) or Envoy.
- Under `150 ms`–`1000 ms` PDP hangs, `p50` client-observed fail-open latency is `95.94–97.23 ms`, while `p95`/`max` tails on Windows-to-WSL2 Docker Desktop reached `101.49–136.14 ms` due to SSR proxy time and container-bridge scheduling jitter.


---

# Specification Interpretation & Per-Stage Request Timeline Audit

## A. Exact Specification Interpretation (`docs/MASTER_SPECIFICATION_DRAFT.md`)
- **Section 1 (`L10`, Availability Policy):** FastAPI `/evaluate` enforces an internal `80 ms` scoring deadline (`asyncio.wait_for`); NGINX `auth_request` is configured with `proxy_connect_timeout`, `proxy_send_timeout`, and `proxy_read_timeout` (explicitly noting `proxy_read_timeout` is an inter-read interval, **not** a hard total wall-clock SLA).
- **Section 3 (`L21-L22`, Performance Targets, Not Guarantees):** `NFR-1` specifies **"PDP subrequest timeout `100 ms`"** alongside `NGINX middleware overhead target 15–20 ms p95` and `PDP inference target <10 ms`.
- **Conclusion:** The `100 ms` requirement applies to the **NGINX PDP `auth_request` subrequest timeout** as a performance target, **not** a hard `100 ms` end-to-end client-observed wall-clock guarantee.

## B. Per-Stage Request Timeline Breakdown (`measure_timeline.py`, `N=10` per delay)
Measured using an instrumented scratch copy of `nginx/nginx.conf` (`$request_time`, `$upstream_response_time`) on `nginx:1.25-alpine` with mock PDP/SSR (`HTTP/1.1` single-write, pooled `httpx.Client` from host):

| PDP Delay | PDP Subrequest (`up_time`) | Fallback (`pdp_fallback.log`) | SSR Upstream (`up_time`) | NGINX Total (`req_time`) | Client Observed (`p50` / `max`) |
|---|---|---|---|---|---|
| `20 ms` | `22 ms` (`200`) | None (`0` hits) | `2 ms` | `24 ms` | `27.81 ms` / `28.50 ms` |
| `80 ms` | `82 ms` (`200`) | None (`0` hits) | `2 ms` | `83 ms` | `87.44 ms` / `87.78 ms` |
| `150 ms` | Timed out -> `90 ms` (`@pdp_fail_open`) | `90 ms` (`10` hits) | `2 ms` | `93 ms` | `96.14 ms` / `96.84 ms` |
| `300 ms` | Timed out -> `91 ms` (`@pdp_fail_open`) | `91 ms` (`10` hits) | `3 ms` | `94 ms` | `96.39 ms` / `101.03 ms` |

## C. Compliance & Architectural Assessment
- **Current `80 ms` PDP / `90 ms` NGINX config vs. Specification:** Satisfies the `100 ms` **PDP subrequest timeout target** (`90–91 ms` cutoff on hung PDP; `82 ms` clean completion for `80 ms` PDP).
- **If a hard `100 ms` end-to-end client SLA were required:** Open-source NGINX cannot guarantee it because (1) `proxy_read_timeout` is per-read rather than total wall-clock, (2) `auth_request` runs sequentially before origin `proxy_pass`, and (3) origin latency + network RTT add directly on top of the PDP budget.
- **Smallest Viable Alternatives (Not Implemented):**
  1. Tighten PDP/NGINX budgets (e.g., `40 ms` PDP / `50 ms` NGINX) to leave headroom for SSR + RTT (still no total wall-clock cap on SSR).
  2. Migrate PEP from `nginx:1.25-alpine` to OpenResty (`ngx.timer` / `lua-resty-http`) or Envoy (`ext_authz.timeout` + `route.timeout`) for true total-request wall-clock deadlines.

## D. Reproducibility Command
```powershell
python C:\Users\Tharun\.gemini\antigravity\brain\ff209e7e-6843-44f9-93ca-ef8231232f0b\scratch\measure_timeline.py
```


---

# Step 3.5 — Accessibility-Safe SSR Shadow Honeypot Injection

## A. Exact Changes Applied
1. **`nginx/nginx.conf`** (`location = /login`, `location @login_post`, `location /`):
   - Enabled `sub_filter_once off;` and added `sub_filter '</form>' '<div aria-hidden="true" style="position:absolute;left:-9999px;top:-9999px;width:1px;height:1px;overflow:hidden;"><input type="text" name="_mw_hp_field" value="" tabindex="-1" autocomplete="off"></div></form>';` before `sub_filter '</body>' '<script src="/_mw/collector.js" async></script></body>';`.
2. **`pdp/app/static/collector.js`** (`submit` listener):
   - Added a shadow-mode check on form submission: if `input[name="_mw_hp_field"]` has a non-empty string value, `collector.js` sends an empty-body `navigator.sendBeacon("/_mw/api/v1/trap/hp_field_shadow", "")` (or keepalive `fetch` fallback) without transmitting the field's value or any form data.
3. **`tests/test_milestone1.py`**:
   - Updated `test_nginx_passthrough_if_running` to verify exact SSR HTML parity modulo the injected `_mw_hp_field` `<div>` per `</form>` and the single `async` `collector.js` `<script>`.
4. **`tests/test_step3_5_honeypot_shadow.py`**:
   - Added unit + NGINX integration tests verifying `collector.js` never forwards `_mw_hp_field` values, SSR HTML forms receive `aria-hidden="true"`, `tabindex="-1"`, `autocomplete="off"`, non-HTML `/healthz` and `/_mw/collector.js` remain uninjected, and `/_mw/api/v1/trap/hp_field_shadow` increments `trap_shadow_hits` without auto-blocking.

## B. Verification Results (Post-Step 3.5)
- **Full `pytest` Suite** (`python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py`): **56 passed, 0 skipped** in `38.57s`.
- **Real Chrome 3.3 E2E (`run_step3_3_nginx_chrome.py`):** `E2E-1`, `E2E-2`, and `E2E-3` all passed.
- **Real Chrome 3.4 Matrix (`run_step3_4_matrix.py`):** `A1`–`A6` all passed; `N=200` fresh-session benchmark: Direct Origin `p50=8.128 ms, mean=11.494 ms` vs NGINX+PDP `p50=12.725 ms, mean=16.587 ms` (`+4.597 ms` p50 overhead); internal metrics privacy check `status: "ok"`.
- **Real Chrome 3.5 Shadow Honeypot Check (`validate_step3_5_chrome.py`):**
  - `10` `Tab` presses on `/login`: `hpFocused: false`, `legitSignedIn: true`.
  - Populating `_mw_hp_field` and submitting: `botNotBlocked: true`, `trap_shadow_hits delta: 1`, `block_count delta: 0`.

## C. Reproducibility Commands
```powershell
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
python d:\captcha\experiments\validation\run_step3_3_nginx_chrome.py
python d:\captcha\experiments\validation\run_step3_4_matrix.py
python C:\Users\Tharun\.gemini\antigravity\brain\ff209e7e-6843-44f9-93ca-ef8231232f0b\scratch\validate_step3_5_chrome.py
```

## D. Limitations
- Shadow honeypot detection relies on client-side `collector.js` reporting on `submit` (keeping `proxy_pass_request_body off;` on `/_pdp_evaluate` so credentials are never forwarded to the PDP); bots with JavaScript disabled or stripped `collector.js` will not trigger the client-side `_mw_hp_field` beacon.
- Operating strictly in **shadow mode** (`trap_shadow_hits` counter only, zero auto-blocking) until false-positive rates across real password managers and assistive technologies are evaluated.
- Real Chrome tests automate keyboard navigation (`Tab`+`Enter`/`Space`), not live JAWS, NVDA, or VoiceOver screen-reader user sessions.


---

# Step 3.5 Corrections — Form Isolation (`form="_mw_none"`) & Trap CSRF/Auth Hardening

## A. Exact Changes Applied
1. **`nginx/nginx.conf`** (`location = /login` `L185`, `location @login_post` `L207`, `location /` `L230`):
   - Added `form="_mw_none"` to the injected `<input type="text" name="_mw_hp_field" value="" tabindex="-1" autocomplete="off" form="_mw_none">` so browsers exclude `_mw_hp_field` from `new FormData(form)`, `form.elements`, `POST` bodies, and `GET` query strings, while `form.querySelector("input[name='_mw_hp_field']")` in `collector.js` still finds it.
2. **`pdp/app/routes/trap.py`**:
   - Added `extract_auth_context` (`400` on `MixedAuthError`, `401` on missing token), `validate_origin_or_referer` (`403` on `browser_cookie` requests with missing or cross-origin `Origin`/`Referer`, for both `GET` and `POST`), `verify_token` (`401` on invalid/expired token), and active-session `store.update(...)` check (`401` if expired/unknown) **before** incrementing `trap_shadow_hits`. Preserved `X-Session-Token` API auth and shadow-only behaviour (no auto-blocking).
3. **Tests Updated / Expanded**:
   - `tests/test_milestone1.py`, `tests/test_step3_1_challenge_trap.py`, `tests/test_step3_3_nginx_integration.py`, `tests/test_step3_5_honeypot_shadow.py`.

## B. Verification Results (Post-Corrections)
- **Full `pytest` Suite** (`python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py`): **57 passed, 0 skipped** in `39.24s` (re-verified independently by `Independent Verifier`: `57 passed` in `31.31s`).
- **Real Chrome 3.3 E2E (`run_step3_3_nginx_chrome.py`):** `E2E-1`, `E2E-2`, `E2E-3` all passed.
- **Real Chrome 3.4 Matrix (`run_step3_4_matrix.py`):** `A1`–`A6` all passed; `N=200` fresh-session benchmark: Direct Origin `p50=4.188 ms, mean=7.832 ms` vs NGINX+PDP `p50=6.737 ms, mean=11.646 ms` (`+2.549 ms` p50 overhead); internal metrics privacy check `status: "ok"`.
- **Real Chrome `FormData` & Shadow Trap Check (`validate_step3_5_corrections_chrome.py`):**
  - `/login`: `formDataKeys: ["username", "password"]`, `elementNames: ["username", "password"]`, `querySelectorFound: true`, `loginOk: true`.
  - `/search`: `searchUrl: "http://127.0.0.1:8080/search?q=keyboard"` (no `_mw_hp_field`).
  - `/contact`: `contactKeys: ["name", "email", "message"]`, `contactOk: true`, populated `_mw_hp_field` -> `trap_shadow_hits delta: 1`, `block_count delta: 0`.
- **Real Chrome CDP AXTree & Keyboard Traversal (`verify_axtree_final.py`):** On both `/login` and `/contact`, `hpDom: {"formAttr": "_mw_none", "ariaHidden": "true", "tabIndex": -1}`, `hpAxCount: 0`, `hpFocusedFwd: false`, `hpFocusedRev: false`.

## C. Remaining Limitations
- Native `HTMLFormElement.prototype.submit()` and non-JS HTTP clients do not fire the DOM `submit` event, so they bypass `collector.js`'s client-side `hp_field_shadow` beacon.
- Real Chrome tests automate keyboard navigation (`Tab`/`Shift+Tab`/`Enter`/`Space`) and inspect Chrome's CDP accessibility tree, not live JAWS, NVDA, or VoiceOver screen-reader user sessions.


---

# Step 3.6 (Option B) — Controlled Bot-Tier 1/2/3 & Concurrency Benchmark

## A. Environment, Tools & Scope
- **Local Targets Only:** `http://127.0.0.1:5000` (Direct SSR) and `http://127.0.0.1:8080` (NGINX PEP -> FastAPI PDP -> SSR). Zero external network calls.
- **Tools:** Python `3.12.10` (`httpx 0.28.1`), Node.js `v24.13.1` (`playwright-core@1.66.0`), Google Chrome `158.0.8127.108`, Docker Engine `29.10.1`.
- **Script & Raw Output:** `experiments/validation/run_step3_6_bot_benchmark.py`, `experiments/validation/step3_6_results.json`.
- **Production Integrity:** Zero modifications to `pdp/app/`, `nginx/nginx.conf`, `ssr_app/`, or `docker-compose.yml`.

## B. Per-Category Classification Results (`VERIFY` Reported Separately from `BLOCK`)

| Category (Ground Truth) | $N$ | `ALLOW` | `VERIFY` | `BLOCK` | Strict `BLOCK` Rate [95% Wilson CI] | `VERIFY` Rate [95% Wilson CI] | `p50` / `p95` (ms) |
|---|---|---|---|---|---|---|---|
| `tier1_httpx_single` (bot) | 15 | 0 | 15 | 0 | 0.000 [0.000, 0.204] | 1.000 [0.796, 1.000] | 7.22 / 27.26 |
| `tier1_httpx_burst` (bot) | 15 | 0 | 0 | 15 | 1.000 [0.796, 1.000] | 0.000 [0.000, 0.204] | 5.47 / 9.47 |
| `tier2_playwright_standard` (bot) | 20 | 0 | 20 | 0 | 0.000 [0.000, 0.161] | 1.000 [0.839, 1.000] | 41.50 / 88.00 |
| `tier3_stealth_login` (bot) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 695.50 / 730.00 |
| `tier3_stealth_burst` (bot) | 10 | 0 | 10 | 0 | 0.000 [0.000, 0.278] | 1.000 [0.722, 1.000] | 186.00 / 218.00 |
| `legit_mouse_keyboard` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1847.50 / 1874.00 |
| `legit_keyboard_only` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1941.50 / 2008.00 |
| `legit_non_pointer_scroll` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1203.00 / 1225.00 |

- **Overall Bot ($N=70$) vs. Legit ($N=30$):**
  - **Strict `BLOCK` only:** `TP=15, FP=0, FN=55, TN=30` (`Precision=1.0000`, `Recall=0.2143`, `F1=0.3529`).
  - **Combined Mitigation (`VERIFY` or `BLOCK`, reported separately):** `TP=60, FP=0, FN=10, TN=30` (`Precision=1.0000`, `Recall=0.8571`, `F1=0.9231`).
  - **Legitimate Sessions ($N=30$):** `0` `BLOCK` and `0` `VERIFY` across mouse+keyboard, keyboard-only, and non-pointer scroll-only workflows.

## C. Concurrency Sweep (`GET /login`, Fresh Stateless Sessions, `0` Errors Across All 600 Requests)

| Concurrency | $N$ | Direct Origin `p50` / `p95` / `p99` (ms) | Direct RPS | NGINX+PDP `p50` / `p95` / `p99` (ms) | NGINX+PDP RPS | Statuses |
|---|---|---|---|---|---|---|
| `c = 1` | 100 | 4.563 / 5.667 / 6.128 | 217.33 | 4.647 / 5.918 / 6.390 | 211.75 | `200`: 100 |
| `c = 10` | 200 | 18.991 / 26.894 / 28.517 | 462.75 | 23.445 / 61.563 / 74.981 | 344.07 | `200`: 200 |
| `c = 50` | 300 | 108.718 / 122.016 / 127.534 | 422.51 | 93.352 / 404.779 / 570.740 | 322.55 | `200`: 300 |

## D. Regression & Reproducibility Commands
- **Full `pytest` Suite:** **57 passed, 0 skipped** in `22.11s`.
- **Real Chrome 3.3 E2E & 3.4 Matrix:** All passed (`A1`–`A6` passed, `E2E-1`–`E2E-3` passed).
```powershell
python d:\captcha\experiments\validation\run_step3_6_bot_benchmark.py
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
python d:\captcha\experiments\validation\run_step3_3_nginx_chrome.py
python d:\captcha\experiments\validation\run_step3_4_matrix.py
```

## E. Limitations
- **Tier 3 Single-Login Bypass:** Slow UA-masked + `webdriver`-masked Playwright (`tier3_stealth_login`, $N=10$) received `ALLOW` `10/10` under the current rule-based baseline (because `SYNTHETIC_ZERO_VARIANCE_POINTER` is intentionally disabled until pointer-specific event counts are added).
- **Small Sample Sizes:** $N=10\text{--}20$ per subgroup yields wide 95% Wilson CIs (e.g., `[0.000, 0.278]` for $0/10$); results are exploratory and do not establish production FPR or universal bot-detection effectiveness.
- **Simulated Human Baselines:** Chrome `playwright-core` baselines simulate legitimate interaction modalities, not real human volunteers or live assistive-technology (JAWS/NVDA/VoiceOver) users.


---

# Step 3.6 Read-Only Methodology Audit

## A. Section Ratings (Audited by 3 Specialist Agents + Independent Verifier)
1. **Session Isolation — PASS:** Every classification trial (`N=100`) uses an independent `httpx.Client` or `browser.newContext()`; `client_hash` is not used for cross-session scoring in `evaluate.py` or `engine.py`. (Global `InMemoryTTLSessionStore` `max_size=10000` and aggregate `/_mw/api/v1/metrics` are shared.)
2. **Scenario Fairness — WARNING:**
   - `tier1_httpx_burst` and `tier3_stealth_burst` execute **5** rapid GET requests, whereas all `legit_*` scenarios execute **2** document requests (`no 5-request legit_burst` control). Thus `tier3_stealth_burst` (`VERIFY` 10/10) reflects rapid 5-request cadence + missing telemetry rather than distinguishing fast legitimate navigation from bots.
   - `tier2_playwright_standard` and `tier3_stealth_*` use `waitUntil: "domcontentloaded"`, whereas `legit_*` scenarios use `waitUntil: "networkidle"` (accounting for `~500 ms+` per navigation in `latency_ms`).
3. **Tier 3 Validity — WARNING:**
   - Verified in live Chrome: `HTTP User-Agent` and `navigator.userAgent` are masked to `Chrome/131.0.0.0`, `navigator.webdriver` returns `undefined` (`"webdriver" in navigator` remains `true`), and `window.chrome` is `{ "runtime": {} }`.
   - Unmasked: `Sec-CH-UA` HTTP Client Hints and `navigator.userAgentData` still report Chrome `158` (a `131` vs `158` mismatch), and no canvas/audio/TLS spoofing is applied. Tier 3 simulates basic Playwright stealth, not an anti-detect browser.
4. **Decision Semantics — PASS (with limitation):** `ALLOW`, `VERIFY`, and `BLOCK` are classified accurately; `VERIFY` is never counted as `BLOCK`. Challenge completion (`/_mw/challenge/verify`) is **not** tested in `run_step3_6_bot_benchmark.py`.
5. **Statistical Validity — PASS (1 rounding fix applied):** All 8 subgroup counts, 4dp Wilson CIs, `strict_block_only` (`TP=15, FP=0, FN=55, TN=30, P=1.0, R=0.2143, F1=0.3529`), and `mitigation_verify_or_block` (`TP=60, FP=0, FN=10, TN=30, P=1.0, R=0.8571, F1=0.9231`) recomputed identically from `raw_session_records`. Fixed `tier3_stealth_burst` 3dp Wilson CI in this log from `[0.723, 1.000]` to `[0.722, 1.000]` (exact `0.722467...`).
6. **Concurrency Validity — WARNING:** Direct Origin and NGINX+PDP use equivalent `GET /login` stateless workloads (`Cookie: ""`, `User-Agent: BROWSER_UA`), and `c=50` tail latency (`p95=404.779 ms, p99=570.740 ms` vs Direct `p95=122.016 ms`) is consistent with `pdp/Dockerfile` (`--workers 1`) saturation vs `ssr_app/Dockerfile` (`--workers 2`). **Limitation:** Raw per-request `lat_ms` arrays for the concurrency sweep are not retained in `step3_6_results.json` (summary stats only).

## B. Audit Conclusion
The Step 3.6 results remain **valid as an exploratory engineering baseline** of the current Milestone 3 stack with the above caveats documented. Before Step 3.7 (or any comparative claim), future benchmark runs should add a 5-request `legit_burst` control, use symmetric `waitUntil` across browser scenarios, align `User-Agent` with Chrome `158` Client Hints, and persist raw concurrency `lat_ms` arrays.


---

# Step 3.6.1 — Methodology-Corrected Benchmark (Isolated)

## A. Corrections Applied (`experiments/validation/run_step3_6_1_corrected_benchmark.py`)
- **Original Baseline Preserved:** `run_step3_6_bot_benchmark.py` and `step3_6_results.json` were left untouched.
- **Legitimate Burst Control (`legit_burst_5req`, $N=10$):** Added 5 rapid `GET` navigations (`["/", "/login", "/contact", "/search?q=hub", "/login"]`) with normal Chrome `158` UA and `waitUntil: "networkidle"`.
- **Symmetric Wait Conditions:** All browser scenarios (`tier2_*`, `tier3_partial_stealth_*`, `legit_*`) used `waitUntil: "networkidle"` and recorded `telemetry_posts`.
- **Tier 3 UA Alignment & Partial-Stealth Labelling:** Aligned `CHROME_158_UA` (`Chrome/158.0.0.0`) with installed Chrome `158.0.8127.108` (`Sec-CH-UA: "Chromium";v="158", "Not.A/Brand";v="24", "Google Chrome";v="158"`). Observed in Chrome: `navigator.webdriver = "undefined"` (`"webdriver" in navigator === true`), `window.chrome = {runtime: {}}`, `userAgentData.brands` matching v`158`. Renamed to `tier3_partial_stealth_{login,burst}` (not full stealth).
- **Raw Concurrency Observations:** Persisted `raw_latencies_ms` for every request at `c=1` ($N=100$), `c=10` ($N=200$), and `c=50` ($N=300$) in `experiments/validation/step3_6_1_results.json`.

## B. Corrected Classification Results (`VERIFY` Reported Separately from `BLOCK`)

| Category (Ground Truth) | $N$ | `ALLOW` | `VERIFY` | `BLOCK` | Strict `BLOCK` Rate [95% Wilson CI] | `VERIFY` Rate [95% Wilson CI] | `p50` / `p95` (ms) |
|---|---|---|---|---|---|---|---|
| `tier1_httpx_single` (bot) | 15 | 0 | 15 | 0 | 0.000 [0.000, 0.204] | 1.000 [0.796, 1.000] | 14.76 / 27.51 |
| `tier1_httpx_burst` (bot) | 15 | 0 | 0 | 15 | 1.000 [0.796, 1.000] | 0.000 [0.000, 0.204] | 4.06 / 9.04 |
| `tier2_playwright_standard` (bot) | 20 | 0 | 20 | 0 | 0.000 [0.000, 0.161] | 1.000 [0.839, 1.000] | 541.50 / 574.00 |
| `tier3_partial_stealth_login` (bot) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1708.00 / 1741.00 |
| `tier3_partial_stealth_burst` (bot) | 10 | 0 | 10 | 0 | 0.000 [0.000, 0.278] | 1.000 [0.722, 1.000] | 2699.50 / 2720.00 |
| `legit_mouse_keyboard` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1810.50 / 1821.00 |
| `legit_keyboard_only` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1916.50 / 1921.00 |
| `legit_non_pointer_scroll` (legit) | 10 | 10 | 0 | 0 | 0.000 [0.000, 0.278] | 0.000 [0.000, 0.278] | 1189.50 / 1193.00 |
| `legit_burst_5req` (legit) | 10 | 0 | 10 | 0 | 0.000 [0.000, 0.278] | 1.000 [0.722, 1.000] | 2678.50 / 2691.00 |

- **Overall Corrected ($N_{\text{bot}}=70$, $N_{\text{legit}}=40$):**
  - **Strict `BLOCK` only:** `TP=15, FP=0, FN=55, TN=40` (`Precision=1.0000`, `Recall=0.2143`, `F1=0.3529`).
  - **Combined Mitigation (`VERIFY` or `BLOCK`):** `TP=60, FP=10, FN=10, TN=30` (`Precision=0.8571`, `Recall=0.8571`, `F1=0.8571`).
  - **Key Interpretation Shift:** `legit_burst_5req` received `VERIFY` `10/10` (`false_verify_rate = 1.0`), identical to `tier3_partial_stealth_burst` (`VERIFY` `10/10`). This demonstrates that 5-request burst escalation is driven by request cadence + missing telemetry rather than distinguishing fast legitimate navigation from partial-stealth automation.

## C. Concurrency Sweep (Raw Latencies Saved in `step3_6_1_results.json`, `0` Errors)

| Concurrency | $N$ | Direct Origin `p50` / `p95` / `p99` (ms) | Direct RPS | NGINX+PDP `p50` / `p95` / `p99` (ms) | NGINX+PDP RPS | Statuses |
|---|---|---|---|---|---|---|
| `c = 1` | 100 | 3.594 / 4.087 / 4.206 | 272.41 | 3.997 / 5.025 / 5.890 | 240.16 | `200`: 100 |
| `c = 10` | 200 | 17.672 / 21.286 / 23.025 | 516.07 | 18.695 / 45.550 / 51.701 | 421.60 | `200`: 200 |
| `c = 50` | 300 | 87.263 / 102.387 / 111.585 | 510.85 | 99.650 / 339.172 / 448.676 | 368.37 | `200`: 300 |

## D. Regressions (Post-Step 3.6.1)
- **Full `pytest` Suite:** **57 passed, 0 skipped** in `34.34s`.
- **Real Chrome 3.3 E2E & 3.4 Matrix:** All passed (`E2E-1`–`E2E-3`, `A1`–`A6`).
- **PDP Timeout Regression (`validate_timeout_matrix.py`):** `ALLOW=200, VERIFY=302, BLOCK=403`; `150–1000 ms` hangs failed open on `GET /test` (`p50=94.38–94.72 ms`) and failed closed on `POST /login` (`503` in `92.80–93.80 ms`).

## E. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\run_step3_6_1_corrected_benchmark.py
python -m pytest -v d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
python d:\captcha\experiments\validation\run_step3_3_nginx_chrome.py
python d:\captcha\experiments\validation\run_step3_4_matrix.py
```


---

# Step 3.7 — Detector Calibration, False-Positive Investigation & `c=50` Bottleneck Analysis

## A. Environment & Isolation
- **Read-Only on Production:** Zero changes to `pdp/app/`, `nginx/nginx.conf`, `ssr_app/`, `docker-compose.yml`, `step3_6_results.json`, or `step3_6_1_results.json`.
- **Isolated Artifacts:** `experiments/validation/step3_7/offline_calibration.py`, `experiments/validation/step3_7/calibration_results.json`, `experiments/validation/step3_7/diag_c50_bottleneck.py`.
- **Baseline Regression (`pytest`):** `57 passed, 0 skipped` (`21.49s`).

## B. Root-Cause Findings (Step 3.6.1 Baseline `S1`)
1. **`legit_burst_5req` (`VERIFY` 10/10) & `tier3_partial_stealth_burst` (`VERIFY` 10/10):** Both issue 5 rapid `GET` requests (`req_count=3..5`, `rps > 2.0`, `summary=None` because `collector.js` only flushes on `submit`, `visibilitychange=hidden`, or 5 s `setInterval`), firing `HIGH_REQUEST_CADENCE` (`+0.35`) + `NO_BEHAVIOURAL_TELEMETRY` (`+0.20`) = `0.55 >= 0.45` (`VERIFY`). At the PDP input layer, these two scenarios are identical.
2. **`tier3_partial_stealth_login` (`ALLOW` 10/10):** Uses `Chrome/158` UA, submits 1 telemetry summary (`dwell_ms >= 300`), and makes 2 requests (`rps <= 2.0`), scoring `0.0` (`CLEAN_SESSION`). `SYNTHETIC_ZERO_VARIANCE_POINTER` remains disabled (`engine.py` L100–105).
3. **`legit_keyboard_only` & `legit_non_pointer_scroll` (`ALLOW` 10/10):** Make `<= 2` requests (`req_count < 3` and `rps <= 2.0`) and `SYNTHETIC_ZERO_VARIANCE_POINTER` is disabled.

## C. Offline Calibration Comparison (`N=110`: 70 Bot, 40 Legit)

| Strategy | Strict `BLOCK` Recall | Legit `VERIFY` Rate (Mit. FPR) [95% CI] | Mit. (`V+B`) Recall [95% CI] | Mit. Precision / F1 | Tier 3 (`n=20`) Mitigated | Shadow Flagged (Bot / Legit) |
|---|---|---|---|---|---|---|
| **S1** (Current additive baseline) | 0.2143 (15/70) | **0.2500** (10/40) `[0.1419, 0.4019]` | 0.8571 (60/70) `[0.7566, 0.9205]` | 0.8571 / 0.8571 | 10/20 | 0 / 0 |
| **S2** (Correlation-aware GET dedup) | 0.2143 (15/70) | **0.0000** (0/40) `[0.0000, 0.0876]` | 0.7143 (50/70) `[0.5995, 0.8068]` | **1.0000** / 0.8333 | 0/20 | 0 / 0 |
| **S3** (Missing-telemetry=0 on GET) | 0.2143 (15/70) | **0.0000** (0/40) `[0.0000, 0.0876]` | 0.7143 (50/70) `[0.5995, 0.8068]` | **1.0000** / 0.8333 | 0/20 | 0 / 0 |
| **S4** (Multi-signal corroboration >=2) | 0.2143 (15/70) | **0.0000** (0/40) `[0.0000, 0.0876]` | 0.7143 (50/70) `[0.5995, 0.8068]` | **1.0000** / 0.8333 | 0/20 | 0 / 0 |
| **S5** (Cadence-only abstain + shadow) | 0.2143 (15/70) | **0.0000** (0/40) `[0.0000, 0.0876]` | 0.7143 (50/70) `[0.5995, 0.8068]` | **1.0000** / 0.8333 | 0/20 | **10 / 10** |

## D. `c=50` Concurrency Bottleneck Diagnostic (`diag_c50_bottleneck.py`, `N=150`, `c=50`)
- **`c50_direct_pdp_1worker_internal` (`pdp-service:8000`):** `p50 = 48.006 ms`, `p95 = 55.185 ms`, `p99 = 55.567 ms`, `rps = 753.13`. (Single-worker Uvicorn PDP + `RLock` is **not** the `474–555 ms` bottleneck.)
- **`c50_direct_ssr_2workers` (`127.0.0.1:5000`):** `p50 = 119.485 ms`, `p95 = 138.594 ms`, `p99 = 148.442 ms`, `rps = 385.76`.
- **`c50_nginx_pep_end_to_end` (`127.0.0.1:8080`):** `p50 = 143.715 ms`, `p95 = 474.701 ms`, `p99 = 555.289 ms`, `rps = 234.72`.
- **Root Cause:** Queuing on the **2 synchronous Gunicorn SSR workers** (`ssr_app/Dockerfile` `--workers 2`) combined with sequential `auth_request` + `sub_filter` + host-to-Docker connection churn at `c=50`.

## E. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\step3_7\offline_calibration.py
python d:\captcha\experiments\validation\step3_7\diag_c50_bottleneck.py
python -m pytest -q d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```


---

# Step 3.7.1 — GET Policy & Signal Independence Validation

## A. Scope & Isolation
- **Artifacts (`experiments/validation/step3_7_1/`):** `run_strategy_comparison.py`, `strategy_results.json`, `test_header_trust.py`, `header_trust_results.json`, `run_perf_isolation.py`, `perf_results.json`.
- **Production & Baseline Integrity:** Zero modifications to `pdp/app/`, `nginx/nginx.conf`, `ssr_app/`, `docker-compose.yml`, `step3_6_results.json`, `step3_6_1_results.json`, or `step3_7/calibration_results.json`.

## B. 15-Scenario Strategy Comparison ($N=150$: 50 Bot, 100 Legit)
- **Detector-Input Invariance Verified:** `02_legit_rapid_5get` and `08_bot_burst_partial_stealth` (identical `SimSession` inputs) produced identical outcomes across all strategies (`detector_input_invariance_verified: true`).

| Strategy | Strict `BLOCK` Recall | Legit `VERIFY` Rate [95% CI] | Mit. (`V+B`) Recall [95% CI] | Mit. Precision / F1 | Key Behaviour |
|---|---|---|---|---|---|
| `S1_baseline` | 0.2000 (10/50) | **0.1000** (10/100) `[0.0552, 0.1744]` | 0.8000 (40/50) `[0.6696, 0.8876]` | 0.8000 / 0.8000 | False-verifies `02_legit_rapid_5get` (10/10) |
| `S2_method_aware` | 0.2000 (10/50) | **0.0000** (0/100) `[0.0000, 0.0370]` | 0.4000 (20/50) `[0.2761, 0.5382]` | 1.0000 / 0.5714 | Misses `05_bot_get_high_rate_scraper` (10 GETs in 1.8 s) |
| `S3_missing_tel_neutral_get` | 0.2000 (10/50) | **0.0000** (0/100) `[0.0000, 0.0370]` | 0.6000 (30/50) `[0.4618, 0.7239]` | 1.0000 / 0.7500 | Recovers `05_bot_get_high_rate_scraper`; uses cumulative RPS |
| `S4_rolling_window_cadence` | 0.2000 (10/50) | **0.0000** (0/100) `[0.0000, 0.0370]` | 0.6000 (30/50) `[0.4618, 0.7239]` | 1.0000 / 0.7500 | Bounded 10 s rolling window (`>= 6` GETs at `> 2.0` rps) |
| `S5_correlation_aware_shadow` | 0.2000 (10/50) | **0.0000** (0/100) `[0.0000, 0.0370]` | 0.6000 (30/50) `[0.4618, 0.7239]` | 1.0000 / 0.7500 | Sustained `>= 8` GETs escalated; ambiguous bursts shadow-logged |

## C. Request-Method Trust Boundary (`test_header_trust.py`)
- `nginx/nginx.conf` (`L94-L96`, `L117-L119`, `L155`) overwrites `X-Original-URI` (`$request_uri`), `X-Original-Method` (`$request_method`), and `X-Client-IP` (`$remote_addr`).
- With `pdp-service` stopped: `GET /login` with spoofed `X-Original-Method: POST` returned **`200`** (fail-open), and `POST /login` with spoofed `X-Original-Method: GET` returned **`503`** (fail-closed).

## D. Performance Isolation (`run_perf_isolation.py`, Raw Latencies Saved in `perf_results.json`)

| Concurrency | $N$ | Direct PDP (`1w` internal) `p50` / `p95` / `rps` | Direct SSR (`2w`) `p50` / `p95` / `rps` | NGINX->SSR `/healthz` (no auth/sub_filter) `p50` / `p95` / `rps` | Full NGINX+PDP+`sub_filter` `/login` `p50` / `p95` / `rps` |
|---|---|---|---|---|---|
| `c = 1` | 100 | 2.026 / 2.894 ms / 425.08 | 4.362 / 5.298 ms / 155.89 | 2.142 / 2.929 ms / 437.89 | 4.094 / 5.361 ms / 238.40 |
| `c = 10` | 150 | 9.220 / 14.752 ms / 981.53 | 18.071 / 22.507 ms / 506.23 | 12.019 / 26.069 ms / 676.46 | 16.908 / 40.078 ms / 451.78 |
| `c = 50` | 150 | 44.445 / 50.160 ms / 816.21 | 201.152 / 348.622 ms / 208.99 | 66.874 / 221.142 ms / 512.21 | 104.382 / 355.170 ms / 343.89 |

## E. Independent Verification & Regression
- **4 Independent Agents (`Detection Methodology`, `Accessibility & Privacy`, `Security`, `Independent Verifier`):** All passed; recomputed all S1–S5 metrics, Wilson CIs, and `perf_results.json` percentiles from `raw_latencies_ms` (noting a `0.001 ms` half-to-even rounding difference on 2 `c=10` `/healthz` values due to 4dp JSON rounding).
- **Full `pytest` Suite:** **`57 passed, 0 skipped`** in `21.70s`.

## F. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\step3_7_1\run_strategy_comparison.py
python d:\captcha\experiments\validation\step3_7_1\test_header_trust.py
python d:\captcha\experiments\validation\step3_7_1\run_perf_isolation.py
python -m pytest -q d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```


---

# Step 3.7.2 — S4 Robustness & 5-Stage Fair Performance Isolation

## A. Scope & Isolation
- **Artifacts (`experiments/validation/step3_7_2/`):** `run_s4_sensitivity_and_adversarial.py`, `s4_robustness_results.json`, `run_fair_perf_isolation.py`, `fair_perf_results.json`, `nginx_ssr_only.conf`, `nginx_auth_only.conf`.
- **Production & Baseline Integrity:** Zero modifications to `pdp/app/`, `nginx/nginx.conf`, `ssr_app/`, `docker-compose.yml`, or any prior experiment files (`step3_6*`, `step3_7/*`, `step3_7_1/*`).

## B. Rolling-Window Sensitivity Sweep (15 Scenarios, $N=150$: 50 Bot, 100 Legit)

| Config (`min_get_samples` / `window_s`) | False `VERIFY` Rate [95% CI] | False `BLOCK` Rate | Strict `BLOCK` Recall | Mit. (`V+B`) Recall [95% CI] | Mit. Precision / F1 |
|---|---|---|---|---|---|
| `4req/10s`, `4req/5s` | **0.1000** `[0.0552, 0.1744]` | 0.0000 | 0.2000 | 0.8000 `[0.6696, 0.8876]` | 0.8000 / 0.8000 |
| **`6req/10s`** (tightest zero-FP) | **0.0000** `[0.0000, 0.0370]` | 0.0000 | 0.2000 | **0.6000** `[0.4618, 0.7239]` | **1.0000 / 0.7500** |
| `8req/10s`, `10req/10s`, `6req/5s`, `6req/15s`, `8req/15s` | 0.0000 `[0.0000, 0.0370]` | 0.0000 | 0.2000 | 0.6000 `[0.4618, 0.7239]` | 1.0000 / 0.7500 |

## C. Adversarial Timing Boundary Tests (`6req/10s` at `> 2.0` rps)
- `A1_just_below_threshold_5req_2s` (5 GETs in 2.0 s): **`ALLOW`** (`0.0`) — below `min_get_samples = 6`.
- `A2_just_above_threshold_6req_2_5s` (6 GETs in 2.5 s): **`VERIFY`** (`0.45`, `ROLLING_GET_BURST_CADENCE`).
- `A3_two_bursts_separated_by_11s_pause` (5 GETs + 11.1 s pause + 5 GETs): **`ALLOW`** (`0.0`) — 10 s window resets after 11 s pause.
- `A4_slow_distributed_12req_1_8s_spacing` (12 GETs at 1.8 s spacing): **`ALLOW`** (`0.0`) — `roll_rps = 0.67 <= 2.0`.
- `A5_repeated_mini_bursts_4_pause_2s_4` (4 GETs + 2 s pause + 4 GETs = 8 in 3.8 s): **`VERIFY`** (`0.45`, `ROLLING_GET_BURST_CADENCE`).

## D. 5-Stage Fair Performance Isolation (`fair_perf_results.json`, 2 Repeated Runs, `0` Errors)

| Concurrency | $N$ | Stage | Run 1 `p50` / `p95` / `p99` (ms) | Run 1 RPS | Run 2 `p50` / `p95` / `p99` (ms) | Run 2 RPS |
|---|---|---|---|---|---|---|
| `c = 1` | 100 | `1_direct_ssr` | 3.800 / 4.971 / 5.351 | 250.39 | 3.974 / 5.316 / 5.602 | 242.16 |
| `c = 1` | 100 | `2_nginx_to_ssr_no_pdp` | 1.879 / 2.397 / 2.763 | 511.94 | 3.256 / 5.093 / 5.738 | 289.77 |
| `c = 1` | 100 | `3_pdp_only_internal` | 1.566 / 2.289 / 3.421 | 516.76 | 3.243 / 5.859 / 8.351 | 262.98 |
| `c = 1` | 100 | `4_nginx_auth_request_pdp_only` | 2.452 / 2.996 / 3.058 | 401.72 | 3.505 / 5.302 / 5.713 | 270.55 |
| `c = 1` | 100 | `5_full_nginx_pdp_ssr` | 6.567 / 9.602 / 13.973 | 144.36 | 5.693 / 7.308 / 8.345 | 171.65 |
| `c = 10` | 150 | `1_direct_ssr` | 26.907 / 43.260 / 46.489 | 309.90 | 18.741 / 24.196 / 25.746 | 476.64 |
| `c = 10` | 150 | `2_nginx_to_ssr_no_pdp` | 25.771 / 69.341 / 91.279 | 311.09 | 14.458 / 43.630 / 53.913 | 515.11 |
| `c = 10` | 150 | `3_pdp_only_internal` | 21.066 / 29.861 / 30.833 | 441.42 | 14.660 / 21.422 / 22.887 | 630.96 |
| `c = 10` | 150 | `4_nginx_auth_request_pdp_only` | 36.733 / 66.504 / 71.910 | 245.10 | 14.448 / 19.921 / 26.858 | 641.84 |
| `c = 10` | 150 | `5_full_nginx_pdp_ssr` | 16.585 / 28.992 / 33.140 | 531.68 | 21.259 / 41.392 / 50.655 | 400.77 |
| `c = 50` | 150 | `1_direct_ssr` | 108.466 / 138.848 / 154.533 | 413.88 | 86.907 / 97.649 / 102.463 | 532.69 |
| `c = 50` | 150 | `2_nginx_to_ssr_no_pdp` | 74.172 / 202.551 / 274.630 | 471.09 | 85.812 / 229.411 / 278.255 | 438.78 |
| `c = 50` | 150 | `3_pdp_only_internal` | 52.224 / 59.748 / 61.986 | 765.28 | 69.904 / 80.383 / 83.615 | 607.26 |
| `c = 50` | 150 | `4_nginx_auth_request_pdp_only` | 70.794 / 206.500 / 252.503 | 490.49 | 99.072 / 337.091 / 428.384 | 327.82 |
| `c = 50` | 150 | `5_full_nginx_pdp_ssr` | 89.005 / 324.670 / 371.604 | 375.37 | 110.996 / 403.462 / 465.667 | 282.76 |

## E. Independent Verification & Regression
- **4 Independent Agents (`Detection Methodology`, `Accessibility & Privacy`, `Security`, `Independent Verifier`):** All passed; recomputed all 8 sensitivity rows, 5 adversarial cases, and all 30 performance entries from `raw_latencies_ms` (within `0.001 ms` float-rounding tolerance on 5/30 entries).
- **Full `pytest` Suite:** **`57 passed, 0 skipped`** in `22.06s`.

## F. Reproducibility Commands
```powershell
python d:\captcha\experiments\validation\step3_7_2\run_s4_sensitivity_and_adversarial.py
python d:\captcha\experiments\validation\step3_7_2\run_fair_perf_isolation.py
python -m pytest -q d:\captcha\tests d:\captcha\experiments\a11y_cua_pilot\test_pilot.py
```


---

# Step 3.8: Production Implementation of S4 Rolling-Window GET Cadence

## A. Implementation Summary
- `pdp/app/store/base.py`: Added `get_req_timestamps: list[float] = field(default_factory=list)` to `SessionRecord` and deep-copied it in `SessionRecord.snapshot()`.
- `pdp/app/risk/engine.py`: Added S4 `GET` cadence parameters (`w_get_burst_cadence=0.45`, `get_rolling_window_seconds=10.0`, `get_rolling_min_samples=6`, `get_rolling_rps_limit=2.0`, `get_rolling_max_timestamps=64`) to `RiskConfig`, and `request_method`, `get_rolling_count`, `get_rolling_window_seconds` to `RiskEvaluationInput`. When `request_method == "GET"`, `ROLLING_GET_BURST_CADENCE` (`+0.45`) triggers only when `get_rolling_count >= 6` and `roll_rps > 2.0`, and `NO_BEHAVIOURAL_TELEMETRY` is omitted on `GET`. All `POST` / non-`GET` scoring, weights, thresholds, and disabled `SYNTHETIC_ZERO_VARIANCE_POINTER` remain unchanged.
- `pdp/app/routes/evaluate.py`: Enforced trusted-proxy validation on `X-Original-Method` (`_is_trusted_proxy`), defaulting untrusted, missing, or non-`GET` methods to `"POST"` strict scoring. Maintained server-side `time.monotonic()` GET timestamps pruned to 10.0s and capped at 64 entries inside `container.store.update(...)`.
- `tests/test_step3_8_s4_rolling_get.py`: Added 15 focused unit and FastAPI integration tests.
- `tests/test_step3_3_nginx_integration.py`: Updated burst step from `range(4)` to `range(6)` GETs so automated-UA + S4 `ROLLING_GET_BURST_CADENCE` (`0.50 + 0.45 = 0.95 >= 0.80`) triggers `403 BLOCK`.

## B. Live Validation Results (`experiments/validation/step3_8/step3_8_results.json`)
- **Legitimate 5-request GET burst (real Chrome, 10 independent sessions):** `10/10 ALLOW`, `0/10 VERIFY`, `0/10 BLOCK` (`mean_trial_ms = 188.98 ms`), down from `10/10` false `VERIFY` in Step 3.6.1.
- **Rapid 6-GET & 8-GET probes (`delay_s = 0.0`):** `probe_6get_rapid` returned `[200, 200, 200, 200, 200, 302]` (`triggered_verify = true`); `probe_8get_rapid` returned `[200, 200, 200, 200, 200, 302, 302, 302]` (`triggered_verify = true`).
- **Slow 6-GET probe (`delay_s = 0.65`):** `[200, 200, 200, 200, 200, 200]` (`triggered_verify = false`).
- **Concurrency Benchmark (`100` requests/level, `0` errors, `100% 200 OK`):**
  - `c = 1`: `239.94 rps`, `p50 = 3.74 ms`, `p95 = 5.91 ms`, `p99 = 7.46 ms`, `mean = 4.14 ms`
  - `c = 10`: `610.59 rps`, `p50 = 12.94 ms`, `p95 = 31.60 ms`, `p99 = 34.94 ms`, `mean = 15.37 ms`
  - `c = 50`: `455.48 rps`, `p50 = 93.25 ms`, `p95 = 142.42 ms`, `p99 = 151.91 ms`, `mean = 92.56 ms`

## C. Regression & Independent Review
- **Full `pytest` suite (`python -m pytest -q`):** `72 passed` (1 warning), `0 failed`, `0 skipped`.
- **Pilot tests (`python -m pytest experiments/a11y_cua_pilot/test_pilot.py -q`):** `3 passed` (1 warning).
- **Real Chrome E2E (`run_step3_3_nginx_chrome.py`):** E2E-1, E2E-2, E2E-3 passed.
- **Accessibility/Modality Matrix (`run_step3_4_matrix.py`):** A1–A6 passed; interleaved N=200 latency overhead `p50 = 2.284 ms` (`3.704 ms` direct vs `5.988 ms` NGINX+PDP).
- **4 Independent Agents (`Risk Engine Implementation Reviewer`, `Accessibility & Privacy Reviewer`, `Security Reviewer`, `Independent Verifier`):** All passed.


---

# Step 3.9: Challenge Lifecycle and Verification Validation

## A. Environment & Tools
- **OS:** Windows (`d:\captcha`)
- **Python / Pytest:** Python 3.12.10, `pytest 9.2.0`, `httpx`
- **Browser / Node:** Google Chrome (`C:\Program Files\Google\Chrome\Application\chrome.exe`), `Node.js v24.13.1`, `playwright-core` (CDP `Accessibility.getFullAXTree`)
- **Docker Stack:** `nginx-pep`, `pdp-service`, `ssr-app` (all healthy)

## B. Functional & Security Validation (`experiments/validation/step3_9/step3_9_results.json`)
- **Functional Lifecycle (5/5 passed):** Legitimate GET `200` (`ALLOW`), suspicious `GET` `302` -> `/_mw/challenge?next=/login&reason=verify`, challenge `200` with session-bound `csrf_token`, `POST /_mw/challenge/verify` `303` -> `/login` with rotated `_mw_sid`, subsequent request `200` (`VERIFIED_DISCOUNT` `-0.35`), old cookie rejected (`302`), failed challenge (`400`) keeps `verified=False` (`302`), and replay after rotation rejected (`401`).
- **Security Checks (8/8 passed):** Missing `Origin`/`Referer` (`403`), mismatched `Origin` (`403`), `Referer` fallback (valid `303` / invalid `403`), cross-session CSRF (`403`), tampered `_mw_sid` cookie (`401`), open-redirect & CR/LF/control-char payloads (`6/6` sanitized to `/`), cookie attributes (`HttpOnly; SameSite=Lax; Path=/`), and concurrent same-session verification (`6` concurrent submissions -> `1x 303` rotated, `5x 401`).
- **Defect Fixed:** Hardened `sanitize_next_url` in `pdp/app/routes/challenge.py` to reject ASCII control characters (`ord(ch) < 0x20 or ord(ch) == 0x7F`, including `\r`, `\n`, `\t`, `\0`) to `/`.

## C. Accessibility Validation (`experiments/validation/step3_9/step3_9_a11y_results.json`)
- **Keyboard & Focus:** `Tab` (`INPUT#human_confirm` -> `BUTTON[type=submit]`) and `Shift+Tab` (`human_confirm`), `outlineStyle: "auto"`, unchecked `Enter` blocked by `required`, `Space` + `Tab` + `Enter` restores `/login` (`pageErrors: []`).
- **Chrome CDP `Accessibility.getFullAXTree`:** `RootWebArea ("Security Verification")`, `main ("Quick Verification")`, `heading ("Quick Verification")`, `form ("Accessibility-friendly verification")`, `checkbox ("I am a human visitor and wish to proceed")`, `button ("Continue")`, `aria-live="polite"`.
- **Responsive / Zoom:** `320x568` and `640x400` (200% zoom) both report `noHorizontalOverflow: true`.
- **Limitation:** Real screen-reader testing (NVDA / Windows Narrator) was not performed; only Chrome CDP accessibility-tree inspection and keyboard automation were executed.

## D. Performance (`experiments/validation/step3_9/step3_9_results.json`)
- `get_challenge` (`n=30`): `p50 = 3.05 ms`, `p95 = 8.31 ms`, `p99 = 11.96 ms`, `mean = 3.74 ms`
- `post_verify_and_rotate` (`n=30`): `p50 = 45.91 ms`, `p95 = 52.57 ms`, `p99 = 54.70 ms`, `mean = 46.92 ms`
- `subsequent_verified_get` (`n=30`): `p50 = 4.41 ms`, `p95 = 5.39 ms`, `p99 = 5.53 ms`, `mean = 4.54 ms`
- `concurrent_20_independent_verifications` (`n=20`): `20/20` HTTP `303`, `p50 = 59.60 ms`, `p95 = 65.77 ms`, `p99 = 65.81 ms`

## E. Regression & Independent Verification
- **`python -m pytest -q`:** `75 passed` (1 `anyio` warning).
- **`python -m pytest experiments/a11y_cua_pilot/test_pilot.py -q`:** `3 passed` (1 `anyio` warning).
- **4 Independent Agents (`Challenge Security Reviewer`, `Accessibility Reviewer`, `Detection and Session-State Reviewer`, `Independent Verifier`):** All completed and verified artifacts, tests, and scope.


---

# Step 3.9.1: Challenge Abuse and Atomicity Hardening

## A. Atomicity & Single-Process Boundary
- **Atomic Rotation (`SessionStore.rotate_if_present`, `InMemoryTTLSessionStore.rotate_if_present`):** Under `self._lock` (`threading.RLock`), verifies `old_sid` exists, is not expired (`now < expires_at`), and is not revoked before deleting `old_sid`, creating `new_sid`, and setting `verified=True`. Eliminates the `get` -> `await` -> `rotate` TOCTOU double-consume race in `POST /_mw/challenge/verify`.
- **Deployment Boundary:** Explicitly **single-process only**. Multi-worker or multi-replica PDP deployments require a shared atomic store (e.g., Redis) for both `rotate_if_present` and distributed rate-limit counters.

## B. Configurable Privacy-Preserving Rate Limits (`PDPSettings`)
- `challenge_rate_window_seconds = 60` (`1..3600`)
- `challenge_session_get_limit = 10` (`1..1000`, session-bound on `GET /_mw/challenge`)
- `challenge_session_fail_limit = 5` (`1..1000`, session-bound on failed `POST /_mw/challenge/verify`)
- `challenge_global_new_session_limit = 120` (`1..100000`, global `deque(maxlen=limit)` safeguard when `sid is None` on `GET /_mw/challenge`)
- `challenge_global_dispatch_limit = 300` (`1..100000`, global `deque(maxlen=limit)` safeguard on `GET /api/v1/challenge/dispatch`)
- Exceeding any limit returns HTTP `429` with `Retry-After` (`>= 1`s) and automatically recovers when the sliding window expires. Zero raw IPs, fingerprints, or unbounded dictionaries.

## C. Verification & Regression Results
- **`python -m pytest tests/test_step3_9_1_challenge_hardening.py -v`:** `7 passed` (`1` `anyio` warning).
- **`python -m pytest -q`:** `82 passed` (`1` `anyio` warning).
- **`python -m pytest experiments/a11y_cua_pilot/test_pilot.py -q`:** `3 passed`.
- **Real Chrome (`run_step3_3_nginx_chrome.py` & `run_step3_9_a11y.py`):** E2E-1/2/3 and Chrome CDP AX-tree / keyboard / 200%-zoom checks passed.
- **Live NGINX+PDP (`experiments/validation/step3_9_1/step3_9_1_live_results.json`):**
  - `concurrent_same_session_8`: `1`×`303`, `7`×`401` (`passed: true`)
  - `repeated_failed_submissions_6`: `[400, 400, 400, 400, 400, 429]`, `retry_after: "60"` (`passed: true`)
  - `session_challenge_get_flood_11`: `10`×`200` + `1`×`429`, `retry_after: "60"` (`passed: true`)
- **4 Independent Agents (`Challenge Atomicity and Concurrency`, `Abuse and Rate-Limit Security`, `Accessibility and Privacy`, `Independent Verifier`):** All passed.
