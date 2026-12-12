"""Live recordings (what the live bot really said to pretend or real customers) and release flags, in Postgres.
All functions take an open asyncpg connection made by store.pg_store.connect()."""
import json


async def insert(conn, user_text, reply, source="whatsapp", customer_hash="", business="", ok=True, flags=None, agent_version=""):
    return await conn.fetchval(
        """INSERT INTO recordings(source, customer_hash, business, user_text, reply, ok, flags, agent_version)
           VALUES ($1,$2,$3,$4,$5,$6,$7,$8) RETURNING id""",
        source, customer_hash, business, user_text, reply, ok, flags or [], agent_version)


async def totals(conn, days=7):
    r = await conn.fetchrow(
        """SELECT count(*) AS n, count(*) FILTER (WHERE jsonb_array_length(flags) > 0) AS flagged,
                  count(*) FILTER (WHERE NOT ok) AS not_sent
           FROM recordings WHERE created > now() - make_interval(days => $1)""", days)
    return dict(r)


async def per_day(conn, days=14):
    rows = await conn.fetch(
        """SELECT date_trunc('day', created)::date AS day, count(*) AS n,
                  count(*) FILTER (WHERE jsonb_array_length(flags) > 0) AS flagged
           FROM recordings WHERE created > now() - make_interval(days => $1) GROUP BY 1 ORDER BY 1""", days)
    return [dict(r) for r in rows]


async def flag_counts(conn, days=14):
    rows = await conn.fetch(
        """SELECT f AS flag, count(*) AS n FROM recordings, jsonb_array_elements_text(flags) f
           WHERE created > now() - make_interval(days => $1) GROUP BY 1 ORDER BY n DESC, 1""", days)
    return [(r["flag"], r["n"]) for r in rows]


async def recent(conn, limit=50, flagged_only=False):
    rows = await conn.fetch(
        """SELECT r.id, r.created, r.business, r.user_text, r.reply, r.ok, r.flags, s.passed AS score_passed, s.method
           FROM recordings r LEFT JOIN recording_scores s ON s.recording_id = r.id
           WHERE (NOT $2 OR jsonb_array_length(r.flags) > 0) ORDER BY r.created DESC, r.id DESC LIMIT $1""", limit, flagged_only)
    return [dict(r) for r in rows]


async def unscored(conn, limit=20):
    rows = await conn.fetch(
        """SELECT r.id, r.user_text, r.reply, r.flags FROM recordings r
           WHERE NOT EXISTS (SELECT 1 FROM recording_scores s WHERE s.recording_id = r.id)
           ORDER BY r.id DESC LIMIT $1""", limit)
    return [dict(r) for r in rows]


async def save_score(conn, recording_id, method, verdict, passed):
    await conn.execute(
        """INSERT INTO recording_scores(recording_id, method, verdict, passed) VALUES ($1,$2,$3,$4)
           ON CONFLICT (recording_id) DO UPDATE SET method=EXCLUDED.method, verdict=EXCLUDED.verdict, passed=EXCLUDED.passed, scored=now()""",
        recording_id, method, verdict, bool(passed))


async def score_summary(conn):
    rows = await conn.fetch("SELECT method, count(*) AS n, count(*) FILTER (WHERE passed) AS passed FROM recording_scores GROUP BY 1 ORDER BY 1")
    return [dict(r) for r in rows]


async def set_flag(conn, name, value):
    await conn.execute(
        """INSERT INTO release_flags(name, value) VALUES ($1,$2)
           ON CONFLICT (name) DO UPDATE SET value=EXCLUDED.value, updated=now()""", name, value)


async def get_flag(conn, name):
    return await conn.fetchval("SELECT value FROM release_flags WHERE name=$1", name)


async def all_flags(conn):
    return [dict(r) for r in await conn.fetch("SELECT name, value, updated FROM release_flags ORDER BY name")]
