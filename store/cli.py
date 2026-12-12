"""Command line for the Postgres store.   python -m store.cli <command>
  push --run NAME            copy a saved run from data\\traces.db into Postgres (one batched transaction)
  runs                       list runs stored in Postgres
  rates --run NAME           pass rate by group, read from Postgres
  failures --run NAME        which checks fail most (JSONB query)
  tools --run NAME           how often each tool was called (JSONB query)
  search "words" [--run NAME] [--failed]    full-text search over customer messages and bot replies
Set DATABASE_URL, for example (local):  $env:DATABASE_URL = 'postgresql://postgres@localhost:55432/postgres'"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from runner import trace_store
from store import pg_store as pg


async def _main(a):
    conn = await pg.connect()
    try:
        await pg.init_schema(conn)
        if a.cmd == "push":
            db = trace_store.open_store()
            traces = trace_store.load_traces(db, a.run)
            if not traces:
                print(f"no run named {a.run} in data\\traces.db")
                return
            row = db.execute("SELECT trials, agent_version FROM runs WHERE run_id=?", (a.run,)).fetchone()
            n = await pg.save_run(conn, a.run, row[0], row[1], traces)
            print(f"pushed {n} traces of run {a.run} to Postgres")
        elif a.cmd == "runs":
            for r in await pg.list_runs(conn):
                print(f"{r['run_id']:12} traces={r['traces']:5} trials={r['trials']} agent={r['agent_version']}")
        elif a.cmd == "rates":
            for g, p, t in await pg.pass_rates(conn, a.run):
                print(f"{g:8} {p} of {t}")
        elif a.cmd == "failures":
            for name, n in await pg.failing_checks(conn, a.run) or [("none", 0)]:
                print(f"{name}: {n}")
        elif a.cmd == "tools":
            for name, n in await pg.tool_usage(conn, a.run):
                print(f"{name}: {n}")
        elif a.cmd == "search":
            hits = await pg.search(conn, a.query, a.run, a.failed)
            for h in hits:
                print(f"{h['run_id']} {h['case_id']} trial {h['trial']} {'pass' if h['passed'] else 'FAIL'}: {h['snippet']}")
            print(f"{len(hits)} hits")
    finally:
        await conn.close()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("push", "rates", "failures", "tools"):
        sub.add_parser(name).add_argument("--run", required=True)
    sub.add_parser("runs")
    s = sub.add_parser("search")
    s.add_argument("query")
    s.add_argument("--run")
    s.add_argument("--failed", action="store_true")
    a = ap.parse_args()
    pg.run(_main(a))


if __name__ == "__main__":
    main()
