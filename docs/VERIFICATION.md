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
