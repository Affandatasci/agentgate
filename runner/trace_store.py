"""Saves every run and every trace in a local SQLite file (data/traces.db)."""
import hashlib
import json
import sqlite3
import time
import config

ROOT = config.ROOT


def agent_version():
    """Fingerprint of what is under test: the prompt file plus the agent code."""
    h = hashlib.sha256()
    for p in [ROOT / "agent" / "prompts" / "system_v1.md", ROOT / "agent" / "core.py", ROOT / "agent" / "service.py"]:
        h.update(p.read_bytes())
    return h.hexdigest()[:12]


def open_store(path=None):
    path = path or config.TRACE_DB
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path))
    db.executescript("""
      CREATE TABLE IF NOT EXISTS runs(run_id TEXT PRIMARY KEY, started REAL, trials INTEGER, agent_version TEXT);
      CREATE TABLE IF NOT EXISTS traces(run_id TEXT, case_id TEXT, trial INTEGER, group_name TEXT,
                                        passed INTEGER, trace_json TEXT,
                                        PRIMARY KEY(run_id, case_id, trial));""")
    return db


def save_run(db, run_id, trials):
    db.execute("INSERT OR REPLACE INTO runs VALUES (?,?,?,?)", (run_id, time.time(), trials, agent_version()))
    db.commit()


def save_trace(db, run_id, trace):
    db.execute("INSERT OR REPLACE INTO traces VALUES (?,?,?,?,?,?)",
               (run_id, trace["case_id"], trace["trial"], trace["group"], int(trace["passed"]),
                json.dumps(trace, ensure_ascii=False)))
    db.commit()


def load_traces(db, run_id):
    return [json.loads(r[0]) for r in db.execute("SELECT trace_json FROM traces WHERE run_id=?", (run_id,))]
