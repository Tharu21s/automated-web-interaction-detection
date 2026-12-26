\# Privacy-Aware Adaptive Middleware for Automated Web Interaction Detection



A privacy-aware middleware system designed to detect and manage potentially automated web interactions using behavioural signals, request patterns, and adaptive risk-based decision-making.



The system aims to reduce unwanted automated interactions while minimizing unnecessary friction for legitimate users and respecting user privacy.



\## 1. Overview



Traditional bot detection systems often depend on intrusive tracking, browser fingerprinting, or interactive CAPTCHA challenges.



This project explores an alternative approach using passive behavioural analysis and request-level signals to evaluate automation risk.



The middleware operates between clients and web applications, analysing interaction patterns and assigning a risk score to incoming requests.



Based on the calculated risk, requests are handled through three possible decisions:



\- \*\*ALLOW:\*\* Request proceeds normally.

\- \*\*VERIFY:\*\* Additional verification is required.

\- \*\*BLOCK:\*\* Request is denied according to the configured automation-risk policy.



Importantly, the system identifies potentially automated behaviour rather than claiming that every flagged interaction is definitively a bot.



\## 2. Objectives



\- Detect potentially automated web interactions using passive signals.

\- Minimize unnecessary CAPTCHA challenges.

\- Implement adaptive, risk-based request handling.

\- Preserve user privacy by avoiding unnecessary collection of identifiable behavioural data.

\- Support legitimate users without relying on intrusive tracking.

\- Provide monitoring, metrics, and event visibility through a dashboard.



\## 3. System Architecture



The project follows a Policy Enforcement Point (PEP) and Policy Decision Point (PDP) architecture.



\### Architecture Components



| Component | Technology | Responsibility |

|---|---|---|

| Reverse Proxy / PEP | NGINX | Intercepts requests and enforces decisions |

| Decision Engine / PDP | FastAPI | Evaluates request risk and returns decisions |

| Web Application | Flask | Provides the application and monitoring dashboard |

| Behaviour Collector | JavaScript | Collects privacy-conscious behavioural signals |

| Storage | SQLite | Persists metrics and monitoring data |

| Deployment | Docker | Runs the system as containerized services |



\### Request Flow



1\. A client sends a request to the web application.

2\. NGINX intercepts the incoming request.

3\. Relevant request information and available behavioural signals are forwarded for evaluation.

4\. FastAPI calculates the automation risk score.

5\. The PDP returns an ALLOW, VERIFY, or BLOCK decision.

6\. NGINX enforces the returned policy.

7\. Metrics and events are made available through the monitoring dashboard.



\## 4. Detection Methodology



The system combines multiple signals instead of depending on a single detection technique.



\### Request-Based Signals



\- Automated User-Agent patterns.

\- High request frequency.

\- Repeated GET request bursts.

\- Unusually fast form submissions.

\- Missing behavioural telemetry where expected.

\- High HTTP error ratios.



\### Behavioural Signals



The JavaScript collector extracts aggregated behavioural indicators:



| Signal | Description |

|---|---|

| `vel\_var` | Pointer velocity variation |

| `curv\_ent` | Pointer curvature entropy |

| `pause\_ratio` | Ratio of pauses during interaction |

| `scroll\_cadence` | Scroll interaction cadence |

| `key\_int\_var` | Keyboard inter-key interval variation |

| `evt\_count` | Behavioural event count |

| `dwell\_ms` | Time spent on the page |



Raw pointer coordinates and individual event timestamps are not retained as behavioural metrics.



\## 5. Risk Scoring



The PDP uses weighted detection signals to calculate an automation-risk score.



\### Example Detection Weights



| Detection Signal | Risk Weight |

|---|---:|

| Automated User-Agent | +0.50 |

| Rolling GET Burst Cadence | +0.45 |

| High Request Cadence | +0.35 |

| Missing Behavioural Telemetry | +0.20 |

| Instant Submission | +0.30 |

| High HTTP 4xx Ratio | +0.25 |

| Trap Triggered | +0.85 |

| Verified User Discount | -0.35 |



The score is bounded between 0 and 1.



\### Decision Thresholds



| Risk Score | Decision | HTTP Behaviour |

|---|---|---|

| Below 0.45 | ALLOW | Normal request handling |

| 0.45 to below 0.80 | VERIFY | Verification required |

| 0.80 and above | BLOCK | HTTP 403 |



For browser-based verification, NGINX can redirect the client to the configured verification flow.



These thresholds and weights are configurable policy choices rather than universal indicators of automation.



\## 6. Privacy-Preserving Design



Privacy is a central design consideration.



The system incorporates the following measures:



\- No storage of raw pointer coordinates.

\- No storage of raw behavioural event timestamps as metrics.

