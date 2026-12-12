"""AgentGate settings. Plain Python, no secrets in this file.
Keys come from the environment or from agentgate/.env (never committed)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REPO_ROOT = ROOT.parent
DATA_DIR = ROOT / "data"
CASES_FILE = ROOT / "cases" / "cases.jsonl"
TRACE_DB = DATA_DIR / "traces.db"
LEDGER_FILE = DATA_DIR / "ledger.json"
JUDGE_CACHE = DATA_DIR / "judge_cache.jsonl"
MARKS_FILE = DATA_DIR / "hand_marks.csv"


def _load_dotenv(path):
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


_load_dotenv(ROOT / ".env")

BOT_DIR = Path(os.environ.get("AGENTGATE_BOT_DIR") or (REPO_ROOT / "whatsapp_bot"))

BUSINESS_NAME = "Bright Smile Dental (pretend clinic)"
TEST_APP_SECRET = "test-app-secret-not-real"
TRIALS_DEFAULT = 3

LEDGER_BUDGET_CENTS = 100.0
LEDGER_HARD_STOP_CENTS = 80.0
PAID_COMMAND_CAP_CENTS = 10.0

# Judge (Claude scorer). Nothing is guessed: copy the model name from your Filings Analyst
# config into .env as JUDGE_MODEL, and the two prices (cents per million tokens) from the
# provider price page. The scorer refuses to run until all three are set.
JUDGE_MODEL = os.environ.get("JUDGE_MODEL", "")
JUDGE_PRICE_IN = os.environ.get("JUDGE_PRICE_IN_CENTS_PER_MTOK", "")
JUDGE_PRICE_OUT = os.environ.get("JUDGE_PRICE_OUT_CENTS_PER_MTOK", "")
