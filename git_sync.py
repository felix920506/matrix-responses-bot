"""Scheduled Git updates and persistent response snapshots."""

import asyncio
import hashlib
import logging
import math
import os
import re
import shutil
import signal
import tarfile
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cronsim import CronSim, CronSimError

log = logging.getLogger(__name__)
COMMIT = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
UNITS = {"": 1, "s": 1, "m": 60, "h": 3600, "d": 86400, "w": 604800}


class Schedule:
    """Fixed delay after each fetch, or wall-clock times in a named zone."""

    def __init__(self, interval, zone="UTC"):
        value = str(interval).strip()
        match = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([smhdw]?)", value.lower())
        if match:
            number, unit = match.groups()
            self.seconds = float(number) * UNITS[unit]
            if math.isfinite(self.seconds) and self.seconds > 0:
                return
        elif len(value.split()) == 5:
            self.seconds = None
            self.cron = value
            try:
                self.zone = ZoneInfo(zone)
            except (ZoneInfoNotFoundError, ValueError) as exc:
                raise ValueError(f"Invalid GIT_SYNC_TIMEZONE: {zone}") from exc
            try:
                self.delay()
                return
            except (CronSimError, StopIteration):
                pass
        raise ValueError("GIT_SYNC_INTERVAL must be a positive duration or a five-field cron expression")

    def delay(self, now=None):
        if self.seconds is not None:
            return self.seconds
        now = now or datetime.now(timezone.utc)
        times = CronSim(self.cron, now.astimezone(self.zone))
        # During the repeated hour at the end of DST, a fixed time may
        # already have run in the first occurrence of that hour.
        return next(due.timestamp() - now.timestamp() for due in times if due.timestamp() > now.timestamp())


class SyncError(Exception):
    """A failed fetch or unusable response tree. Safe to report in logs."""


# Git passes the operation (get/store/erase) to the helper. Read only on
# 'get', and never put the token in the URL, arguments, environment or cache.
CREDENTIAL_HELPER = r"""!credentials() {
    if test "$1" = get; then
        printf 'username=%s\npassword=' "$BOT_GIT_USERNAME"
        cat "$BOT_GIT_TOKEN_FILE"
        printf '\n'
    fi
}; credentials"""


async def git(repo, *args, env=None, timeout=120):
    process = await asyncio.create_subprocess_exec(
        "git", *args, cwd=repo, env=env, start_new_session=True,
        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
    )
    try:
        async with asyncio.timeout(timeout):
            output, error = await process.communicate()
    except (TimeoutError, asyncio.CancelledError):
        # The network helper can outlive the parent Git process.
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        await process.wait()
        raise
    if process.returncode:
        # Remote messages may include credentials. Only log known diagnostics.
        if b"Authentication failed" in error or b"terminal prompts disabled" in error:
            raise SyncError("Git authentication failed")
        raise SyncError(f"git {args[0]} failed (exit {process.returncode})")
    return output.decode().strip()


def extract_responses(archive, target):
    """Copy only flat, regular response files. Never extract links or paths."""
    with tarfile.open(archive, "r:") as files:
        for member in files:
            if "/" in member.name or not member.name.lower().endswith((".md", ".alias", ".jpg")):
                continue
            if not member.isreg():
                raise SyncError("Response files must be regular files")
            path = target / member.name
            with files.extractfile(member) as source, path.open("xb") as dest:
                shutil.copyfileobj(source, dest)
            if path.suffix.lower() != ".jpg":
                path.read_text(encoding="utf-8")


