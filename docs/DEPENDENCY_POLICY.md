# Dependency maintenance and compatibility policy

The lab uses explicit dependency versions, digest-pinned base images and commit-pinned GitHub Actions. Dependabot remains enabled for pip, Docker and Actions. Patch and digest updates still require the same seven checks; no automatic unreviewed merge, vulnerability exceptions or bypass of branch rules.

## Reviewed runtime series

| Component | Stable lab baseline | Why upgrades need review |
| --- | --- | --- |
| Python application image / CI | 3.14 | A new Python minor version changes the interpreter ABI and available wheels. Update CI and containers together and repeat all tests and scans. |
| PostgreSQL | 18.x | A new major version cannot be assumed compatible with existing database files. Require a backup/restore or tested pg_upgrade plan, rollback strategy and fresh integration. |
| Kafka | 4.3.x | Moving between broker release series requires explicit compatibility review, runtime marker, volume protection and full broker/consumer tests. |
| Browser test tooling | One Playwright pin in requirements-dev.txt | Both browser and live integration CI install the same requirements; no separate hard-coded browser version. |

The Docker Dependabot configuration defers routine Python minor/major, PostgreSQL major, and Kafka minor/major **version updates**. Review new runtime series in dedicated migration PRs. Security findings are still reviewed through current Trivy, dependency audits and available GitHub alerts. Never defer a fixable blocking vulnerability simply to keep the old series: if a compatible patch is unavailable, review a new supported series or block release. No scanner suppression is introduced.

## Initial dependency PR decisions

- [#1](https://github.com/Mishkaaass/event-driven-platform/pull/1) — defer Python 3.15; isolated Dockerfile bump does not update CI or verify interpreter/wheel compatibility.
- [#2](https://github.com/Mishkaaass/event-driven-platform/pull/2) — defer PostgreSQL 19; an image tag change is not a database migration.
- [#3](https://github.com/Mishkaaass/event-driven-platform/pull/3) — include FastAPI 0.165.1 in the coordinated maintenance change and require all gates.
- [#4](https://github.com/Mishkaaass/event-driven-platform/pull/4) — include Playwright 1.65.3 in the same maintenance change and remove the duplicate CI pin so real and fixture browser tests agree.

The last two changes are accepted only once their replacement PR passes all required gates and merges. The older PR results do not establish that those updates are unsafe; they shared the failed original security baseline.

## Review checklist

1. Read the proposed diff and upstream release notes; confirm the intended package and immutable pin.
2. Review image/library scan findings and dependency compatibility.
3. Run all seven CI gates and inspect actual results on the exact PR head.
4. Preserve existing learner state, volumes and credentials; require a separately tested migration for incompatible data formats.
5. Merge through protected main, verify its new CI run, and only then consider candidate publication.

Do not edit generated `.lab` state or suppress security findings to make a dependency PR green.
