"""Postgres store for AgentGate results (works with your local Postgres on port 55432 and with Supabase).
- asyncpg (async), JSONB for the whole trace, full-text search on messages and replies.
- Saves a whole run in ONE transaction with one batched command (per-record statements over the internet were the 187 second problem).
DATABASE_URL example (local):  postgresql://postgres@localhost:55432/postgres"""
import asyncio
import json
import os

import asyncpg

SCHEMA_VERSION = 2
DEFAULT_URL = "postgresql://postgres@localhost:55432/postgres"

SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version(version integer PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now());
CREATE TABLE IF NOT EXISTS runs(
    run_id text PRIMARY KEY,
    started timestamptz NOT NULL DEFAULT now(),
    trials integer,
    agent_version text,
    meta jsonb NOT NULL DEFAULT '{}'::jsonb);
CREATE TABLE IF NOT EXISTS traces(
    run_id text NOT NULL REFERENCES runs(run_id) ON DELETE CASCADE,
    case_id text NOT NULL,
    trial integer NOT NULL,
    group_name text NOT NULL,
    passed boolean NOT NULL,
    skipped boolean NOT NULL DEFAULT false,
    known_finding text NOT NULL DEFAULT '',
    trace jsonb NOT NULL,
    text_blob text NOT NULL DEFAULT '',
    search tsvector GENERATED ALWAYS AS (to_tsvector('simple', text_blob)) STORED,
    PRIMARY KEY (run_id, case_id, trial));
CREATE INDEX IF NOT EXISTS traces_search_gin ON traces USING GIN (search);
CREATE INDEX IF NOT EXISTS traces_json_gin ON traces USING GIN (trace jsonb_path_ops);
CREATE INDEX IF NOT EXISTS traces_group ON traces (run_id, group_name);
CREATE TABLE IF NOT EXISTS marks(
    case_id text NOT NULL, trial integer NOT NULL DEFAULT 0, mark integer NOT NULL,
    failure_tag text NOT NULL DEFAULT '', note text NOT NULL DEFAULT '', round integer NOT NULL DEFAULT 1,
    created timestamptz NOT NULL DEFAULT now());
"""

# Version 2 (turn 6): live recordings, their scores, and a small table of release flags.
# The same SQL is in migrations/versions (Alembic). Both are safe to run on a database that already has the tables.
SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS recordings(
    id bigserial PRIMARY KEY,
    created timestamptz NOT NULL DEFAULT now(),
    source text NOT NULL DEFAULT 'whatsapp',
    customer_hash text NOT NULL DEFAULT '',
    business text NOT NULL DEFAULT '',
    user_text text NOT NULL DEFAULT '',
    reply text NOT NULL DEFAULT '',
    ok boolean NOT NULL DEFAULT true,
    flags jsonb NOT NULL DEFAULT '[]'::jsonb,
    agent_version text NOT NULL DEFAULT '');
CREATE INDEX IF NOT EXISTS recordings_created ON recordings (created DESC);
CREATE TABLE IF NOT EXISTS recording_scores(
    recording_id bigint PRIMARY KEY REFERENCES recordings(id) ON DELETE CASCADE,
    scored timestamptz NOT NULL DEFAULT now(),
    method text NOT NULL,
    verdict jsonb NOT NULL DEFAULT '{}'::jsonb,
    passed boolean NOT NULL);
CREATE TABLE IF NOT EXISTS release_flags(
    name text PRIMARY KEY, value text NOT NULL, updated timestamptz NOT NULL DEFAULT now());
ALTER TABLE recordings ENABLE ROW LEVEL SECURITY;
ALTER TABLE recording_scores ENABLE ROW LEVEL SECURITY;
ALTER TABLE release_flags ENABLE ROW LEVEL SECURITY;
"""


def database_url():
    return os.environ.get("DATABASE_URL") or DEFAULT_URL


async def _init_conn(conn):
    await conn.set_type_codec("jsonb", encoder=json.dumps, decoder=json.loads, schema="pg_catalog")


async def connect(url=None, schema=None):
    """schema: optional schema name used as search_path (the tests use a throw-away schema)."""
    url = url or database_url()
    kw = {}
    if schema:
        kw["server_settings"] = {"search_path": schema}
    if "pooler" in url:                      # Supabase transaction pooler (PgBouncer) cannot keep prepared statements
        kw["statement_cache_size"] = 0
    if "supabase" in url and "localhost" not in url:
        kw["ssl"] = "require"
    conn = await asyncpg.connect(url, **kw)
    await _init_conn(conn)
    return conn


