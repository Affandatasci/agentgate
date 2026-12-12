"""Database upgrades with Alembic (a tool that changes your Postgres tables step by step, keeping old data).
    python -m tools.migrate upgrade        bring the database to the newest layout (safe to run again)
    python -m tools.migrate current        which step the database is at
    python -m tools.migrate history        all steps
    python -m tools.migrate downgrade -1   undo the last step (asks nothing, so be careful)
Uses DATABASE_URL like the rest of AgentGate."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main(argv=None):
    from alembic import command
    from alembic.config import Config
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        sys.exit(__doc__)
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    what = argv[0]
    if what == "upgrade":
        command.upgrade(cfg, argv[1] if len(argv) > 1 else "head")
        print("database is at the newest layout")
    elif what == "downgrade":
        command.downgrade(cfg, argv[1] if len(argv) > 1 else "-1")
        print("stepped back")
    elif what == "current":
        command.current(cfg, verbose=True)
    elif what == "history":
        command.history(cfg)
    elif what == "stamp":
        command.stamp(cfg, argv[1] if len(argv) > 1 else "head")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
