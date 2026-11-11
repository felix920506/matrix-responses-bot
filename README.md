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
3. Create the folders:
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

## Commands

Send `{prefix} {name}` in a room the bot is in, e.g. `;bot hello`: start the message with the prefix, then a space and the name.

The bot looks in the responses folder for:
- `{name}.md`: sent as a formatted text message.
- `{name}.jpg`: sent as an image (only `.jpg` is supported).

If both exist, the text is sent first, then the image. If neither exists, the bot doesn't reply.

Names are case-insensitive: `;bot Hello`, `;bot HELLO` and a file named `Hello.md` all match. If two files differ only by case, the all-lowercase one is used.

New or changed files are picked up immediately, without restarting the bot.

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
Response lookup lives in `responses.py` and is tested without a Matrix connection:
```sh
pip install -r requirements-dev.txt
ruff check .
pytest
```

## License
[MIT](LICENSE)
