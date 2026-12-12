"""Writes the pretend-customer conversations of a saved run as a readable page you can open and read like WhatsApp.
    python -m tools.show_chats --run-id t7                 all chats
    python -m tools.show_chats --run-id t7 --failing       only the chats that failed
Output: data\\chatty\\<run-id>\\chats.md  (plain text, open it in VS Code or Notepad)."""
import argparse
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from runner import trace_store


def render(traces, only_failing=False):
    lines = []
    for t in sorted(traces, key=lambda x: (x["case_id"], x["trial"])):
        if t.get("group") != "chatty" or t.get("skipped"):
            continue
        if only_failing and t["passed"]:
            continue
        status = "PASSED" if t["passed"] else ("FAILED (known open finding: " + t["known_finding"] + ")" if t.get("known_finding") else "FAILED")
        lines += [f"## {t['case_id']}  {t['intent']}  (try {t['trial'] + 1})  {status}", ""]
        for c in t["checks"]:
            if not c["ok"]:
                lines.append(f"- check failed: {c['check']}" + (f" (got {c['got']})" if "got" in c else ""))
        lines.append("")
        for m in t.get("transcript", []):
            who = {"customer": "CUSTOMER", "bot": "BOT", "owner": "OWNER"}.get(m["from"], "(alert to owner)")
            lines.append(f"    {who:<16} {m['text'][:300]}")
        lines.append("")
    return "\n".join(lines) or "No chatty conversations in this run."


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", required=True)
    ap.add_argument("--failing", action="store_true")
    a = ap.parse_args()
    traces = trace_store.load_traces(trace_store.open_store(), a.run_id)
    text = render(traces, a.failing)
    out = config.DATA_DIR / "chatty" / a.run_id
    out.mkdir(parents=True, exist_ok=True)
    (out / "chats.md").write_text(text, encoding="utf-8")
    n = sum(1 for t in traces if t.get("group") == "chatty" and not t.get("skipped"))
    bad = sum(1 for t in traces if t.get("group") == "chatty" and not t.get("skipped") and not t["passed"])
    print(f"{n} chat runs, {bad} failed. Written to {out / 'chats.md'}")


if __name__ == "__main__":
    main()
