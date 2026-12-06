# Verification record — standalone learning workspace

## Prior runtime evidence

The supplied local Linux/amd64 integration transcript for the v2 source plus
its tmpfs fix reported `ALL REAL INTEGRATION CHECKS PASSED`. It verified real
Kafka ordering/offsets, both independent workers, pause/recovery and actual
Prometheus alert resolution, replay deduplication, DLQ evidence, a DB-commit /
offset-commit process crash and actual Docker restart counter, a separate
producer, worker stop/start and a Grafana Prometheus query. This is evidence
from the previous runtime, not a hosted GitHub CI result for this revision.

## Redesigned workspace and Event Explorer regression

| Check | Result |
| --- | --- |
| Local Python tests (unit, API, schema, worker, producer, launcher, policy) | 66 passed; 3 browser tests opt-in |
| Chromium offline fixture, including manual controls and all five guided experiments | 3 passed; deterministic test doubles through actual ASGI API |
| Desktop visual review, long explorer table, modal metadata, paging, keyboard/focus, refresh and outage, mobile overflow, logout data clearing, failure path | Passed in fixture browser |
| Actual loopback Chromium navigation in build environment | Blocked by environment policy; not a passing HTTP/CSP browser run |
| Real Kafka/DB browser experiment suite and fresh Docker integration | Requires running the redesigned source on a local engine or hosted CI |
| Dependency and image scans, protected GitHub main, publishing | Require GitHub CI/CD and explicit publication |

The redesign does not modify event schema, worker logic, PostgreSQL schema,
Kafka group IDs or data volumes. The known Compose tmpfs fix is included.
The browser fixture is explicitly not a live Kafka/DB run. Hosted CI uses
normal HTTP Chromium navigation, not the offline fixture bridge. It exercises
all five guided experiments after the real terminal integration suite. Browser
proof uses exact event IDs, durable counts, broker offsets and worker state;
actual Docker restart and native alert evidence remain in the terminal verifier.

The build environment has no Docker engine. No claim of renewed real integration,
current vulnerability scan results or production certification is made here.

The Event Explorer update is frontend-only. The real browser verifier now checks
that the visible dialog contains exactly the acknowledged event envelope and
original partition/offset, remains open over a poll, filters correctly, and
replays the same ID with both real duplicate counters increasing and unique
counts unchanged. It then runs all five guided experiments. These assertions
are prepared for local/hosted live execution; the isolated browser fixture
results are not a substitute. The prior local runtime did not test the new
inspector.


## V4.1 — live acceptance follow-up

The user-supplied V4 Ubuntu 26.04 / amd64 transcript reports all real terminal
integration checks passing. The actual installed Chrome browser also passed
Event Explorer Inspect, refresh, filter, Replay and both consumer duplicate
checks against real Kafka/PostgreSQL. The guided-browser suite then stopped
at the verifier's JavaScript string predicate: strict CSP rejected nested eval.
This was reproduced with the real Chromium engine under `script-src 'self'`.
The test now waits for terminal status using locator text matching and checks
that it is `Verified`, not merely a completed failure. The strict-CSP regression
covers both terminal outcomes. No application code, security policy, runtime
credentials, database schema or volumes were changed for this fix.
Full live guided-browser acceptance and GitHub security/delivery gates must
still be completed; do not treat the earlier partial browser run as a pass.

## First hosted CI and remediation

The initial main run ([47701586344](https://github.com/Mishkaaass/event-driven-platform/actions/runs/47701586344))
passed Python tests, dependency scanning, secret scanning and API/browser tests.
Code quality failed on Ruff diagnostics. Both container security and Kafka
integration stopped at the image scan, before the integration stack started.
The vendor Kafka 4.4.0 image contained fixable high findings CVE-2026-106451,
CVE-2026-108106 and CVE-2026-93451 in compression libraries. The remediation
uses the official 4.3.2 maintenance release, fixes lint diagnostics and guards
against reusing old Kafka state. All seven checks must still pass on this
revision before publishing. No scanner policy or branch protection is relaxed.

## Hosted protected-branch baseline — 2026-12-06

[PR #5](https://github.com/Mishkaaass/event-driven-platform/pull/5) at `ac43a1e8b6da24b0a7fee7cebabed26206d7564e` completed [CI run 47702660040](https://github.com/Mishkaaass/event-driven-platform/actions/runs/47702660040) successfully: seven required jobs passed. GitHub merged it into protected main as `cf642363b964ac0f46824e2dd00f4556bd515646`.

| Check | Observed result |
| --- | --- |
| Code quality | Ruff passed; Bandit reported no issues at configured threshold |
| Python tests | 69 passed, 4 opted-out browser tests, 2 warnings; separate browser gate passed |
| Dependency / secret security | Both required jobs passed |
| Runtime images | All 5 exact image IDs passed Trivy release policy; Debian scan still reported 47 HIGH, no CRITICAL, on the application image, not classified as fixable under that gate |
| Real integration | All integration checks passed: ordered offsets, independent groups, lag and alert firing/resolution, deduplication, DLQ, actual crash and Docker restart, direct producer, outage recovery, Grafana query |
| Live browser | Event Explorer, replay, all five guided experiments, mobile width and disconnect checks passed |
| Publication | Skipped; not evidence of a promoted GHCR image or release |

These results supersede the earlier pending hosted checks for that specific source revision. They do not establish fresh results for future commits. The unfixed highs must remain visible and be reassessed when patched base images become available; this is not a vulnerability-free certification. Windows and macOS runtime coverage remains unverified independently. Check the latest main CI and release evidence before trusting new builds.
