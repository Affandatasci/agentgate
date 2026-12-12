"""Parent side: runs the worker in a separate Python process and returns its result."""
import json
import os
import subprocess
import sys
from pathlib import Path
import config

WORKER = Path(__file__).with_name("real_whatsapp_worker.py")


def bot_available():
    return (config.BOT_DIR / "flask_app.py").exists()


def run(case, timeout=90):
    payload = dict(case, bot_dir=str(config.BOT_DIR))
    p = subprocess.run([os.environ.get("AGENTGATE_WORKER_PYTHON") or sys.executable, "-I", str(WORKER)], input=json.dumps(payload), capture_output=True,
                       text=True, timeout=timeout)
    lines = [l for l in p.stdout.splitlines() if l.startswith("{")]
    if not lines:
        return {"worker_error": "no output. stderr: " + p.stderr[-800:]}
    return json.loads(lines[-1])
