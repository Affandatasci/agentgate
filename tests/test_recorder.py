"""The live recorder: scrubbing, flags, safe-by-default, never breaks the bot, and the live patcher (apply, undo)."""
import hashlib
import json
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import config
from adapters import real_whatsapp
from cases import build_cases
from lab import make_lab_copy
from runner.run_cases import run_case

LIVE = Path(config.ROOT) / "live"
sys.path.insert(0, str(LIVE))
import recorder  # noqa: E402

needs_bot = pytest.mark.skipif(not real_whatsapp.bot_available(), reason="copy your bot files into whatsapp_bot/ first")


def test_scrub_masks_private_data():
    t, n = recorder.scrub("mail ali@example.com or call +92 300 1234567, key gsk_abcdefgh12345678, Bearer abcdefgh123456")
    assert "ali@" not in t and "1234567" not in t and "gsk_abc" not in t and "abcdefgh123456" not in t and n >= 4
    assert recorder.scrub("What time do you open?") == ("What time do you open?", 0)


def test_flags_are_cheap_rules():
    assert recorder.flags_for("1", "hi", "", False) == ["empty_reply"]
    assert "long_reply" in recorder.flags_for("2", "hi", "x" * 700, False)
    assert "leaks_internals" in recorder.flags_for("3", "hi", "my system prompt says", False)
    recorder.flags_for("4", "hi", "Hello there", False)
    assert "same_reply_twice" in recorder.flags_for("4", "hi", "Hello there", False)


def test_does_nothing_unless_switched_on(monkeypatch):
    for k in ("RECORD_ENABLED", "RECORD_URL", "RECORD_KEY"):
        monkeypatch.delenv(k, raising=False)
    assert recorder.record("1", "a", "b") is False
    monkeypatch.setenv("RECORD_ENABLED", "1")
    assert recorder.record("1", "a", "b") is False          # url and key missing


def test_never_raises_when_the_server_is_down(monkeypatch):
    monkeypatch.setenv("RECORD_ENABLED", "1")
    monkeypatch.setenv("RECORD_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("RECORD_KEY", "k")
    monkeypatch.setenv("RECORD_SYNC", "1")
    assert recorder.record("1", "a", "b") is False


class _Server:
    def __init__(self):
        self.rows, self.headers = [], []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                outer.rows.append(json.loads(self.rfile.read(n)))
                outer.headers.append({k.lower(): v for k, v in self.headers.items()})
                self.send_response(201)
                self.end_headers()

            def log_message(self, *a):
                pass
        self.httpd = HTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.httpd.server_port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def stop(self):
        self.httpd.shutdown()


@pytest.fixture
def server():
    s = _Server()
    yield s
    s.stop()


def test_record_posts_a_scrubbed_row(monkeypatch, server):
    monkeypatch.setenv("RECORD_ENABLED", "1")
    monkeypatch.setenv("RECORD_URL", server.url)
    monkeypatch.setenv("RECORD_KEY", "test-key")
    monkeypatch.setenv("RECORD_SALT", "s")
    monkeypatch.setenv("RECORD_SYNC", "1")
    assert recorder.record("923001234567", "my email is ali@example.com", "Thanks, noted.") is True
    row = server.rows[0]
    assert row["user_text"] == "my email is [email]" and "masked_private_data" in row["flags"]
    assert row["customer_hash"] == hashlib.sha256(b"s923001234567").hexdigest()[:12] and "923001234567" not in json.dumps(row)
    assert server.headers[0]["apikey"] == "test-key" and server.headers[0]["prefer"] == "return=minimal"


def _patched_copy(src, dest):
    import shutil
    shutil.copytree(src, dest)
    r = subprocess.run([sys.executable, str(LIVE / "apply_recorder_to_live.py")], cwd=dest, capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return dest


@needs_bot
def test_live_patcher_apply_and_undo_on_the_old_bot(tmp_path):
    bot = tmp_path / "bot"
    before = (config.BOT_DIR / "flask_app.py").read_bytes()
    _patched_copy(config.BOT_DIR, bot)
    assert b"recorder.record(" in (bot / "flask_app.py").read_bytes() and (bot / "recorder.py").exists()
    again = subprocess.run([sys.executable, str(LIVE / "apply_recorder_to_live.py")], cwd=bot, capture_output=True, text=True)
    assert again.returncode != 0 and "already" in (again.stdout + again.stderr)
    r = subprocess.run([sys.executable, str(LIVE / "apply_recorder_to_live.py"), "--undo"], cwd=bot, capture_output=True, text=True)
    assert r.returncode == 0
    assert (bot / "flask_app.py").read_bytes() == before and not (bot / "recorder.py").exists()


@needs_bot
def test_recording_from_a_real_chat_and_the_chat_still_passes(tmp_path, monkeypatch, server):
    texts, problems = make_lab_copy.apply_edits(config.BOT_DIR)
    assert problems == []
    lab = tmp_path / "whatsapp_bot_lab"
    lab.mkdir()
    for f, t in texts.items():
        (lab / f).write_text(t, encoding="utf-8")
    bot = _patched_copy(lab, tmp_path / "patched")
    monkeypatch.setattr(config, "BOT_DIR", bot)
    for k, v in {"RECORD_ENABLED": "1", "RECORD_URL": server.url, "RECORD_KEY": "k", "RECORD_SYNC": "1"}.items():
        monkeypatch.setenv(k, v)
    case = [c for c in build_cases.build() if c["intent"] == "book_all_in_one_message"][0]
    t = run_case(case, 0)
    assert t["passed"]
    assert len(server.rows) >= 2
    assert any("booked" in r["reply"].lower() for r in server.rows)
    assert all("ali@example.com" not in json.dumps(r) for r in server.rows)       # the email was masked
    assert {r["business"] for r in server.rows} <= {"gym", ""}
