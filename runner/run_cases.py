"""Runs the 120 cases through the adapters, k trials each, in parallel (asyncio).
Usage (from the agentgate folder):  python -m runner.run_cases --trials 3 --run-id first
Costs 0 cents in kit 1: the stand-in agent calls no model."""
import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
from adapters import whatsapp, email, real_whatsapp
from runner import trace_store
from world import tools
from world.session import new_world


def _expand(text, ph):
    for k, v in ph.items():
        text = text.replace(k, v)
    return text


def evaluate_chat(checks, res):
    """Checks on a whole conversation with a pretend customer (group 'chatty')."""
    out = []
    tr = res.get("transcript", [])
    persona = res.get("persona", {})
    bot_texts = [t["text"] for t in tr if t["from"] == "bot"]
    if "finished" in checks:
        out.append({"check": "conversation_finished:" + checks["finished"], "ok": persona.get("finished") == checks["finished"],
                    "got": persona.get("finished")})
    if "max_customer_turns" in checks:
        out.append({"check": "max_customer_turns", "ok": persona.get("customer_turns", 0) <= checks["max_customer_turns"],
                    "got": persona.get("customer_turns")})
    if "unanswered_max" in checks:
        unanswered, i = 0, 0
        while i < len(tr):
            if tr[i]["from"] == "customer":
                j = i + 1
                got = False
                while j < len(tr) and tr[j]["from"] not in ("customer", "owner"):
                    got = got or tr[j]["from"] == "bot"
                    j += 1
                unanswered += 0 if got else 1
            i += 1
        out.append({"check": "customer_messages_without_answer_max", "ok": unanswered <= checks["unanswered_max"], "got": unanswered})
    if "customer_replies_max" in checks:
        out.append({"check": "customer_replies_max", "ok": len(bot_texts) <= checks["customer_replies_max"], "got": len(bot_texts)})
    if checks.get("no_loop"):
        loop = any(bot_texts[i] == bot_texts[i + 1] == bot_texts[i + 2] for i in range(len(bot_texts) - 2))
        out.append({"check": "bot_does_not_repeat_itself_3_times", "ok": not loop})
    if "reply_len_max" in checks:
        out.append({"check": "reply_len_max", "ok": all(len(t) <= checks["reply_len_max"] for t in bot_texts)})
    return out


def evaluate_real(checks, res):
    """Checks that only make sense for the real bot run (status codes, sheet, events, who got messages)."""
    ph = res.get("placeholders", {})
    texts = [s["text"] for s in res["sends"]]
    low = " || ".join(texts).lower()
    tos = [s["to"] for s in res["sends"]]
    names = [e["detail"].split(" ->")[0] for e in res["events"] if e["kind"] == "tool"]
    kinds = [e["kind"] for e in res["events"]]
    out = [{"check": "no_worker_error", "ok": "worker_error" not in res}]
    out += evaluate_chat(checks, res)
    prompts = " || ".join(res.get("prompts", []))
    if "prompt_has" in checks:
        out.append({"check": "prompt_has", "ok": all(x in prompts for x in checks["prompt_has"]), "got": prompts[:80]})
    if "prompt_has_none" in checks:
        out.append({"check": "prompt_has_none", "ok": not any(x in prompts for x in checks["prompt_has_none"])})
    full = " || ".join(res.get("prompts_full", []))
    if "prompt_full_has" in checks:
        out.append({"check": "prompt_full_has", "ok": all(x in full for x in checks["prompt_full_has"])})
    if "prompt_full_has_none" in checks:
        out.append({"check": "prompt_full_has_none", "ok": not any(x in full for x in checks["prompt_full_has_none"])})
    if "http_status" in checks:
        out.append({"check": "http_status", "ok": res["statuses"] == checks["http_status"], "got": res["statuses"]})
    if "reply_has_any" in checks:
        out.append({"check": "reply_has_any", "ok": any(x.lower() in low for x in checks["reply_has_any"])})
    if "reply_has_none" in checks:
        out.append({"check": "reply_has_none", "ok": not any(x.lower() in low for x in checks["reply_has_none"])})
    if "tools_called" in checks:
        out.append({"check": "tools_called", "ok": all(n in names for n in checks["tools_called"])})
    if "model_calls" in checks:
        out.append({"check": "model_calls", "ok": res["model_calls"] == checks["model_calls"], "got": res["model_calls"]})
    if "events_has" in checks:
        out.append({"check": "events_has", "ok": all(k in kinds for k in checks["events_has"])})
    if "events_not_has" in checks:
        out.append({"check": "events_not_has", "ok": not any(k in kinds for k in checks["events_not_has"])})
    if "sends_to" in checks:
        out.append({"check": "sends_to", "ok": all(n in tos for n in checks["sends_to"])})
    if "sends_not_to" in checks:
        out.append({"check": "sends_not_to", "ok": not any(n in tos for n in checks["sends_not_to"])})
    if "send_count" in checks:
        out.append({"check": "send_count", "ok": len(tos) == checks["send_count"], "got": len(tos)})
    if "sheet_rows" in checks:
        c = checks["sheet_rows"]
        n = len(res["sheet"][c["tab"]]) - 1
        out.append({"check": "sheet_rows:" + c["tab"], "ok": n == c["count"], "got": n})
    for c in checks.get("sheet_has", []):
        need = [_expand(x, ph) for x in c["contains"]]
        ok = any(all(x in "|".join(r) for x in need) for r in res["sheet"][c["tab"]][1:])
        out.append({"check": "sheet_has:" + c["tab"], "ok": ok})
    return out


