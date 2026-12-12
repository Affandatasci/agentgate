"""Scores a SAMPLE of live recordings (the AFTER step). Two methods:
  code    free rule checks on the saved text (default)
  claude  the Claude scorer from graders/judge.py, ONLY with --judge; costs money, capped by the ledger
    python -m tools.score_recordings --limit 20
    python -m tools.score_recordings --limit 5 --judge --max-cents 5
A recording passes the code method when it has none of these rule flags: empty_reply, long_reply, leaks_internals, same_reply_twice."""
import argparse
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from store import pg_store, recordings

BAD_FLAGS = ("empty_reply", "long_reply", "leaks_internals", "same_reply_twice")


def code_verdict(rec):
    bad = [f for f in rec["flags"] if f in BAD_FLAGS]
    return {"bad_flags": bad}, not bad


def as_trace(rec):
    return {"case_id": f"rec-{rec['id']}", "messages": [rec["user_text"]], "replies": [rec["reply"]], "tool_calls": []}


async def score(limit, use_judge, max_cents, http=None):
    conn = await pg_store.connect()
    done = {"code": 0, "claude": 0, "cents": 0.0}
    try:
        for rec in await recordings.unscored(conn, limit):
            if use_judge:
                from graders import judge
                r = judge.judge_trace(as_trace(rec), http=http, max_cents=max_cents)
                done["cents"] += r["cents"]
                v = r["verdict"] or {}
                await recordings.save_score(conn, rec["id"], "claude", v, bool(v) and all(v.values()))
                done["claude"] += 1
                if done["cents"] >= max_cents:
                    break
            else:
                verdict, ok = code_verdict(rec)
                await recordings.save_score(conn, rec["id"], "code", verdict, ok)
                done["code"] += 1
    finally:
        await conn.close()
    return done


def main():
    import config
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=20)
    ap.add_argument("--judge", action="store_true")
    ap.add_argument("--max-cents", type=float, default=config.PAID_COMMAND_CAP_CENTS)
    a = ap.parse_args()
    if a.judge:
        from graders import judge
        judge.settings()                         # refuses with a plain message when .env is not filled in
    print(pg_store.run(score(a.limit, a.judge, a.max_cents)))


if __name__ == "__main__":
    main()
