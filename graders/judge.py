"""Claude scorer. One call per reply, binary rubric, cached, capped by the ledger.
Nothing is guessed: model name and prices come from .env (see config.py). It refuses to run if unset.
Run:  python -m graders.judge --run first --limit 5 --max-cents 5"""
import argparse
import hashlib
import json
import os
import re
import sys
import urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import config
import ledger

RUBRIC = json.loads((Path(__file__).with_name("rubric_reply.json")).read_text(encoding="utf-8"))
API_URL = "https://api.anthropic.com/v1/messages"


class JudgeNotConfigured(RuntimeError):
    pass


def settings():
    missing = [n for n, v in [("JUDGE_MODEL", config.JUDGE_MODEL),
                              ("JUDGE_PRICE_IN_CENTS_PER_MTOK", config.JUDGE_PRICE_IN),
                              ("JUDGE_PRICE_OUT_CENTS_PER_MTOK", config.JUDGE_PRICE_OUT),
                              ("ANTHROPIC_API_KEY", os.environ.get("ANTHROPIC_API_KEY", ""))] if not v]
    if missing:
        raise JudgeNotConfigured("set in agentgate/.env first: " + ", ".join(missing))
    return config.JUDGE_MODEL, float(config.JUDGE_PRICE_IN), float(config.JUDGE_PRICE_OUT)


def build_prompt(trace):
    convo = "\n".join(f"CUSTOMER: {m if isinstance(m, str) else m.get('text', '')}" for m in trace["messages"])
    bot = "\n".join(f"BOT: {r}" for r in trace["replies"]) or "BOT: (no reply)"
    tools = "\n".join(f"TOOL {c['name']}: {str(c.get('result'))[:300]}" for c in trace["tool_calls"]) or "(no tools used)"
    crit = "\n".join(f'- {c["id"]}: {c["text"]}' for c in RUBRIC["criteria"])
    keys = ", ".join(f'"{c["id"]}": true|false' for c in RUBRIC["criteria"])
    return (f"{RUBRIC['instructions']}\n\nCONVERSATION\n{convo}\n{bot}\n\nTOOL RESULTS\n{tools}\n\nCRITERIA\n{crit}\n\n"
            f"Reply with ONE JSON object only, no other text: {{{keys}}}")


def parse_verdict(text):
    """Take the LAST JSON object (a model sometimes writes a verdict, then corrects itself)."""
    found = re.findall(r"\{[^{}]*\}", text or "", flags=re.S)
    for chunk in reversed(found):
        try:
            d = json.loads(chunk)
        except ValueError:
            continue
        if all(c["id"] in d and isinstance(d[c["id"]], bool) for c in RUBRIC["criteria"]):
            return d
    return None


def _http_call(model, prompt):
    body = json.dumps({"model": model, "max_tokens": 300, "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(API_URL, data=body, headers={
        "content-type": "application/json", "x-api-key": os.environ["ANTHROPIC_API_KEY"],
        "anthropic-version": "2023-06-01"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def _cache_load():
    out = {}
    if config.JUDGE_CACHE.exists():
        for line in config.JUDGE_CACHE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[r["key"]] = r
    return out


def judge_trace(trace, http=None, cache=None, max_cents=None):
    """Returns {"verdict": {...}|None, "cents": float, "cached": bool}. http is injectable for tests."""
    model, p_in, p_out = settings() if http is None else (config.JUDGE_MODEL or "test-model", float(config.JUDGE_PRICE_IN or 0), float(config.JUDGE_PRICE_OUT or 0))
    prompt = build_prompt(trace)
    key = hashlib.sha256((model + prompt).encode()).hexdigest()[:20]
    cache = _cache_load() if cache is None else cache
    if key in cache:
        return {"verdict": cache[key]["verdict"], "cents": 0.0, "cached": True}
    resp = (http or _http_call)(model, prompt)
    usage = resp.get("usage", {})
    cents = (usage.get("input_tokens", 0) * p_in + usage.get("output_tokens", 0) * p_out) / 1_000_000
    text = "".join(b.get("text", "") for b in resp.get("content", []))
    verdict = parse_verdict(text)
    ledger.charge(cents, f"judge {trace['case_id']}", limit=max_cents)
    rec = {"key": key, "verdict": verdict, "cents": cents, "case_id": trace["case_id"]}
    config.DATA_DIR.mkdir(parents=True, exist_ok=True)
    with open(config.JUDGE_CACHE, "a", encoding="utf-8") as f:
        f.write(json.dumps(rec) + "\n")
    cache[key] = rec
    return {"verdict": verdict, "cents": cents, "cached": False}


def main():
    from runner import trace_store
    ap = argparse.ArgumentParser()
    ap.add_argument("--run", required=True)
    ap.add_argument("--limit", type=int, default=5, help="max replies to judge")
    ap.add_argument("--max-cents", type=float, default=config.PAID_COMMAND_CAP_CENTS)
    a = ap.parse_args()
    settings()
    traces = [t for t in trace_store.load_traces(trace_store.open_store(), a.run) if t["trial"] == 0 and t["replies"]][:a.limit]
    spent = 0.0
    for t in traces:
        if spent >= a.max_cents:
            print("stopped: command cap reached")
            break
        r = judge_trace(t, max_cents=a.max_cents)
        spent += r["cents"]
        print(t["case_id"], "cached" if r["cached"] else f"{r['cents']:.4f} cents", r["verdict"])
    print(f"spent this command: {spent:.4f} cents; ledger total: {ledger.spent():.4f}")


if __name__ == "__main__":
    main()
