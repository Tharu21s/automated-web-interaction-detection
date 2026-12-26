# Privacy-Aware Automated Web Interaction Detection

**A Privacy-Aware Adaptive Middleware for Detecting and Managing Automated Web Interactions**

An adaptive middleware system that identifies potentially automated web interactions through passive behavioural analysis and HTTP request patterns. It applies risk-based decisions to allow legitimate traffic, request verification when necessary, and block interactions that violate configured automation-risk policies.

---

## Overview

Traditional bot detection systems often rely on intrusive browser fingerprinting, persistent tracking, or interactive CAPTCHA challenges.

This project explores an alternative approach using passive behavioural signals and request-level analysis to evaluate automation risk while minimizing unnecessary user friction and data collection.

The system operates as middleware between clients and web applications, combining multiple detection signals into a risk score. Based on the score, each request receives one of three policy decisions:

- **ALLOW** – Request is permitted.
- **VERIFY** – Additional verification is required.
- **BLOCK** – Request is denied according to the configured risk policy.

The system identifies suspicious automation patterns; a risk-based decision does not necessarily establish that a client is definitively a bot.

## Key Features

- Passive behavioural analysis using JavaScript telemetry.
- HTTP request-pattern and cadence analysis.
- Weighted, multi-signal automation-risk scoring.
- Three-level ALLOW / VERIFY / BLOCK policy enforcement.
- NGINX-based reverse proxy and request enforcement.
- FastAPI-based Policy Decision Point (PDP).
- Flask-based application and monitoring dashboard.
- HMAC-based session identification.
- Privacy-conscious telemetry collection.
- Honeypot-based automation signal detection.
- Request and verification rate limiting.
- SQLite-based metrics persistence.
- Configurable failure handling and timeouts.
- Docker-based deployment.

## System Architecture

The architecture follows the **Policy Enforcement Point (PEP) and Policy Decision Point (PDP)** model.

```text
                 CLIENT / BROWSER
                        |
                        v
               +----------------+
               |      NGINX     |
               |      PEP       |
               +----------------+
                        |
              Request Evaluation
                        |
                        v
               +----------------+
               |     FastAPI    |
               |      PDP       |
               +----------------+
                        |
                 Risk Evaluation
                        |
                        v
               +----------------+
               | Policy Decision|
               +----------------+
                  /     |     \
                 /      |      \
             ALLOW    VERIFY   BLOCK
                |       |       |
                v       v       v
             Forward  Challenge Deny
             Request  Flow      Request

                        |
                        v
               +----------------+
               |   Flask App    |
               |   Dashboard    |
               +----------------+
                        |
                        v
               +----------------+
               |     SQLite     |
               | Metrics Store  |
               +----------------+
```

### Architecture Components

| Component | Technology | Responsibility |
|---|---|---|
| Policy Enforcement Point | NGINX | Intercepts requests and enforces PDP decisions |
| Policy Decision Point | FastAPI | Evaluates risk and determines request policy |
| Web Application | Flask | Provides the application and monitoring dashboard |
| Behaviour Collector | JavaScript | Collects aggregated behavioural indicators |
| Metrics Storage | SQLite | Persists monitoring metrics and events |
| Containerization | Docker Compose | Runs the application services |

## Detection Methodology

The detection engine combines HTTP-level signals and behavioural indicators rather than depending on a single characteristic.

### 1. Request-Based Signals

| Detection Signal | Description | Risk Weight |
|---|---|---:|
| `AUTOMATED_UA` | Recognized automated User-Agent patterns | +0.50 |
| `ROLLING_GET_BURST_CADENCE` | Repeated GET requests within a short time window | +0.45 |
| `HIGH_REQUEST_CADENCE` | Unusually high request frequency | +0.35 |
| `NO_BEHAVIOURAL_TELEMETRY` | Missing expected telemetry for applicable requests | +0.20 |
| `INSTANT_SUBMISSION` | Form submission below the configured time threshold | +0.30 |
| `HIGH_4XX_RATIO` | Elevated HTTP 4xx response ratio | +0.25 |
| `TRAP_TRIGGERED` | Honeypot interaction detected | +0.85 |
| `VERIFIED_DISCOUNT` | Risk reduction following successful verification | -0.35 |

These weights represent configured policy values and are not universal measures of automation.

### 2. Behavioural Telemetry

The JavaScript collector extracts aggregated behavioural indicators.

| Metric | Description |
|---|---|
| `vel_var` | Pointer velocity variation |
| `curv_ent` | Pointer curvature entropy |
| `pause_ratio` | Interaction pause ratio |
| `scroll_cadence` | Scroll interaction cadence |
| `key_int_var` | Keyboard inter-key interval variation |
| `evt_count` | Behavioural event count |
| `dwell_ms` | Page dwell duration |

The system uses derived behavioural indicators rather than retaining raw pointer-coordinate streams as metrics.

### 3. Risk-Based Decision Engine

The PDP calculates a bounded risk score between 0 and 1.

