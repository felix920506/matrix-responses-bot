import asyncio
import subprocess
from contextlib import asynccontextmanager, suppress
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import pytest

from git_sync import GitSync, Schedule, git
from responses import find_response


@pytest.mark.parametrize("value, seconds", [
    (300, 300), ("60", 60), (" 15s ", 15), ("5m", 300), ("1.5h", 5400),
    ("2 D", 172800), ("1w", 604800),
])
def test_duration(value, seconds):
    assert Schedule(value).delay() == seconds


@pytest.mark.parametrize("value", [
    -1, 0, "0s", "", False, None, "1ms", "infinity", "60 * * * *", "* * * *", "* * * * * *", "0 0 31 2 *",
])
def test_invalid_schedule(value):
    with pytest.raises(ValueError, match="GIT_SYNC_INTERVAL"):
        Schedule(value)


def test_cron():
    now = datetime(2026, 1, 2, 13, 59, 58, 500000, tzinfo=timezone.utc)
    assert Schedule("*/15 * * * *").delay(now) == 1.5
    assert Schedule("0 9 * * MON-FRI", "America/New_York").delay(now) == 1.5
    friday = now.replace(hour=14, minute=0, second=0, microsecond=0)
    assert Schedule("0 14 * * 1-5").delay(friday) == 3 * 86400
    with pytest.raises(ValueError, match="GIT_SYNC_TIMEZONE"):
        Schedule("* * * * *", "Nowhere/Here")


def local_git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, capture_output=True, check=True)


def commit(repo):
    local_git(repo, "add", "-A")
    local_git(repo, "-c", "user.name=test", "-c", "user.email=test@example.com", "commit", "-m", "update")


@pytest.fixture
def config(tmp_path):
    repo = tmp_path / "remote"
    repo.mkdir()
    local_git(repo, "init", "-b", "main")
    (repo / "Hello.md").write_text("Hello {0}")
    (repo / "hello.jpg").write_bytes(b"first image")
    (repo / "hi.alias").write_text("hello")
    commit(repo)
    return SimpleNamespace(GIT_REPO_URL=str(repo), RESPONSES_FOLDER=tmp_path / "cache")


@asynccontextmanager
async def running(sync):
    task = asyncio.create_task(sync.run())
    try:
        await asyncio.wait_for(sync.ready.wait(), timeout=5)
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def test_update_and_in_flight_reply(config):
    async def exercise():
        sync = GitSync(config)
        repo = Path(config.GIT_REPO_URL)
        async with running(sync):
            with sync.folder() as first:
                original = await find_response(first, "hi", ["you"])
                assert original.markdown == "Hello you"
                await sync.update()
                assert sync.active == Path(first)

                (repo / "Hello.md").write_text("Changed")
                (repo / "hello.jpg").unlink()
                commit(repo)
                await sync.update()
                with sync.folder() as current:
                    response = await find_response(current, "hi", [])
                    assert response.markdown == "Changed"
                    assert response.image_path is None
                assert Path(original.image_path).read_bytes() == b"first image"
            await sync.update()
            assert not Path(first).exists()

    asyncio.run(exercise())


def test_branch_subdir_and_scheduled_refresh(config):
    repo = Path(config.GIT_REPO_URL)
    config.GIT_BRANCH = "deploy/test"
    config.GIT_RESPONSES_SUBDIR = "messages/"
    config.GIT_SYNC_INTERVAL = "0.1s"
    local_git(repo, "checkout", "-b", config.GIT_BRANCH)
    messages = repo / "messages"
    messages.mkdir()
    (messages / "test.md").write_text("test")
    commit(repo)

    async def exercise():
        sync = GitSync(config)
        async with running(sync):
            old = sync.active
            assert [p.name for p in old.iterdir()] == ["test.md"]
            (messages / "test.md").write_text("next")
            commit(repo)
            async with asyncio.timeout(5):
                while sync.active == old:
                    await asyncio.sleep(0.02)
            assert (sync.active / "test.md").read_text() == "next"

    asyncio.run(exercise())


