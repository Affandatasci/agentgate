"""The gym + dental lab copy: built from YOUR bot files, then every real, dual and attack case must pass,
including the 5 problems the live bot has today."""
import pytest
import config
from adapters import real_whatsapp
from cases import build_cases
from lab import make_lab_copy
from runner.run_cases import run_case

needs_bot = pytest.mark.skipif(not real_whatsapp.bot_available(), reason="copy your bot files into whatsapp_bot/ first")


@pytest.fixture(scope="module")
def lab(tmp_path_factory):
    texts, problems = make_lab_copy.apply_edits(config.BOT_DIR)
    assert problems == []
    dest = tmp_path_factory.mktemp("x") / "whatsapp_bot_lab"
    dest.mkdir()
    for f, t in texts.items():
        (dest / f).write_text(t, encoding="utf-8")
    return dest


@needs_bot
def test_edits_stop_when_a_bot_file_is_different(tmp_path):
    for f in make_lab_copy.COPY_FILES:
        (tmp_path / f).write_text((config.BOT_DIR / f).read_text(encoding="utf-8"), encoding="utf-8")
    (tmp_path / "handover.py").write_text("print('a different file')", encoding="utf-8")
    texts, problems = make_lab_copy.apply_edits(tmp_path)
    assert problems and any("handover.py" in p for p in problems)


@needs_bot
def test_every_case_passes_on_the_lab_copy(lab, monkeypatch):
    monkeypatch.setattr(config, "BOT_DIR", lab)
    cases = [c for c in build_cases.build() if c["group"] in ("real", "dual", "attack")]
    assert len(cases) == 50
    bad = [c["id"] + ":" + c["intent"] for c in cases if not run_case(c, 0)["passed"]]
    assert bad == []


@needs_bot
def test_dual_cases_are_skipped_on_the_old_bot():
    dual = [c for c in build_cases.build() if c["group"] == "dual"][0]
    t = run_case(dual, 0)
    assert t["skipped"] and not t["passed"]
