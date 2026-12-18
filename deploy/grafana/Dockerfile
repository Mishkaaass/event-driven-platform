# Same pinned vendor development snapshot already exercised by Repo 3.
# Not a stable release; the exact final runtime must pass this lab's scans.
FROM grafana/grafana:nightly@sha256:101f7a7c3ae6f79f802034cdde8bf1e04ada7761a2bbf81e2d688b17030e830d AS vendor
FROM grafana/grafana:nightly-distroless-slim@sha256:fdf5e82694fe3900542d2846a5038bbc670c6952b83d9ab052b238a8c856af43
COPY --from=vendor --chown=472:0 /usr/share/grafana/data/plugins-bundled/prometheus/ /usr/share/grafana/data/plugins-bundled/prometheus/
USER 472:0
