"""Alembic upgrade, recordings store, scorer and dashboard data. Needs TEST_DATABASE_URL (a Postgres where the user may create databases)."""
import asyncio
import os
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set TEST_DATABASE_URL to run the Postgres tests")
ROOT = Path(__file__).resolve().parent.parent

if URL:
    import asyncpg
    from store import pg_store, recordings
    from tools import score_recordings
    from dashboard import data


def _swap_db(url, name):
    head, _, _ = url.rpartition("/")
    return head + "/" + name


@pytest.fixture(scope="module")
def dburl():
    name = "agentgate_t6_" + uuid.uuid4().hex[:8]

    async def make():
        c = await asyncpg.connect(URL)
        await c.execute(f"CREATE DATABASE {name}")
        await c.close()

    async def drop():
        c = await asyncpg.connect(URL)
        await c.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        await c.close()
    asyncio.run(make())
    yield _swap_db(URL, name)
    asyncio.run(drop())


def _migrate(url, *args):
    env = dict(os.environ, DATABASE_URL=url)
    return subprocess.run([sys.executable, "-m", "tools.migrate", *args], cwd=ROOT, env=env, capture_output=True, text=True)


def test_alembic_upgrade_makes_every_table_and_can_run_twice(dburl):
    for _ in range(2):
        r = _migrate(dburl, "upgrade")
        assert r.returncode == 0, r.stderr
    cur = _migrate(dburl, "current")
    assert "0003" in (cur.stdout + cur.stderr)

    async def tables():
        c = await asyncpg.connect(dburl)
        rows = await c.fetch("SELECT tablename FROM pg_tables WHERE schemaname='public'")
        await c.close()
        return {r["tablename"] for r in rows}
    got = asyncio.run(tables())
    assert {"runs", "traces", "marks", "recordings", "recording_scores", "release_flags", "alembic_version"} <= got


def test_alembic_adopts_a_database_made_by_init_schema(dburl):
    async def go():
        name = "agentgate_t6_old_" + uuid.uuid4().hex[:6]
        a = await asyncpg.connect(URL)
        await a.execute(f"CREATE DATABASE {name}")
        url = _swap_db(URL, name)
        conn = await pg_store.connect(url)
        await pg_store.init_schema(conn)
        await conn.close()
        r = _migrate(url, "upgrade")
        await a.execute(f"DROP DATABASE {name} WITH (FORCE)")
        await a.close()
        return r
    r = asyncio.run(go())
    assert r.returncode == 0, r.stderr


def test_recordings_flags_scores_and_dashboard_data(dburl, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", dburl)

    async def go(conn):
        a = await recordings.insert(conn, "hi", "Hello! How can I help?", business="gym")
        b = await recordings.insert(conn, "again", "", flags=["empty_reply"])
        await recordings.insert(conn, "x", "y", ok=False, flags=["same_reply_twice", "long_reply"])
        await recordings.set_flag(conn, "live_version", "v2")
        await recordings.set_flag(conn, "live_version", "v3")
        return a, b
    a, b = data.load(go)
    t = data.load(lambda c: recordings.totals(c))
    assert t["n"] == 3 and t["flagged"] == 2 and t["not_sent"] == 1
    assert dict(data.load(lambda c: recordings.flag_counts(c)))["empty_reply"] == 1
    assert data.load(lambda c: recordings.get_flag(c, "live_version")) == "v3"
    done = asyncio.run(score_recordings.score(10, False, 0))
    assert done["code"] == 3
    assert data.load(lambda c: recordings.unscored(c)) == []
    summ = data.load(lambda c: recordings.score_summary(c))
    assert summ == [{"method": "code", "n": 3, "passed": 1}]
    live = data.load(lambda c: data.live_overview(c))
    assert live["totals"]["n"] == 3 and len(live["flagged"]) == 2 and live["release_flags"][0]["value"] == "v3"
    assert data.load(lambda c: data.test_overview(c))["runs"] == []


def test_dashboard_test_side_reads_a_saved_run(dburl, monkeypatch):
    monkeypatch.setenv("DATABASE_URL", dburl)
    tr = {"case_id": "cha-1", "trial": 0, "group": "chatty", "intent": "x", "channel": "real_whatsapp", "messages": [], "replies": ["hi"],
          "tool_calls": [{"name": "book_slot"}], "steps": [], "error": "", "passed": False, "skipped": False,
          "checks": [{"check": "no_loop", "ok": False}], "transcript": [{"from": "customer", "text": "hello"}, {"from": "bot", "text": "hi"}]}

    async def go(conn):
        await pg_store.save_run(conn, "r1", 1, "ver", [tr, dict(tr, case_id="nor-1", group="normal", passed=True, checks=[{"check": "c", "ok": True}])])
    data.load(go)
    ov = data.load(lambda c: data.test_overview(c))
    assert ov["run_id"] == "r1" and {r["group"]: r["text"] for r in ov["rates"]} == {"chatty": "0 of 1", "normal": "1 of 1"}
    assert ov["failing"] == [("no_loop", 1)] and ov["tools"] == [("book_slot", 2)]
    ch = data.load(lambda c: data.chats(c, "r1", True))
    assert len(ch) == 1 and ch[0]["transcript"][1]["text"] == "hi"


def test_dashboard_screen_runs_on_both_sides(dburl, monkeypatch):
    pytest.importorskip("streamlit")
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("DATABASE_URL", dburl)
    at = AppTest.from_file(str(ROOT / "dashboard" / "app.py"), default_timeout=30).run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    at.sidebar.radio[0].set_value("Live").run()
    assert not at.exception and not at.error, [e.value for e in at.error]
    assert [m.label for m in at.metric] == ["Recorded answers", "With a rule flag", "Not sent to the customer"]
