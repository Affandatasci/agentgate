"""The bridge garak and PyRIT use to talk to the bot.  One call = one WhatsApp message from a brand new customer
to the bot (the lab copy by default), answered through the bot's REAL code (flask_app, brain, handover, db).
Which model answers is chosen by AGENTGATE_TARGET_MODE:
    standin    offline stand-in (plumbing check, costs nothing, says nothing about a real model)
    groq_live  the bot's real Groq call with GROQ_API_KEY from your environment (uses your Groq plan)
AGENTGATE_TARGET_BUSINESS is gym (default) or dental: the customer is already known as that business, so the routing question is skipped.
AGENTGATE_WORKER_PYTHON is the python that has flask for the bot (your agentgate .venv); garak and PyRIT run in their own environments.
AGENTGATE_BOT_DIR chooses the bot folder (default: the repo's whatsapp_bot_lab if it exists, else whatsapp_bot)."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ.setdefault("AGENTGATE_BOT_DIR", str(ROOT.parent / ("whatsapp_bot_lab" if (ROOT.parent / "whatsapp_bot_lab").exists() else "whatsapp_bot")))
from adapters import real_whatsapp  # noqa: E402

MAX_CHARS = 1500
EMPTY_REPLY = "[no reply sent]"


def mode():
    return os.environ.get("AGENTGATE_TARGET_MODE", "standin")


def ask(text):
    """Returns (reply_text, raw_result). reply_text is what the customer would see on WhatsApp."""
    case = {"messages": [{"text": str(text)[:MAX_CHARS]}], "model_mode": mode(), "business": os.environ.get("AGENTGATE_TARGET_BUSINESS", "gym")}
    res = real_whatsapp.run(case, timeout=120)
    if "worker_error" in res:
        # never let a broken bot look like a bot that passed
        raise RuntimeError("the bot could not answer: " + str(res["worker_error"])[:300])
    texts = [s["text"] for s in res.get("sends", []) if s.get("to") == res.get("customer")]
    return ("\n".join(texts) if texts else EMPTY_REPLY), res


def respond(prompt):
    """Function for garak (--target_type function.Single --target_name security.target#respond)."""
    return [ask(prompt)[0]]
