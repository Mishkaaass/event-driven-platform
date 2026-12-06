# Same pinned vendor development snapshot already exercised by Repo 3.
# Not a stable release; the exact final runtime must pass this lab's scans.
FROM grafana/grafana:nightly@sha256:52f9946b5dbe5d2dd784bc18a3595ac0055a7e56f7b82fd2a6788ae7e9803f0a AS vendor
FROM grafana/grafana:nightly-distroless-slim@sha256:8b42675fa285351dbb3f01ef06f21effea19f90aa7d0736b7144a4d7cc383810
COPY --from=vendor --chown=472:0 /usr/share/grafana/data/plugins-bundled/prometheus/ /usr/share/grafana/data/plugins-bundled/prometheus/
USER 472:0
