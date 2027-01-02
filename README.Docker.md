# Running in Docker

A prebuilt image for amd64 and arm64 is published at `ghcr.io/felix920506/matrix-responses-bot`:

| Tag | Points to |
|---|---|
| `latest` | the newest commit on `main` that built successfully |
| `sha-<commit>` (e.g. `sha-b1a411c`) | a specific commit, for pinning or rolling back |

Both are multi-arch, so Docker picks the right one for your machine. Single-architecture variants also exist (`latest-amd64`, `latest-arm64`, `sha-<commit>-amd64`, `sha-<commit>-arm64`) if you need to pin one.

The default Docker build and both GHCR architectures include Git and the sync module. No build flag or separate image is needed. Set `GIT_SYNC_ENABLED = True` in `config.py` to enable syncing. Otherwise the bot reads local files.

The bot connects to your homeserver and, when sync is enabled, your Git host. It doesn't listen on any port.

## Git sync in one container

For a **new installation**, [compose.git.yaml](compose.git.yaml) pulls the image from GHCR and uses Docker named volumes for the response cache, login session and encryption keys. Docker initializes their permissions. You don't need a host checkout of the responses, a cron job or an extra container.

1. Copy `config-example.py` to `config.py` and fill in the Matrix settings.
2. Set `GIT_SYNC_ENABLED = True`, the HTTPS repository URL, branch and [schedule](README.md#optional-git-sync). Keep `RESPONSES_FOLDER = './responses/'`.
3. Start the service and watch for the activated Git commit and Matrix login.

```sh
docker compose -f compose.git.yaml up -d
docker compose -f compose.git.yaml logs -f
```

Use the same Compose file for updates and restarts. Keep the volumes across upgrades. Removing them with `down -v` also deletes the Matrix keys.

### Private HTTPS repositories

Create a read-only repository token and save just the token in a file named `git_token` beside the Compose file. Both Git and the Docker build ignore this file. Restrict its permissions while allowing the container user (UID 10001 by default) to read it. Uncomment both `secrets` sections in [compose.git.yaml](compose.git.yaml) and add the following to `config.py`.

```python
GIT_USERNAME = 'x-access-token'  # use the username required by your Git host
GIT_TOKEN_FILE = '/run/secrets/git_token'
```

Keep credentials out of the URL. The bot reads the token file when Git asks for credentials.

### Migrating an existing deployment

Keep the existing Compose project, service name, and **both session and store mounts** so the bot keeps its Matrix device identity. If your service builds locally, replace its `build` section with `image: ghcr.io/felix920506/matrix-responses-bot:latest`. Replace the responses bind mount with `responses:/app/responses` and declare a top-level named volume.

```yaml
volumes:
  responses:
```

Enable Git sync in your existing config, then run `docker compose up -d --pull always`. For `docker run`, use `-v responses:/app/responses` and keep the other mounts. Verify the logged revision, test a command and push a change to confirm automatic updates before disabling the old cron job. The previous host checkout stays untouched and can be mounted again with Git sync disabled.

## Local folder mode

### Files the container needs

All paths are inside `/app` in the container:

| Path | What | Mode |
|---|---|---|
| `/app/config.py` | your config, copied from [`config-example.py`](config-example.py) | read-only is fine |
| `/app/responses/` | the response files (see [README.md](README.md)) | read-only is fine |
| `/app/session/` | login session, including the access token | **must persist**, writable |
| `/app/store/` | end-to-end encryption keys | **must persist**, writable |

Keep `config.py`'s `RESPONSES_FOLDER = './responses/'` and `session_stored_file="session/session.txt"` so they resolve to the paths above.

`session/` and `store/` must survive restarts and upgrades. Losing them logs the bot in as a new device and loses its encryption keys. Always mount them as bind mounts or named volumes. If nothing is mounted, Docker uses an anonymous volume that is lost when the container is removed or recreated.

### Setup

```sh
cp config-example.py config.py     # then edit prefix, homeserver and login
mkdir -p responses session store
sudo chown 10001 session store     # the bot runs as UID 10001
```

The `chown` is needed because bind-mounted folders keep their host owner, and the bot runs as UID 10001 inside the container. Named volumes don't need it.

### With Docker Compose

[`compose.yaml`](compose.yaml) pulls the image from GHCR, mounts the files above and restarts the bot automatically after a crash or reboot.

```sh
docker compose up -d
docker compose logs -f             # watch it log in
```

### With `docker run`, using the prebuilt image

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
# Compose with a local responses folder
docker compose up -d --pull always

# Compose with Git sync
docker compose -f compose.git.yaml up -d --pull always

# docker run
docker pull ghcr.io/felix920506/matrix-responses-bot:latest
docker rm -f matrix-responses-bot   # then run the docker run command above again
```

Both Compose examples preserve the session and key store across image updates.

## Notes

- Local changes are picked up immediately. Git updates take effect on the next successful sync.
- `docker stop` stops the bot within about a second (the image uses `tini` to pass the stop signal on).
