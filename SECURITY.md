# Security policy

This repository is an isolated educational lab, not a production deployment or a
security certification. Do not expose its ports to another machine, place real
company data in the events, or copy a production kubeconfig, token, key or AWS
credential here. Use only your own local Docker engine and test accounts.

Report a vulnerability privately to the repository owner through GitHub private
vulnerability reporting if enabled; otherwise request a private contact without
posting exploitation details or credentials publicly.

## Security boundaries

- All three published ports bind to IPv4 loopback. Kafka and PostgreSQL have no
  published ports; their networks are internal and separate. Kafka uses plaintext
  on the dedicated event network. It has no TLS/SASL or Kafka ACL enforcement in
  this version; trusted local Docker administrators and sibling services are
  inside the lab trust boundary. Docker access is root-equivalent on many hosts.
- The Studio uses a generated bearer token, separate DB roles and random DB /
  Grafana passwords. Runtime state is excluded from Git and build contexts; POSIX
  file permissions are checked. Authorized Docker inspection can reveal runtime
  environment variables. Windows users must ensure the lab folder is private.
- App/worker containers are non-root, read-only, no-new-privileges, all capabilities
  dropped. PostgreSQL's upstream entrypoint uses root for initialization and drops
  privileges; Kafka/Grafana/Prometheus have their own upstream runtime contracts.
- The launcher checks the resolved Compose configuration and dedicated resources.
  Do not invoke arbitrary Compose overrides or alter generated state. No Docker
  socket mounts, host network, privileged containers or destructive cleanup.
- API validates bounded schema, strict event types and fixed service names. Invalid
  input is not reflected in validation responses or stored raw in DLQ. Browser
  writes require explicit bearer auth; no CORS or browser storage; CSP protects
  local UI. Health and aggregate metrics are intentionally readable on loopback.
- CI actions are commit-pinned and PR jobs have read permissions. Publication is
  opt-in on protected main, with candidate digest scans, real integration, SBOM
  and provenance before immutable SHA tag promotion. Scanner failures block.
- Upstream Kafka, PostgreSQL, Python, Prometheus and Grafana images use fixed
  registry digests. Kafka and PostgreSQL receive distribution package updates;
  Grafana uses a documented, verified and digest-pinned 13.1 OSS source build. Each CI run scans the actual locally built images.
  Direct Python dependencies are version-pinned; a full hashed dependency lock is
  a further reproducibility improvement. All unresolved critical and fixable high image
  vulnerabilities fail the pipeline. Unfixed highs remain visible, not certified safe.
- The one-shot crash drill can only mark a server-generated synthetic event for
  the analytics group. Its arm expires after 120 seconds, is consumed atomically
  with the DB projection, and cannot specify commands, real deployments or host
  processes. The worker intentionally exits only before its offset commit;
  Docker's bounded restart policy recovers it. Never use this in production.
- Startup checks the local project ownership and actual host-port mappings.
  A private operation lock prevents parallel launcher mutations. The API bounds
  request bodies and total body-read time and rejects foreign mutation origins.
  The direct CLI producer has only the internal event network, no DB credentials.
  See [image sources](docs/IMAGE_SOURCES.md) and [schema versioning](docs/SCHEMA_EVOLUTION.md).

## Production gap

Single broker and single database, no HA, no TLS/ACLs, no backup/restore proof,
no enterprise identity or rate-limiting gateway, and no guaranteed end-to-end
exactly-once behavior. A successful broker acknowledgment is not a guarantee of
survival after loss of the only broker or retention expiry. Harden and test
separately for any real deployment; never reuse the local credentials.


## Exact Grafana fixed-status review

The shared source build passed both integration suites in run 50633125205.
The two specific Tempo findings are reviewed as already fixed in the exact
embedded revision; the raw scan reports are retained. This local review is
bound to the published binary digest, full filesystem layers, upstream
revision, module version, severity and advisory IDs. Any other unresolved
blocking finding or scan failure remains blocking. No unsigned-plugin
allowance or global CVE exclusion is used. See [image sources](docs/IMAGE_SOURCES.md).