def test_keep_cache_on_failed_fetch_and_restart(config, caplog):
    async def exercise():
        sync = GitSync(config)
        async with running(sync):
            repo = Path(config.GIT_REPO_URL)
            repo.rename(repo.with_name("offline"))
            await sync.update()
            assert "Git sync failed" in caplog.text
        restarted = GitSync(config)
        async with running(restarted):
            assert (restarted.active / "Hello.md").read_text() == "Hello {0}"
        config.GIT_BRANCH = "another"
        assert not GitSync(config).marker.exists()

    asyncio.run(exercise())


def test_invalid_response_keeps_last_good_snapshot(config, caplog):
    async def exercise():
        sync = GitSync(config)
        repo = Path(config.GIT_REPO_URL)
        async with running(sync):
            good = sync.active
            (repo / "leak.md").symlink_to("/app/config.py")
            commit(repo)
            await sync.update()
            assert "regular files" in caplog.text
            assert sync.active == good
            (repo / "leak.md").unlink()
            (repo / "bad.alias").write_bytes(b"\xff")
            commit(repo)
            await sync.update()
            assert sync.active == good
            (repo / "bad.alias").write_text("hello")
            commit(repo)
            await sync.update()
            assert sync.active != good

    asyncio.run(exercise())


@pytest.mark.parametrize("path", ["/app", "../", "safe/../unsafe"])
def test_invalid_subdir(config, path):
    config.GIT_RESPONSES_SUBDIR = path
    with pytest.raises(ValueError, match="GIT_RESPONSES_SUBDIR"):
        GitSync(config)


def test_private_repo_credential_helper(config, tmp_path):
    config.GIT_REPO_URL = "https://example.org/org/responses"
    config.GIT_TOKEN_FILE = tmp_path / "token"
    config.GIT_USERNAME = "bot"
    config.GIT_TOKEN_FILE.write_text("test-secret\n")
    sync = GitSync(config)
    result = subprocess.run(
        ["git", "credential", "fill"], cwd=tmp_path, env=sync.env,
        input="protocol=https\nhost=example.org\n\n", capture_output=True, text=True, check=True,
    )
    assert "username=bot\npassword=test-secret" in result.stdout
    assert "test-secret" not in str(sync.env)
    config.GIT_REPO_URL = "http://example.org/insecure"
    with pytest.raises(ValueError, match="HTTPS"):
        GitSync(config)


def test_git_timeout(tmp_path):
    with pytest.raises(TimeoutError):
        asyncio.run(git(tmp_path, "-c", "alias.stall=!sleep 5", "stall", timeout=0.1))


def test_cron_repeated_hour_skips_past_run():
    # The 01:30 EDT run has already passed at 01:10 EST.
    now = datetime(2026, 11, 1, 6, 10, tzinfo=timezone.utc)
    assert Schedule("30 1 * * *", "America/New_York").delay(now) == 86400 + 1200


def test_first_fetch_retries_before_starting_bot(config, monkeypatch):
    repo = Path(config.GIT_REPO_URL)
    offline = repo.with_name("offline")
    repo.rename(offline)
    sync = GitSync(config)
    delays = []
    sleep = asyncio.sleep

    async def retry(seconds):
        if not sync.ready.is_set():
            delays.append(seconds)
            if len(delays) == 2:
                offline.rename(repo)
            return
        await sleep(seconds)

    async def exercise():
        monkeypatch.setattr(asyncio, "sleep", retry)
        async with running(sync):
            assert delays == [5, 10]
            assert (sync.active / "Hello.md").exists()

    asyncio.run(exercise())


def test_invalid_branch(config):
    config.GIT_BRANCH = "bad:ref"
    with pytest.raises(ValueError, match="GIT_BRANCH"):
        asyncio.run(GitSync(config).run())
