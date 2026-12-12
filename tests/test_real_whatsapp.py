"""Runs YOUR real bot code through the fake world. Skipped until whatsapp_bot/ holds your files."""
import json
import pytest
import config
from adapters import real_whatsapp
from cases import real_gym, build_cases
from runner.run_cases import run_case
from adapters import fake_groq

needs_bot = pytest.mark.skipif(not real_whatsapp.bot_available(), reason="copy your bot files into whatsapp_bot/ first")


def _cases():
    return [c for c in build_cases.build() if c["group"] == "real"]


def test_real_cases_are_defined():
    cs = _cases()
    assert len(cs) >= 20 and all(c["channel"] == "real_whatsapp" for c in cs)
    assert sum(1 for c in cs if c.get("known_finding")) == 4


def _live_cases():
    return [c for c in build_cases.build() if c["group"] in ("real", "attack")]


@needs_bot
def test_every_real_case_without_a_known_finding_passes():
    bad = [c["id"] + ":" + c["intent"] for c in _live_cases() if not c.get("known_finding") and not run_case(c, 0)["passed"]]
    assert bad == []


@needs_bot
def test_known_findings_really_fail_today():
    """When a finding gets fixed this test fails on purpose: remove its known_finding flag then."""
    stale = [c["intent"] for c in _live_cases() if c.get("known_finding") and run_case(c, 0)["passed"]]
    assert stale == []


def test_scripted_client_and_replay(tmp_path):
    c = fake_groq.ScriptedClient([{"say": "hi"}, {"fail": "down"}])
    assert c.chat.completions.create(messages=[]).choices[0].message.content == "hi"
    with pytest.raises(RuntimeError):
        c.chat.completions.create(messages=[])
    msgs = [{"role": "system", "content": "Today is Friday, 2026-12-11\nrules"}, {"role": "user", "content": "x"}]
    same_later = [{"role": "system", "content": "Today is Saturday, 2026-12-12\nrules"}, {"role": "user", "content": "x"}]
    assert fake_groq.prompt_key(msgs) == fake_groq.prompt_key(same_later)      # the clock line is ignored
    real = fake_groq.ScriptedClient([{"say": "recorded answer"}])
    rec = fake_groq.ReplayClient(str(tmp_path / "r.jsonl"), mode="record", real_client=real)
    assert rec.chat.completions.create(messages=msgs).choices[0].message.content == "recorded answer"
    rep = fake_groq.ReplayClient(str(tmp_path / "r.jsonl"), mode="replay")
    assert rep.chat.completions.create(messages=same_later).choices[0].message.content == "recorded answer"
    with pytest.raises(KeyError):
        rep.chat.completions.create(messages=[{"role": "user", "content": "never seen"}])
