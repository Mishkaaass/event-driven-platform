# syntax=docker/dockerfile:1
FROM python:3.14-slim@sha256:22eafb370920ad8b429e0aec3fff433e0669968519f5d60469d83729c138b28b
RUN apt-get update \
    && apt-get upgrade -y \
    && apt-get install -y --no-install-recommends libpq5 \
    && for package in libssl3t64 openssl openssl-provider-legacy; do \
         dpkg --compare-versions "$(dpkg-query -W -f='${Version}' "$package")" ge 3.5.10-1~deb13u1 || exit 1; \
       done \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
ARG GIT_SHA=local
ENV APP_GIT_SHA=$GIT_SHA
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check \
    && python -m pip uninstall --yes pip
COPY eventlab ./eventlab
USER 10001:10001
EXPOSE 8000
CMD ["uvicorn", "eventlab.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log", "--no-proxy-headers", "--limit-concurrency", "32"]