| Risk Score | Decision | Enforcement |
|---|---|---|
| `< 0.45` | ALLOW | Request proceeds |
| `0.45 – < 0.80` | VERIFY | Verification required |
| `>= 0.80` | BLOCK | HTTP 403 |

For browser-based verification, the middleware can redirect clients to the configured verification flow.

## Privacy-Preserving Design

Privacy is a core design consideration throughout the middleware.

Implemented measures include:

- No retention of raw pointer coordinates as behavioural metrics.
- No raw IP addresses or User-Agent values in aggregate metrics.
- HMAC-based session identification.
- Daily-salted client hashing.
- Aggregated behavioural measurements.
- Bounded recent-event retention.
- No cursor perturbation.
- No dependency on image or audio CAPTCHA challenges.
- No proof-of-work challenge mechanism.

**Design principle:**

> Absence of expected behavioural evidence is not, by itself, evidence of automation.

Missing behavioural signals are considered within the broader configured risk policy rather than treated as definitive proof of automated activity.

## Security and Resilience

The middleware incorporates multiple safeguards:

- Session-based request limits.
- Verification attempt limits.
- New-session creation limits.
- Verification dispatch limits.
- Atomic session-token rotation.
- Hidden honeypot field detection.
- Configurable PDP evaluation timeout.
- HMAC-protected session mechanisms.
- Token-protected metrics access.

### Failure Handling

Different request types use different failure policies:

| Request Type | PDP Unavailable Behaviour |
|---|---|
| Ordinary GET requests | Fail-open |
| Sensitive POST/login requests | Fail-closed |

This approach balances application availability with protection of sensitive operations.

## Monitoring Dashboard

The Flask dashboard provides visibility into middleware decisions and operational activity.

It includes:

- Total request count.
- ALLOW / VERIFY / BLOCK distribution.
- Verification activity.
- Successful and failed verification attempts.
- Rate-limited requests.
- Honeypot activity.
- Recent security events.
- Active-session estimates.
- Metrics persistence health.

SQLite provides persistent storage for monitoring metrics, with explicit persistence health states.

## Technology Stack

| Category | Technologies |
|---|---|
| Programming Language | Python, JavaScript |
| Backend Frameworks | FastAPI, Flask |
| Reverse Proxy | NGINX |
| Frontend | HTML, CSS, JavaScript |
| Database | SQLite |
| Containerization | Docker, Docker Compose |
| Testing | Pytest, Playwright |
| Version Control | Git, GitHub |

## Project Structure

```text
automated-web-interaction-detection/
│
├── nginx/
│   └── NGINX PEP configuration
│
├── pdp/
│   └── FastAPI decision engine
│
├── ssr-app/
│   └── Flask application and dashboard
│
├── tests/
│   └── Automated test cases
│
├── docker-compose.yml
│
└── README.md
```

*The directory descriptions are conceptual; refer to the repository for the complete implementation structure.*

## Installation and Setup

### Prerequisites

- Git
- Docker
- Docker Compose

### 1. Clone the Repository

```bash
git clone https://github.com/Tharu21s/automated-web-interaction-detection.git
```

### 2. Navigate to the Project

```bash
cd automated-web-interaction-detection
```

### 3. Configure Environment Variables

Refer to:

```text
pdp/.env.example
```

Create the required local environment configuration and replace placeholder secrets with securely generated values.

Do not commit real credentials or secret tokens.

### 4. Build and Start Services

```bash
docker compose up --build
```

### 5. Access the Services

| Service | Local Address |
|---|---|
| NGINX PEP | http://localhost:8080 |
| FastAPI PDP | http://localhost:8000 |
| Flask Dashboard | http://localhost:5000 |

Actual routes and availability depend on the application configuration.

## Testing and Validation

The project has undergone multiple rounds of automated testing and scenario-based validation.

Selected recorded results:

| Validation Area | Result |
|---|---:|
| Initial validation suite | 57 tests passed |
| Dashboard route validation | 90 tests passed |
| Persistence and middleware validation | 98 tests passed |
| Additional pilot scenarios | 3 passed |

Validation scenarios include:

- Legitimate browser interactions.
- Automated request patterns.
- Risk-score evaluation.
- ALLOW / VERIFY / BLOCK enforcement.
- Verification workflows.
- Honeypot detection.
- Request rate limiting.
- PDP timeout and failure handling.
- SQLite persistence and recovery.

These are recorded development-stage test results and do not represent production-scale certification.

## Future Enhancements

Potential areas for further development:

- Redis-backed distributed session management.
- Extended SPA and REST API integration.
- Larger-scale automation benchmarking.
- Further accessibility and fairness evaluation.
- Improved adaptive risk calibration.
- Expanded monitoring and analytics.
- Extended performance testing.

## Project Information

**Project:** Privacy-Aware Adaptive Middleware for Automated Web Interaction Detection

**Author:** Tharun S

**GitHub:** [Tharu21s](https://github.com/Tharu21s)

**Repository:** [automated-web-interaction-detection](https://github.com/Tharu21s/automated-web-interaction-detection)

---

*An academic final-year project exploring privacy-aware detection and risk-based mitigation of automated web interactions.*
