# Running in Docker

A prebuilt image for amd64 and arm64 is published at `ghcr.io/felix920506/matrix-responses-bot`:

| Tag | Points to |
|---|---|
| `latest` | the newest commit on `main` that built successfully |
| `sha-<commit>` (e.g. `sha-b1a411c`) | a specific commit, for pinning or rolling back |

Both are multi-arch, so Docker picks the right one for your machine. Single-architecture variants also exist (`latest-amd64`, `latest-arm64`, `sha-<commit>-amd64`, `sha-<commit>-arm64`) if you need to pin one.

The bot makes outgoing connections to your homeserver only; it doesn't listen on any port.

## Files the container needs

All paths are inside `/app` in the container:

| Path | What | Mode |
|---|---|---|
| `/app/config.py` | your config, copied from [`config-example.py`](config-example.py) | read-only is fine |
| `/app/responses/` | the response files (see [README.md](README.md)) | read-only is fine |
| `/app/session/` | login session, including the access token | **must persist**, writable |
| `/app/store/` | end-to-end encryption keys | **must persist**, writable |

Keep `config.py`'s `RESPONSES_FOLDER = './responses/'` and `session_stored_file="session/session.txt"` so they resolve to the paths above.

`session/` and `store/` must survive restarts and upgrades. Losing them logs the bot in as a new device and loses its encryption keys. Always mount them as bind mounts or named volumes. If nothing is mounted, Docker uses an anonymous volume that is lost when the container is removed or recreated.

## Setup

```sh
cp config-example.py config.py     # then edit prefix, homeserver and login
mkdir -p responses session store
sudo chown 10001 session store     # the bot runs as UID 10001
```

The `chown` is needed because bind-mounted folders keep their host owner, and the bot runs as UID 10001 inside the container. Named volumes don't need it.

## With Docker Compose

[`compose.yaml`](compose.yaml) builds the image from this repository, mounts the files above and restarts the bot automatically after a crash or reboot:

```sh
docker compose up -d --build
docker compose logs -f             # watch it log in
```

To run the bot as your own user instead of UID 10001 (and skip the `chown`), build with your UID:

```sh
docker compose build --build-arg UID=$(id -u)
docker compose up -d
```

## With `docker run`, using the prebuilt image

```sh
docker run -d --name matrix-responses-bot --restart unless-stopped \
  -v "$PWD/config.py:/app/config.py:ro" \
  -v "$PWD/responses:/app/responses:ro" \
  -v "$PWD/session:/app/session" \
  -v "$PWD/store:/app/store" \
  ghcr.io/felix920506/matrix-responses-bot:latest
```

Prebuilt images always run as UID 10001.

## Updating

```sh
# Compose
git pull && docker compose up -d --build

# docker run
docker pull ghcr.io/felix920506/matrix-responses-bot:latest
docker rm -f matrix-responses-bot   # then run the docker run command above again
```

`session/` and `store/` are kept because they're mounted from the host.

## Notes

- New response files are picked up immediately; no restart needed.
- `docker stop` stops the bot within about a second (the image uses `tini` to pass the stop signal on).
