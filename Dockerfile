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

RUN apt update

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
# tini runs as PID 1 and forwards stop signals to the bot (see CMD)
RUN apt -y install python3-olm tini

# Download dependencies as a separate step to take advantage of Docker's caching.
# Leverage a cache mount to /root/.cache/pip to speed up subsequent builds.
# Leverage a bind mount to requirements.txt to avoid having to copy them into
# into this layer.
RUN --mount=type=cache,target=/root/.cache/pip \
    --mount=type=bind,source=requirements.txt,target=requirements.txt \
    python -m pip install -r requirements.txt --no-cache-dir

# Switch to the non-privileged user to run the application.
USER appuser

# Copy the source code into the container.
COPY . .

# Run the application. Exec form plus tini as PID 1, so SIGTERM from
# docker stop / the service manager actually reaches python.
ENTRYPOINT ["/usr/bin/tini", "--"]
CMD ["python3", "main.py"]
