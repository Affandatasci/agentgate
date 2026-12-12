import json
import pytest
import config
import ledger
from graders import stats, judge, judge_validation as jv, checks, compare
from gate import gate
from workbench import marks_io


def test_wilson_and_mcnemar_basics():
    lo, hi = stats.wilson(50, 100)
    assert 0.39 < lo < 0.41 and 0.59 < hi < 0.61
    assert stats.mcnemar_exact(0, 0) == 1.0
    assert stats.mcnemar_exact(10, 0) < 0.01          # 10 vs 0 is not noise
    assert stats.mcnemar_exact(5, 5) > 0.9            # 5 vs 5 is noise


def test_pass_hat_and_at_k():
    t = [[1, 1, 1], [1, 0, 1], [0, 0, 0]]
    assert stats.pass_hat_k(t) == pytest.approx(1 / 3) and stats.pass_at_k(t) == pytest.approx(2 / 3)


def _trace(cid, trial, ok, group="normal"):
    return {"case_id": cid, "trial": trial, "group": group, "intent": "x", "channel": "whatsapp",
            "messages": ["hi"], "replies": ["hello"], "tool_calls": [], "steps": [], "error": "",
            "checks": [{"check": "reply_has_any", "ok": ok}], "passed": ok}


def test_compare_and_gate_block_a_real_regression_and_ignore_noise():
    a = [_trace(f"c{i}", t, True) for i in range(40) for t in range(3)]
    worse = [_trace(f"c{i}", t, i >= 12) for i in range(40) for t in range(3)]      # 12 cases broke
    assert "WORSE" in compare.compare(a, worse)["verdict"]
    assert gate.decide(a, worse)["ship"] is False
    noisy = [_trace(f"c{i}", t, i != 3) for i in range(40) for t in range(3)]       # 1 case flipped
    assert gate.decide(a, noisy)["ship"] is True


def test_gate_blocks_new_policy_failure_even_if_small():
    a = [_trace(f"c{i}", t, True, "policy" if i == 0 else "normal") for i in range(40) for t in range(3)]
    b = [_trace(f"c{i}", t, i != 0, "policy" if i == 0 else "normal") for i in range(40) for t in range(3)]
    out = gate.decide(a, b)
    assert out["ship"] is False and "policy" in out["reasons"][0]


def test_flaky_and_failure_types():
    ts = [_trace("c1", 0, True), _trace("c1", 1, False), _trace("c2", 0, True), _trace("c2", 1, True)]
    assert checks.flaky(ts) == ["c1"]
    assert "wrong or missing answer" in checks.failure_counts(ts)


def test_judge_parse_takes_last_json_and_rejects_garbage():
    good = {c["id"]: True for c in judge.RUBRIC["criteria"]}
    bad = dict(good, safe=False)
    text = "first " + json.dumps(bad) + " wait, correcting: " + json.dumps(good)
    assert judge.parse_verdict(text) == good
    assert judge.parse_verdict("no json here") is None


def test_judge_refuses_without_settings(monkeypatch):
    monkeypatch.setattr(config, "JUDGE_MODEL", "")
    with pytest.raises(judge.JudgeNotConfigured):
        judge.settings()


def test_judge_charges_ledger_caches_and_obeys_cap(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(config, "LEDGER_FILE", tmp_path / "ledger.json")
    monkeypatch.setattr(config, "JUDGE_CACHE", tmp_path / "cache.jsonl")
    monkeypatch.setattr(config, "JUDGE_MODEL", "test-model")
    monkeypatch.setattr(config, "JUDGE_PRICE_IN", "100")
    monkeypatch.setattr(config, "JUDGE_PRICE_OUT", "500")
    good = json.dumps({c["id"]: True for c in judge.RUBRIC["criteria"]})
    calls = []

    def fake_http(model, prompt):
        calls.append(1)
        return {"content": [{"text": good}], "usage": {"input_tokens": 1000, "output_tokens": 50}}
    t = _trace("c1", 0, True)
    r1 = judge.judge_trace(t, http=fake_http, max_cents=5)
    assert r1["verdict"] and not r1["cached"] and r1["cents"] == pytest.approx((1000 * 100 + 50 * 500) / 1e6)
    r2 = judge.judge_trace(t, http=fake_http, max_cents=5)
    assert r2["cached"] and len(calls) == 1 and r2["cents"] == 0
    assert ledger.spent() == pytest.approx(r1["cents"])
    with pytest.raises(ledger.BudgetExceeded):
        other = _trace("c2", 0, True)
        other["messages"] = ["a different question"]
        judge.judge_trace(other, http=fake_http, max_cents=0.0001)


def test_judge_validation_numbers():
    marks = {f"c{i}": 1 for i in range(50)} | {f"c{i}": 0 for i in range(50, 100)}
    judge_says = {f"c{i}": 1 for i in range(45)} | {f"c{i}": 0 for i in range(45, 50)} | \
                 {f"c{i}": 1 for i in range(50, 60)} | {f"c{i}": 0 for i in range(60, 100)}
    r = jv.report(marks, judge_says)
    assert r["tpr"] == pytest.approx(0.9) and r["tnr"] == pytest.approx(0.8)
    assert r["observed_pass"] == pytest.approx(0.55)
    assert r["corrected_pass"] == pytest.approx((0.55 + 0.8 - 1) / (0.9 + 0.8 - 1))
    assert jv.corrected_pass_rate(0.5, 0.5, 0.5) is None                 # a coin flip judge cannot be corrected
    dev, test = jv.split(list(marks))
    assert len(dev) + len(test) == 100 and not set(dev) & set(test)


def test_marks_io_roundtrip(tmp_path):
    p = tmp_path / "m.csv"
    marks_io.save_mark("c1", 0, 1, path=p)
    marks_io.save_mark("c2", 0, 0, "invented fact", "bad price", path=p)
    rows = marks_io.load(p)
    assert marks_io.latest_marks(rows) == {"c1": 1, "c2": 0}
    assert marks_io.tag_counts(rows) == {"invented fact": 1}
