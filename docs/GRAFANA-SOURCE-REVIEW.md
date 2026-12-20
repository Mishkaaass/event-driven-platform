# Grafana source and vulnerability review

This research branch tests a rebuilt OSS maintenance candidate from Grafana
commit `e63407660e05599dab9b5226842a47d8ce9af7f0`. The first build
succeeded but raw Trivy reports still flagged two Tempo advisories:
CVE-2026-21728 and CVE-2026-28377.

The embedded Go dependency is `github.com/grafana/tempo` at
`v1.5.1-0.20260427112133-525d1bab07e0`. The version is a Go pseudo-version,
not a Tempo server release. Both upstream patches are ancestors of that exact
commit and their fixed source blobs remain present.

- [Upstream query-limit fix](https://github.com/grafana/tempo/commit/650eb1985a0776789c8564122990f588a742356f)
- [Upstream S3 key-redaction fix](https://github.com/grafana/tempo/commit/bb8ca663db34a0980c9758b40d918fda3b4dbec3)
- [Exact dependency source](https://github.com/grafana/tempo/tree/525d1bab07e0257b7b9dc73189eaa6b9d32059e8)
- [Trivy discussion with maintainer explanation](https://github.com/aquasecurity/trivy/discussions/11832)
- [Go pseudo-version documentation](https://go.dev/ref/mod#pseudo-versions)

The candidate-specific gate proves both fixes through the upstream Git
compare API and exact source blobs, verifies the module checksum embedded in
the actual Grafana binary, and locks the image filesystem layers and binary
SHA-256. Raw reports are retained. Only these two HIGH findings at this
exact module version in the exact Grafana Go binary may receive a locally
reviewed fixed disposition. All other critical and fixable high findings,
scanner failures, changed binary bytes, changed filesystem, or changed
module identities remain blocking. This is an evidence-scoped policy
decision, not an upstream signed VEX statement, a generic CVE ignore list,
or a claim that the raw Trivy report contains zero findings.

Both isolated portfolio stacks must pass their original runtime tests with
that exact image. Nothing is promoted to main automatically. The current
candidate is Linux/amd64; other architectures need separate validation.
