"""Data for the dashboard (no screen code here, so it can be tested). Reads Postgres (DATABASE_URL).
TEST side = AgentGate's own saved test runs. LIVE side = recordings sent by the live bot."""
from store import pg_store, recordings


async def _with_conn(fn):
    conn = await pg_store.connect()
    try:
        return await fn(conn)
    finally:
        await conn.close()


def load(fn):
    """Run one async function fn(conn) and return its result."""
    return pg_store.run(_with_conn(fn))


async def test_overview(conn, run_id=None):
    runs = await pg_store.list_runs(conn)
    if not runs:
        return {"runs": [], "run_id": None, "rates": [], "failing": [], "tools": []}
    run_id = run_id or runs[0]["run_id"]
    return {"runs": runs, "run_id": run_id,
            "rates": [{"group": g, "passed": p, "total": t, "text": f"{p} of {t}"} for g, p, t in await pg_store.pass_rates(conn, run_id)],
            "failing": await pg_store.failing_checks(conn, run_id),
            "tools": await pg_store.tool_usage(conn, run_id)}


async def chats(conn, run_id, failing_only=False, limit=60):
    out = []
    for t in await pg_store.load_traces(conn, run_id):
        if t.get("group") != "chatty" or t.get("skipped") or (failing_only and t["passed"]):
            continue
        out.append({"case_id": t["case_id"], "intent": t["intent"], "passed": t["passed"],
                    "known_finding": t.get("known_finding", ""), "transcript": t.get("transcript", [])})
    return out[:limit]


async def live_overview(conn, days=14):
    return {"totals": await recordings.totals(conn, 7), "per_day": await recordings.per_day(conn, days),
            "flags": await recordings.flag_counts(conn, days), "scores": await recordings.score_summary(conn),
            "flagged": await recordings.recent(conn, 30, True), "recent": await recordings.recent(conn, 30),
            "release_flags": await recordings.all_flags(conn)}
