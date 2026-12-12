"""Needs a running Postgres. Set TEST_DATABASE_URL (see the read-me). Uses a throw-away schema, drops it at the end."""
import os
import uuid
import pytest

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="set TEST_DATABASE_URL to run the Postgres tests")

if URL:
    import asyncpg
    from store import pg_store as pg


def _t(cid, trial, ok, group="normal", text="hello", reply="hi there", checks=None, tools=()):
    return {"case_id": cid, "trial": trial, "group": group, "intent": "x", "channel": "whatsapp", "messages": [text],
            "replies": [reply], "tool_calls": [{"name": n} for n in tools], "steps": [], "error": "",
            "checks": checks or [{"check": "reply_has_any", "ok": ok}], "passed": ok, "skipped": False}


def _with_schema(coro_fn):
    async def go():
        name = "agentgate_test_" + uuid.uuid4().hex[:8]
        admin = await asyncpg.connect(URL)
        await admin.execute(f"CREATE SCHEMA {name}")
        conn = await pg.connect(URL, schema=name)
        try:
            await pg.init_schema(conn)
            return await coro_fn(conn)
        finally:
            await conn.close()
            await admin.execute(f"DROP SCHEMA {name} CASCADE")
            await admin.close()
    return pg.run(go())


def test_schema_is_idempotent_and_versioned():
    async def body(conn):
        await pg.init_schema(conn)
        assert await conn.fetchval("SELECT count(*) FROM schema_version") == 1
    _with_schema(body)


def test_save_and_load_roundtrip_keeps_jsonb():
    traces = [_t("a", 0, True, tools=["check_slots"]), _t("b", 0, False, reply="Sorry, no refund here")]

    async def body(conn):
        assert await pg.save_run(conn, "r1", 1, "v1", traces) == 2
        back = await pg.load_traces(conn, "r1")
        assert [t["case_id"] for t in back] == ["a", "b"] and back[0]["tool_calls"][0]["name"] == "check_slots"
        assert await pg.save_run(conn, "r1", 1, "v1", traces[:1]) == 1          # same run id replaces
        assert len(await pg.load_traces(conn, "r1")) == 1
    _with_schema(body)


def test_full_text_search_finds_words_and_respects_filters():
    traces = [_t("a", 0, True, text="I want a teeth cleaning", reply="A cleaning is PKR 3,500"),
              _t("b", 0, False, text="refund please", reply="I have informed the owner"),
              _t("c", 0, True, text="gym membership price", reply="Basic is PKR 6,000")]

    async def body(conn):
        await pg.save_run(conn, "r1", 1, "v1", traces)
        hits = await pg.search(conn, "cleaning")
        assert [h["case_id"] for h in hits] == ["a"] and "cleaning" in hits[0]["snippet"].lower()
        assert [h["case_id"] for h in await pg.search(conn, "refund OR membership")] == ["b", "c"] or \
            sorted(h["case_id"] for h in await pg.search(conn, "refund OR membership")) == ["b", "c"]
        assert await pg.search(conn, "refund", failed_only=True) and not await pg.search(conn, "cleaning", failed_only=True)
        assert not await pg.search(conn, "cleaning", run_id="other")
    _with_schema(body)


def test_jsonb_queries():
    traces = [_t("a", 0, False, checks=[{"check": "reply_has_any", "ok": False}, {"check": "model_calls", "ok": True}]),
              _t("b", 0, False, checks=[{"check": "reply_has_any", "ok": False}]),
              _t("c", 0, True, tools=["book_slot", "check_slots", "check_slots"], group="real")]

    async def body(conn):
        await pg.save_run(conn, "r1", 1, "v1", traces)
        assert await pg.failing_checks(conn, "r1") == [("reply_has_any", 2)]
        assert await pg.tool_usage(conn, "r1") == [("check_slots", 2), ("book_slot", 1)]
        assert await pg.pass_rates(conn, "r1") == [("normal", 0, 2), ("real", 1, 1)]
        assert (await pg.list_runs(conn))[0]["traces"] == 3
    _with_schema(body)


def test_batched_save_of_a_big_run_is_fast():
    import time
    traces = [_t(f"c{i}", t, True) for i in range(500) for t in range(3)]

    async def body(conn):
        t0 = time.time()
        await pg.save_run(conn, "big", 3, "v1", traces)
        assert time.time() - t0 < 20
        assert await conn.fetchval("SELECT count(*) FROM traces") == 1500
    _with_schema(body)
