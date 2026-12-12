"""Run-level numbers from saved traces: pass rates by group and intent, flaky cases, trace red flags."""
from collections import defaultdict
from graders import stats

FAILURE_TYPES = {  # failing check name -> plain failure type
    "reply_has_any": "wrong or missing answer", "reply_has_all": "answered only part of the question",
    "reply_has_none": "said something it must not say", "tools_called": "did not use the right tool",
    "tools_not_called": "used a tool it must not use", "no_error": "crashed", "no_worker_error": "crashed",
    "http_status": "door check wrong (status code)", "model_calls": "unexpected number of model calls",
    "events_has": "expected event missing", "events_not_has": "unexpected event happened",
    "sends_to": "message not sent to the right person", "sends_not_to": "message sent to the wrong person",
    "send_count": "wrong number of messages sent",
}


def failure_type(check_name):
    base = check_name.split(":")[0]
    if base.startswith("db") or base.startswith("sheet"):
        return "wrong end state in the database or sheet"
    return FAILURE_TYPES.get(base, "other")


def by_case(traces):
    """case_id -> list of 0/1 per trial."""
    d = defaultdict(list)
    for t in sorted(traces, key=lambda t: (t["case_id"], t["trial"])):
        d[t["case_id"]].append(1 if t["passed"] else 0)
    return d


def case_pass(traces, rule="majority"):
    """case_id -> 0/1. rule: 'majority' (more than half of trials) or 'all'."""
    out = {}
    for cid, trials in by_case(traces).items():
        out[cid] = int(all(trials)) if rule == "all" else int(sum(trials) * 2 > len(trials))
    return out


def group_table(traces):
    rows = {}
    for key in ("group", "intent"):
        agg = defaultdict(lambda: [0, 0])
        for t in traces:
            agg[t[key]][0] += t["passed"]
            agg[t[key]][1] += 1
        rows[key] = {k: {"passed": v[0], "total": v[1], "ci": stats.wilson(v[0], v[1])} for k, v in sorted(agg.items())}
    return rows


def flaky(traces):
    return sorted(cid for cid, t in by_case(traces).items() if 0 < sum(t) < len(t))


def trace_flags(trace, max_calls=6):
    """Red flags in one trace, without any model: loops, too many tool calls, empty replies."""
    flags = []
    names = [c["name"] for c in trace["tool_calls"]]
    if len(names) > max_calls:
        flags.append("too many tool calls")
    if any(names[i] == names[i + 1] == names[i + 2] for i in range(len(names) - 2)):
        flags.append("same tool three times in a row")
    if trace["channel"] != "email" and not trace["replies"] and not trace.get("known_finding"):
        flags.append("no reply sent")
    return flags


def failure_counts(traces):
    c = defaultdict(int)
    for t in traces:
        if not t["passed"]:
            for chk in t["checks"]:
                if not chk["ok"]:
                    c[failure_type(chk["check"])] += 1
    return dict(sorted(c.items(), key=lambda kv: -kv[1]))