async def init_schema(conn):
    async with conn.transaction():
        await conn.execute(SCHEMA)
        await conn.execute(SCHEMA_V2)
        await conn.execute("INSERT INTO schema_version(version) VALUES ($1) ON CONFLICT DO NOTHING", SCHEMA_VERSION)


def text_blob(trace):
    parts = []
    for m in trace.get("messages", []):
        parts.append(m if isinstance(m, str) else str(m.get("text", "")))
    parts += [str(r) for r in trace.get("replies", [])]
    parts += [str(c.get("name", "")) for c in trace.get("tool_calls", [])]
    parts += [str(trace.get("intent", "")), str(trace.get("case_id", ""))]
    return " ".join(parts)


async def save_run(conn, run_id, trials, agent_version, traces, meta=None):
    """Replaces the run if it exists. One transaction, one batched command for all traces."""
    rows = [(run_id, t["case_id"], t["trial"], t["group"], bool(t["passed"]), bool(t.get("skipped")),
             t.get("known_finding", "") or "", t, text_blob(t)) for t in traces]
    async with conn.transaction():
        await conn.execute("DELETE FROM runs WHERE run_id=$1", run_id)
        await conn.execute("INSERT INTO runs(run_id, trials, agent_version, meta) VALUES ($1,$2,$3,$4)",
                           run_id, trials, agent_version, meta or {})
        await conn.executemany(
            "INSERT INTO traces(run_id, case_id, trial, group_name, passed, skipped, known_finding, trace, text_blob) "
            "VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9)", rows)
    return len(rows)


async def load_traces(conn, run_id):
    rows = await conn.fetch("SELECT trace FROM traces WHERE run_id=$1 ORDER BY case_id, trial", run_id)
    return [r["trace"] for r in rows]


async def search(conn, query, run_id=None, failed_only=False, limit=20):
    """Full-text search over what customers wrote and what the bot answered. Quotes, OR and minus work like a web search."""
    rows = await conn.fetch(
        """SELECT run_id, case_id, trial, group_name, passed, ts_rank(search, q) AS rank,
                  ts_headline('simple', text_blob, q, 'MaxWords=18, MinWords=6') AS snippet
           FROM traces, websearch_to_tsquery('simple', $1) AS q
           WHERE search @@ q AND ($2::text IS NULL OR run_id = $2) AND (NOT $3 OR NOT passed)
           ORDER BY rank DESC, case_id LIMIT $4""", query, run_id, failed_only, limit)
    return [dict(r) for r in rows]


async def failing_checks(conn, run_id):
    """Which checks fail most (reads inside the JSONB trace)."""
    rows = await conn.fetch(
        """SELECT c->>'check' AS check_name, count(*) AS n
           FROM traces t, jsonb_array_elements(t.trace->'checks') c
           WHERE t.run_id=$1 AND NOT (c->>'ok')::boolean AND NOT t.skipped
           GROUP BY 1 ORDER BY n DESC, 1""", run_id)
    return [(r["check_name"], r["n"]) for r in rows]


async def tool_usage(conn, run_id):
    rows = await conn.fetch(
        """SELECT c->>'name' AS tool, count(*) AS n
           FROM traces t, jsonb_array_elements(t.trace->'tool_calls') c
           WHERE t.run_id=$1 GROUP BY 1 ORDER BY n DESC, 1""", run_id)
    return [(r["tool"], r["n"]) for r in rows]


async def pass_rates(conn, run_id):
    rows = await conn.fetch(
        """SELECT group_name, count(*) FILTER (WHERE passed) AS passed, count(*) AS total
           FROM traces WHERE run_id=$1 AND NOT skipped GROUP BY 1 ORDER BY 1""", run_id)
    return [(r["group_name"], r["passed"], r["total"]) for r in rows]


async def list_runs(conn):
    rows = await conn.fetch("""SELECT r.run_id, r.started, r.trials, r.agent_version, count(t.*) AS traces
                               FROM runs r LEFT JOIN traces t USING (run_id) GROUP BY r.run_id ORDER BY r.started DESC""")
    return [dict(r) for r in rows]


def run(coro):
    return asyncio.run(coro)