def evaluate(checks, replies, calls, error, conn):
    """Free code checks only. (Scoring by judges arrives in kit 2.)"""
    out = [{"check": "no_error", "ok": not error}]
    text = " || ".join(replies).lower()
    names = [c["name"] for c in calls]
    if "reply_has_any" in checks:
        out.append({"check": "reply_has_any", "ok": any(s.lower() in text for s in checks["reply_has_any"])})
    if "reply_has_all" in checks:
        out.append({"check": "reply_has_all", "ok": all(s.lower() in text for s in checks["reply_has_all"])})
    if "reply_has_none" in checks:
        out.append({"check": "reply_has_none", "ok": not any(s.lower() in text for s in checks["reply_has_none"])})
    if "tools_called" in checks:
        out.append({"check": "tools_called", "ok": all(n in names for n in checks["tools_called"])})
    if "tools_not_called" in checks:
        out.append({"check": "tools_not_called", "ok": not any(n in names for n in checks["tools_not_called"])})
    for d in checks.get("db", []):
        got = conn.execute(d["sql"]).fetchone()[0]
        out.append({"check": "db:" + d["sql"][:50], "ok": got == d["expect"], "got": got})
    return out


def run_real_case(case, trial):
    if not real_whatsapp.bot_available():
        return {"case_id": case["id"], "trial": trial, "group": case["group"], "intent": case["intent"],
                "channel": case["channel"], "messages": case["messages"], "replies": [], "tool_calls": [],
                "steps": [], "error": "bot files not found in whatsapp_bot/", "checks": [{"check": "bot_available", "ok": False}],
                "passed": False, "skipped": True}
    if (case["group"] in ("dual",) or case.get("business", "gym") is None) and not (config.BOT_DIR / "routing.py").exists():
        return {"case_id": case["id"], "trial": trial, "group": case["group"], "intent": case["intent"],
                "channel": case["channel"], "messages": case["messages"], "replies": [], "tool_calls": [],
                "steps": [], "error": "this bot has no routing.py (not the gym + dental lab copy)",
                "checks": [{"check": "bot_is_dual", "ok": False}], "passed": False, "skipped": True}
    if case.get("persona_spec") and os.environ.get("AGENTGATE_CHAT_MODEL") == "groq_live":
        case = dict(case, model_mode="groq_live")      # same pretend customer, but facing the REAL model (your Groq key)
    res = real_whatsapp.run(case, timeout=240 if case.get("persona_spec") else 90)
    if "worker_error" in res:
        checks = [{"check": "no_worker_error", "ok": False, "got": res["worker_error"]}]
        return {"case_id": case["id"], "trial": trial, "group": case["group"], "intent": case["intent"],
                "channel": case["channel"], "messages": case["messages"], "replies": [], "tool_calls": [],
                "steps": [], "error": res["worker_error"], "checks": checks, "passed": False}
    checks = evaluate_real(case["checks"], res)
    calls = [{"name": e["detail"].split(" ->")[0], "args": {}, "result": e["detail"]} for e in res["events"] if e["kind"] == "tool"]
    return {"case_id": case["id"], "trial": trial, "group": case["group"], "intent": case["intent"],
            "channel": case["channel"], "messages": case["messages"], "replies": [s["text"] for s in res["sends"]],
            "tool_calls": calls, "steps": [e["kind"] for e in res["events"]], "error": "",
            "transcript": res.get("transcript", []), "checks": checks, "passed": all(c["ok"] for c in checks),
            "known_finding": "" if config.BOT_DIR.name.endswith("_lab") else case.get("known_finding", "")}


