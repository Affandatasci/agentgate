"""One fresh pretend clinic per test case. In-memory, so cases never affect each other."""
import sqlite3
from pathlib import Path
from world.seed import seed

SCHEMA = (Path(__file__).parent / "schema.sql").read_text()


def new_world():
    conn = sqlite3.connect(":memory:", check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.executescript(SCHEMA)
    seed(conn)
    return conn
