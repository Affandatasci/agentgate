"""Command line for live recordings and release flags.
    python -m store.rec_cli stats                    totals, per day, flag counts, score summary
    python -m store.rec_cli recent --limit 20 [--flagged]
    python -m store.rec_cli import-file recordings.jsonl     load recordings saved to a file (one JSON per line)
    python -m store.rec_cli flag-set live_version v2
    python -m store.rec_cli flag-get live_version
Uses DATABASE_URL like the rest of AgentGate. Run  python -m tools.migrate upgrade  once first."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from store import pg_store, recordings


async def _main(a):
    conn = await pg_store.connect()
    try:
        if a.cmd == "stats":
            print("last 7 days:", await recordings.totals(conn))
            for d in await recordings.per_day(conn):
                print(f"  {d['day']}: {d['n']} recordings, {d['flagged']} flagged")
            print("flags:", await recordings.flag_counts(conn) or "none")
            print("scores:", await recordings.score_summary(conn) or "none yet")
        elif a.cmd == "recent":
            for r in await recordings.recent(conn, a.limit, a.flagged):
                print(f"#{r['id']} {r['created']:%Y-%m-%d %H:%M} flags={r['flags']}\n   customer: {r['user_text'][:120]}\n   bot:      {r['reply'][:120]}")
        elif a.cmd == "import-file":
            n = 0
            for line in Path(a.file).read_text(encoding="utf-8").splitlines():
                if line.strip():
                    r = json.loads(line)
                    await recordings.insert(conn, r.get("user_text", ""), r.get("reply", ""), r.get("source", "whatsapp"),
                                            r.get("customer_hash", ""), r.get("business", ""), r.get("ok", True), r.get("flags", []),
                                            r.get("agent_version", ""))
                    n += 1
            print(f"imported {n} recordings")
        elif a.cmd == "flag-set":
            await recordings.set_flag(conn, a.name, a.value)
            print(f"{a.name} = {a.value}")
        elif a.cmd == "flag-get":
            print(await recordings.get_flag(conn, a.name))
    finally:
        await conn.close()


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("stats")
    r = sub.add_parser("recent")
    r.add_argument("--limit", type=int, default=20)
    r.add_argument("--flagged", action="store_true")
    i = sub.add_parser("import-file")
    i.add_argument("file")
    s = sub.add_parser("flag-set")
    s.add_argument("name"); s.add_argument("value")
    g = sub.add_parser("flag-get")
    g.add_argument("name")
    import asyncpg
    try:
        pg_store.run(_main(ap.parse_args()))
    except asyncpg.exceptions.UndefinedTableError as e:
        sys.exit("The tables are not there yet (" + str(e) + "). Run once:  python -m tools.migrate upgrade")


if __name__ == "__main__":
    main()
