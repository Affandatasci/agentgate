from graders import report
from gate import gate


def _t(cid, ok=True, skipped=False, group="normal"):
    return {"case_id": cid, "trial": 0, "group": group, "intent": "x", "channel": "whatsapp", "messages": ["hi"],
            "replies": ["hello"], "tool_calls": [], "steps": [], "error": "", "checks": [{"check": "reply_has_any", "ok": ok}],
            "passed": ok and not skipped, "skipped": skipped}


def test_report_does_not_count_skipped_as_failed():
    traces = [_t("a"), _t("b"), _t("c", skipped=True, group="real")]
    text = report.build_report(traces, "r")
    assert "Skipped (not run, not counted)" in text and "| real |" not in text
    assert "Overall: 2 of 2" in text


def test_gate_blocks_when_cases_that_ran_before_are_now_skipped():
    a = [_t(f"c{i}", group="real") for i in range(10)]
    b = [_t(f"c{i}", skipped=True, group="real") for i in range(10)]
    out = gate.decide(a, b)
    assert out["ship"] is False and "skipped" in out["reasons"][0]