\- No unnecessary storage of raw IP addresses or User-Agent values in metrics.

\- HMAC-based session identification.

\- Daily-salted client hashing.

\- Aggregated behavioural measurements.

\- Limited event retention.

\- No cursor perturbation.

\- No proof-of-work challenges.

\- No image or audio CAPTCHA dependency.



The system follows a privacy-conscious approach to detecting potentially automated interactions while reducing unnecessary collection of personal information.



\## 7. Verification and Protection Mechanisms



The middleware incorporates several protection mechanisms:



\- Request rate limiting.

\- Verification attempt limits.

\- Session-based challenge limits.

\- Atomic session token rotation.

\- Hidden honeypot field detection.

\- Configurable PDP timeout handling.

\- Different failure policies for safe and sensitive requests.



\### Failure Handling



The system uses different fallback behaviours depending on request type.



\- Ordinary GET requests can fail open if the PDP becomes unavailable.

\- Sensitive operations such as POST/login requests can fail closed.



This helps balance application availability with security requirements.



\## 8. Monitoring Dashboard



The Flask dashboard provides visibility into middleware activity.



It supports monitoring of:



\- Total requests.

\- ALLOW, VERIFY, and BLOCK decisions.

\- Verification activity.

\- Failed verification attempts.

\- Rate-limited requests.

\- Honeypot activity.

\- Recent security events.

\- Persistence health.

\- Active session estimates.



Metrics persistence is implemented using SQLite.



The system also supports a degraded or disabled persistence state rather than silently assuming that metrics are always being stored successfully.



\## 9. Technology Stack



\*\*Backend\*\*

\- Python

\- FastAPI

\- Flask



\*\*Frontend\*\*

\- HTML

\- CSS

\- JavaScript



\*\*Infrastructure\*\*

\- NGINX

\- Docker

\- Docker Compose



\*\*Database\*\*

\- SQLite



\*\*Testing\*\*

\- Pytest

\- Playwright



\## 10. Testing and Validation



The project has undergone multiple rounds of implementation testing and validation.



Selected recorded results:



| Validation Stage | Result |

|---|---:|

| Initial validation suite | 57 tests passed |

| Dashboard route validation | 90 tests passed |

| Persistence and middleware validation | 98 tests passed |

| Additional pilot scenarios | 3 passed |



The project also includes browser-based testing and scenario-driven validation covering:



\- Legitimate browsing.

\- Automated request patterns.

\- Verification workflows.

\- Blocking behaviour.

\- Honeypot detection.

\- Rate limiting.

\- PDP failure handling.

\- Metrics persistence and recovery.



These results represent recorded development-stage test runs, not a claim of production-scale validation.



\## 11. Project Structure



The repository is organized around the following primary components:



```text

automated-web-interaction-detection/

│

├── nginx/

│   └── Reverse proxy and enforcement configuration

│

├── pdp/

│   └── FastAPI decision engine

│

├── ssr-app/

│   └── Flask application and dashboard

│

├── tests/

│   └── Automated validation tests

│

├── docker-compose.yml

│

└── README.md

```



Refer to the individual directories for implementation details.



\## 12. Running the Project



\### Prerequisites



\- Docker

\- Docker Compose

\- Git



\### Clone the Repository



```bash

git clone https://github.com/Tharu21s/automated-web-interaction-detection.git

```



```bash

cd automated-web-interaction-detection

```



\### Configure Environment



Refer to the environment template:



```text

pdp/.env.example

```



Create your local environment configuration and replace placeholder secrets with securely generated values.



Do not commit actual secrets.



\### Start the Application



```bash

docker compose up --build

```



The configured services include:



| Service | Address |

|---|---|

| NGINX PEP | http://localhost:8080 |

| FastAPI PDP | http://localhost:8000 |

| Flask Dashboard | http://localhost:5000 |



Actual availability depends on the configured Docker services and application health.



\## 13. Future Improvements



Potential future enhancements include:



\- Redis-backed distributed session management.

\- Extended SPA and REST API integration.

\- Larger-scale legitimate-user and automation benchmarking.

\- Further accessibility and fairness evaluation.

\- Improved adaptive risk calibration.

\- Extended monitoring and reporting.



\## 14. Research and Design Considerations



The project explores privacy-aware automation detection through passive behavioural analysis.



An important design principle is:



\*\*Absence of expected behavioural evidence is not, by itself, evidence of automation.\*\*



The system therefore considers multiple signals and configurable policies rather than treating a single missing signal as definitive proof of automated activity.



\## 15. Author



\*\*Tharun S\*\*



GitHub: https://github.com/Tharu21s



Project Repository: https://github.com/Tharu21s/automated-web-interaction-detection



\---



\*This project is developed as an academic final-year project exploring privacy-aware detection and mitigation of automated web interactions.\*