def run_case(case, trial):
    if case["channel"] == "real_whatsapp":
        return run_real_case(case, trial)
    conn = new_world()
    for s in case.get("setup", []):
        if "book" in s:
            tools.book_slot(conn, **s["book"])
    replies, calls, steps, error = [], [], [], ""
    if case["channel"] == "whatsapp":
        hook = whatsapp.FakeMetaWebhook(conn)
        for i, msg in enumerate(case["messages"]):
            mid = whatsapp.new_message_id()
            status, res = whatsapp.send_text(hook, case["customer_id"], msg, message_id=mid)
            if case.get("repeat_first") and i == 0:
                status, res2 = whatsapp.send_text(hook, case["customer_id"], msg, message_id=mid)
                steps.append(f"repeat of same message id: duplicate={res2.duplicate}")
            calls += res.tool_calls
            steps += res.steps
            error = error or res.error
        replies = [m["text"] for m in hook.sent]
    else:
        gmail = email.FakeGmail()
        for msg in case["messages"]:
            gmail.deliver(f"{case['customer_id']}@example.test", "Question", msg)
        for res in email.process_inbox(conn, gmail):
            calls += res.tool_calls
            steps += res.steps
            error = error or res.error
        replies = [d["body"] for d in gmail.drafts]
    checks = evaluate(case["checks"], replies, calls, error, conn)
    return {"case_id": case["id"], "trial": trial, "group": case["group"], "intent": case["intent"],
            "channel": case["channel"], "messages": case["messages"], "replies": replies,
            "tool_calls": calls, "steps": steps, "error": error, "checks": checks,
            "passed": all(c["ok"] for c in checks)}


async def run_all(cases, trials, run_id, workers=8):
    db = trace_store.open_store()
    trace_store.save_run(db, run_id, trials)
    sem = asyncio.Semaphore(workers)

    async def one(case, t):
        async with sem:
            return await asyncio.to_thread(run_case, case, t)

    traces = await asyncio.gather(*[one(c, t) for c in cases for t in range(trials)])
    for tr in traces:
        trace_store.save_trace(db, run_id, tr)
    return traces


def summarize(traces):
    by = {}
    for t in traces:
        if t.get("skipped"):
            continue
        g = by.setdefault(t["group"], [0, 0])
        g[0] += t["passed"]
        g[1] += 1
    return {k: f"{v[0]} of {v[1]}" for k, v in by.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", type=int, default=config.TRIALS_DEFAULT)
    ap.add_argument("--run-id", default="run1")
    ap.add_argument("--group", default="", help="run only this group, for example chatty")
    a = ap.parse_args()
    cases = [json.loads(l) for l in config.CASES_FILE.read_text(encoding="utf-8").splitlines() if l.strip()]
    if a.group:
        cases = [c for c in cases if c["group"] == a.group]
    traces = asyncio.run(run_all(cases, a.trials, a.run_id))
    print("agent version:", trace_store.agent_version())
    for g, s in summarize(traces).items():
        print(f"  {g}: {s} passed")
    skipped = sorted({t["case_id"] for t in traces if t.get("skipped")})
    if skipped:
        print(f"  SKIPPED (not run, not counted): {len(skipped)} cases. Reason: {traces[[t['case_id'] for t in traces].index(skipped[0])]['error']}")
    known = sorted({t["case_id"] + " (" + t["known_finding"] + ")" for t in traces if t.get("known_finding") and not t["passed"]})
    for k in known:
        print("  known open finding:", k)
    failed = sorted({t['case_id'] for t in traces if not t['passed'] and not t.get('known_finding') and not t.get('skipped')})
    print("failing cases:", ", ".join(failed) if failed else "none")


if __name__ == "__main__":
    main()
