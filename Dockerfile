# syntax=docker/dockerfile:1

# Comments are provided throughout this file to help you get started.
# If you need more help, visit the Dockerfile reference guide at
# https://docs.docker.com/go/dockerfile-reference/

# Want to help us make this template better? Share your feedback here: https://forms.gle/ybq9Krt8jtBL3iCk7

FROM python:3.12-bookworm AS base

# Prevents Python from writing pyc files.
ENV PYTHONDONTWRITEBYTECODE=1

# Keeps Python from buffering stdout and stderr to avoid situations where
# the application crashes without emitting any logs due to buffering.
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Create a non-privileged user that the app will run under.
# See https://docs.docker.com/go/dockerfile-user-best-practices/
ARG UID=10001
RUN adduser \
    --disabled-password \
    --gecos "" \
    --home "/nonexistent" \
    --shell "/sbin/nologin" \
    --no-create-home \
    --uid "${UID}" \
    appuser

# enable community repository
# RUN sed -i 's/#http:\/\/dl-cdn.alpinelinux.org\/alpine\/v[0-9]*\.[0-9]*\/community/http:\/\/dl-cdn.alpinelinux.org\/alpine\/v$(cat \/etc\/alpine-release | cut -d'.' -f1-2)\/community/g' /etc/apk/repositories

# install system dependencies
# RUN apk add --no-cache py3-olm # for alpine
# tini runs as PID 1 and forwards stop signals to the bot (see CMD).
# Update and install in one layer so the package index is never stale,
# then drop the index to keep it out of the image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3-olm tini \
    && rm -rf /var/lib/apt/lists/*

# Download dependencies as a separate step to take advantage of Docker's caching.
# Leverage a cache mount to /root/.cache/pip to speed up subsequent builds.
# Leverage a bind mount to requirements.txt to avoid having to copy them into
# into this layer.
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=bind,source=requirements.txt,target=requirements.txt \
    python -m pip install -r requirements.txt --no-cache-dir

# Bot state that must persist across container restarts: the login session
# (session/session.txt) and the E2EE key store (store/). Create the dirs owned
# by appuser so the bot can write them; see VOLUME below.
RUN mkdir -p /app/session /app/store && chown appuser:appuser /app/session /app/store

# Switch to the non-privileged user to run the application.
USER appuser

# Copy the source code into the container.
COPY . .

# Mark bot state as volumes. Mount a named volume or bind mount here to keep
# it across container re-creation: the anonymous volume Docker creates when
# nothing is mounted is lost when the container is removed. A new named
# volume inherits appuser ownership from the image. Bind mounts (as in
# compose.yaml) keep host ownership, so those host dirs must be writable by
# UID ${UID} (10001 by default).
VOLUME ["/app/session", "/app/store"]

# Run the application. Exec form plus tini as PID 1, so SIGTERM from
# docker stop / the service manager actually reaches python.
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python3", "main.py"]
