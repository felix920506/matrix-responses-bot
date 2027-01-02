# Matrix Responses Bot

A Matrix bot that replies to commands with canned responses loaded from files: Markdown text, JPEG images, or both.

## Setup

1. Create a Matrix account for the bot.
2. Copy the example config and edit it:
   ```sh
   cp config-example.py config.py
   ```
   | Setting | Meaning |
   |---|---|
   | `PREFIX` | Command prefix, e.g. `;bot`. Use a single word; it's case-sensitive. |
   | `RESPONSES_FOLDER` | Folder holding the response files (default `./responses/`). |
   | `HOMESERVER`, `USERNAME`, `PASSWORD` | The bot account's homeserver URL and login. |
   | `session_stored_file` | Where the login session is saved (default `session/session.txt`). |
3. For a [self-contained Docker deployment with Git sync](README.Docker.md#git-sync-in-one-container), follow that guide from here. Otherwise, create the folders:
   ```sh
   mkdir -p responses session store
   ```
   `session/` holds the login session and `store/` the encryption keys. Keep both between restarts, or the bot logs in as a new device and loses its keys. `config.py`, `session/` and `store/` contain secrets and are git-ignored.
4. Run the bot, either [in Docker](README.Docker.md) (recommended) or directly:
   ```sh
   pip install -r requirements.txt
   python main.py
   ```
   Running directly needs Python 3.12. End-to-end encryption needs the olm library. If pip can't build `python-olm` on your system, use Docker, which handles this.
5. Invite the bot to a room. It joins automatically.

## Optional Git sync

The bot can fetch its responses from a Git branch on a schedule. Existing configurations keep reading the local folder. To enable sync, add these settings to `config.py` and use a writable `RESPONSES_FOLDER` for the cache. Git is included in the Docker image. For a direct install, put Git on the system path.

```python
GIT_SYNC_ENABLED = True
GIT_REPO_URL = 'https://github.com/example/responses.git'
GIT_BRANCH = 'main'
GIT_RESPONSES_SUBDIR = ''  # e.g. 'bot/messages' if responses are in a subdirectory
GIT_SYNC_INTERVAL = '5m'
GIT_SYNC_TIMEZONE = 'UTC'
```

| `GIT_SYNC_INTERVAL` example | When the bot fetches |
|---|---|
| `300` or `'300'` | 300 seconds after the last attempt finishes (default) |
| `'30s'`, `'5m'`, `'1.5h'`, `'1d'`, `'1w'` | A positive duration in seconds, minutes, hours, days or weeks |
| `'*/15 * * * *'` | At minutes 00, 15, 30 and 45 of each hour |
| `'30 8,17 * * MON-FRI'` | At 08:30 and 17:30 on weekdays |

Cron uses five fields (minute, hour, day of month, month, day of week) and defaults to UTC. Set `GIT_SYNC_TIMEZONE` to an IANA name such as `'Europe/Berlin'` to follow local time. Syncs never overlap. Missed cron runs are skipped.

The bot also checks once at startup. With a cached snapshot it can serve responses immediately. On first use it waits for a successful fetch, retrying after 5 seconds and doubling the delay up to 5 minutes. Later failures leave the last good snapshot active until the next scheduled attempt.

Each successful change replaces the response set, including deletions. The bot reads only regular `.md`, `.jpg` and `.alias` files directly in the specified directory. Text must be UTF-8. Response symlinks and unreadable text reject the update. Only grant repository write access to people you trust to publish bot messages.

See [Docker setup](README.Docker.md#git-sync-in-one-container) for private repositories and migrating from a host cron job.

## Commands

Send `{prefix} {name}` in a room the bot is in, e.g. `;bot hello`: start the message with the prefix, then a space and the name.

The bot looks in the responses folder for:
- `{name}.md`: sent as a formatted text message.
- `{name}.jpg`: sent as an image (only `.jpg` is supported).

If both exist, the text is sent first, then the image. If neither exists, the bot doesn't reply.

Names are case-insensitive: `;bot Hello`, `;bot HELLO` and a file named `Hello.md` all match. If two files differ only by case, the all-lowercase one is used.

Local edits are picked up immediately. Git changes take effect after the next successful sync. Neither requires a restart.

## Placeholders

Markdown responses can contain `{0}`, `{1}`, … which are replaced by the words after the name:

`placeholder.md`:
```md
Do {0} then do {1}
```
`;bot placeholder something that` → `Do something then do that`

- Each argument is one word (arguments are split on whitespace).
- A placeholder with no matching argument is left as written: `;bot placeholder something` → `Do something then do {1}`.
- Only `{` + a number + `}` is replaced. Other braces are sent unchanged, so code blocks and JSON are fine.
- There's no escape syntax: `{0}` is replaced wherever it appears, even inside `{{0}}` (`;bot name x` turns `{{0}}` into `{x}`).

## Aliases

An `.alias` file makes one name respond like another. It contains just the target name:

`test.alias`:
```txt
something
```
`;bot test` now responds like `;bot something`, including its text, image and placeholders.

The target is case-insensitive. Aliases can't be chained: an alias pointing to another alias gives no reply.

## Running in Docker
See [README.Docker.md](README.Docker.md) for the prebuilt image, Docker Compose, and the folders that must persist.

## Development
Tests cover response lookup and Git sync using temporary local Git repositories. They require Git and run without a Matrix connection.
```sh
pip install -r requirements-dev.txt
ruff check .
pytest
```

## License
[MIT](LICENSE)
