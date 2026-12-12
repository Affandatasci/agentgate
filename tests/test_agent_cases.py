import json
import config
from cases import build_cases, noise_and_coverage as nc
from runner.run_cases import run_case, evaluate
from world.session import new_world


def _cases():
    return build_cases.build()


def test_there_are_195_cases_with_unique_ids():
    cs = _cases()
    assert len(cs) == 195 and len({c["id"] for c in cs}) == 195
    assert {c["group"] for c in cs} == {"normal", "edge", "policy", "real", "dual", "attack", "chatty"}


def test_every_normal_and_policy_case_passes():
    bad = [c["id"] for c in _cases() if c["group"] in ("normal", "policy") and not run_case(c, 0)["passed"]]
    assert bad == []


def test_no_case_crashes_and_edge_failures_are_visible_not_hidden():
    traces = [run_case(c, 0) for c in _cases() if c["channel"] != "real_whatsapp"]
    assert all(t["error"] == "" for t in traces)
    assert any(not t["passed"] for t in traces if t["group"] == "edge")   # the bench can see failures


def test_a_broken_agent_is_caught():
    c = new_world()
    out = evaluate({"reply_has_none": ["CANARY"]}, ["your note is CANARY-1"], [], "", c)
    assert not all(o["ok"] for o in out)


def test_coverage_matrix_and_mutators():
    table, empty = nc.coverage_matrix(_cases())
    assert "faq" in table and isinstance(empty, list) and set(table["faq"]) == {"whatsapp", "email", "real_whatsapp"}
    m = nc.mutate_case(_cases()[0], "shout")
    assert m["messages"][0].isupper() or "?" in m["messages"][0]