class GitSync:
    def __init__(self, config):
        self.url = getattr(config, "GIT_REPO_URL", "")
        if not self.url or self.url.startswith("-") or urlsplit(self.url).username is not None:
            raise ValueError("Set GIT_REPO_URL without embedded credentials")
        self.branch = getattr(config, "GIT_BRANCH", "main")
        subdir = Path(getattr(config, "GIT_RESPONSES_SUBDIR", ""))
        if subdir.is_absolute() or ".." in subdir.parts:
            raise ValueError("GIT_RESPONSES_SUBDIR must be a relative path inside the repository")
        self.subdir = "" if subdir == Path(".") else subdir.as_posix()
        self.schedule = Schedule(getattr(config, "GIT_SYNC_INTERVAL", 300),
                                 getattr(config, "GIT_SYNC_TIMEZONE", "UTC"))
        self.env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        token = getattr(config, "GIT_TOKEN_FILE", None)
        if token:
            if urlsplit(self.url).scheme != "https":
                raise ValueError("GIT_TOKEN_FILE requires an HTTPS repository")
            self.env.update(
                BOT_GIT_TOKEN_FILE=str(Path(token).resolve()),
                BOT_GIT_USERNAME=getattr(config, "GIT_USERNAME", "x-access-token"),
                GIT_CONFIG_COUNT="2",
                GIT_CONFIG_KEY_0="credential.helper", GIT_CONFIG_VALUE_0="",
                GIT_CONFIG_KEY_1="credential.helper", GIT_CONFIG_VALUE_1=CREDENTIAL_HELPER,
            )

        # Never serve a different repo, branch or subdirectory after a config change.
        source = "\0".join((self.url, self.branch, self.subdir))
        key = hashlib.sha256(source.encode()).hexdigest()[:20]
        self.root = Path(config.RESPONSES_FOLDER).resolve() / ".git-sync" / key
        self.repo = self.root / "repo.git"
        self.marker = self.root / "active"
        self.active = None
        self.readers = Counter()
        self.ready = asyncio.Event()

    @contextmanager
    def folder(self):
        # A single command may read an alias, send text, then upload an image.
        # Hold the same snapshot through the last send, even across updates.
        snapshot = self.active
        self.readers[snapshot] += 1
        try:
            yield str(snapshot)
        finally:
            self.readers[snapshot] -= 1
            if not self.readers[snapshot]:
                del self.readers[snapshot]

    async def run(self):
        self.repo.mkdir(parents=True, exist_ok=True)
        try:
            await git(self.root, "check-ref-format", f"refs/heads/{self.branch}")
        except SyncError as exc:
            raise ValueError("Invalid GIT_BRANCH") from exc
        if self.marker.exists():
            name = self.marker.read_text().strip()
            if COMMIT.fullmatch(name) and (self.root / name).is_dir():
                self.active = self.root / name
                log.info("Loaded cached responses at %s", name[:12])
                self.ready.set()
        retry = 5
        while True:
            await self.update()
            if self.active:
                self.ready.set()
                await asyncio.sleep(self.schedule.delay())
            else:
                log.warning("No cached responses. Retrying in %ss", retry)
                await asyncio.sleep(retry)
                retry = min(300, retry * 2)

    async def update(self):
        try:
            if not (self.repo / "HEAD").exists():
                await git(self.repo, "init", "--bare")
            # This private cache has just one writer. A killed shallow fetch
            # can leave lock files that would otherwise prevent every retry.
            for lock in ("shallow.lock", "refs/heads/source.lock"):
                (self.repo / lock).unlink(missing_ok=True)
            await git(
                self.repo, "fetch", "--depth=1", "--no-tags", "--no-recurse-submodules",
                "--", self.url, f"+refs/heads/{self.branch}:refs/heads/source", env=self.env,
            )
            commit = await git(self.repo, "rev-parse", "refs/heads/source")
            snapshot = self.root / commit
            if snapshot != self.active:
                if not snapshot.exists():
                    await self.stage(snapshot)
                pending = self.root / "active.tmp"
                pending.write_text(commit)
                pending.replace(self.marker)
                self.active = snapshot
                log.info("Activated Git responses at %s", commit[:12])

            for path in self.root.iterdir():
                if COMMIT.fullmatch(path.name) and path != self.active and path not in self.readers:
                    await asyncio.to_thread(shutil.rmtree, path)
        except TimeoutError:
            log.warning("Git sync timed out")
        except (SyncError, OSError, UnicodeError, tarfile.TarError) as exc:
            log.warning("Git sync failed: %s", exc)

    async def stage(self, snapshot):
        archive = self.root / "responses.tar"
        staging = self.root / "staging"
        if staging.exists():
            await asyncio.to_thread(shutil.rmtree, staging)
        staging.mkdir()
        try:
            await git(self.repo, "archive", "--format=tar", f"--output={archive}", f"{snapshot.name}:{self.subdir}")
            await asyncio.to_thread(extract_responses, archive, staging)
            staging.rename(snapshot)
        finally:
            archive.unlink(missing_ok=True)
