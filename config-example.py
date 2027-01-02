import simplematrixbotlib as botlib

# Application options
PREFIX = ';prefix' # can be any valid string
RESPONSES_FOLDER = './responses/' # application needs read access

# Login Info
HOMESERVER = 'https://matrix.org'
USERNAME = 'exampleuser'
PASSWORD = 'password'

creds = botlib.Creds(HOMESERVER, USERNAME, PASSWORD, session_stored_file="session/session.txt")

# Optional Git sync. In this mode RESPONSES_FOLDER is a writable cache.
GIT_SYNC_ENABLED = False
GIT_REPO_URL = 'https://github.com/example/responses.git'
GIT_BRANCH = 'main'
GIT_RESPONSES_SUBDIR = ''  # relative to the repository root
GIT_SYNC_INTERVAL = '5m'  # seconds (300), duration ('5m') or cron ('*/5 * * * *')
GIT_SYNC_TIMEZONE = 'UTC'  # IANA time zone for cron, e.g. 'Europe/Berlin'

# Private HTTPS repository. Mount a read-only token file, e.g. via Compose secrets.
# GIT_USERNAME = 'x-access-token'
# GIT_TOKEN_FILE = '/run/secrets/git_token'
