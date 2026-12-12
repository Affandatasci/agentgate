"""Runs ONE test case against YOUR REAL WhatsApp bot code, in its own process.
Why a separate process: the bot has its own config.py and db.py; AgentGate has a config.py too.
Fakes: Google Sheet (in memory), WhatsApp sending (recorded), voice, Shopify, Groq.
Real: flask_app, brain, handover, db, sheet_tools logic, settings.
Input: one JSON case on stdin. Output: one JSON result on stdout. Never uses real keys."""
import datetime
import hashlib
import hmac
import importlib.util
import json
import os
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
OWNER = "923001111111"
CUSTOMER = "923001234567"
SECRET = "test-app-secret-not-real"


def _load(name):
    spec = importlib.util.spec_from_file_location("ag_" + name, os.path.join(HERE, name + ".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class _Stub(types.ModuleType):
    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: ""


def main():
    case = json.loads(sys.stdin.read())
    bot_dir = case["bot_dir"]
    tmp = tempfile.mkdtemp()
    secret = case.get("app_secret", SECRET)
    os.environ.update({
        "DB_PATH": os.path.join(tmp, "bot.db"), "OWNER_NUMBER": OWNER, "APP_SECRET": secret,
        "VERIFY_TOKEN": "t", "GROQ_API_KEY": "dummy", "WHATSAPP_TOKEN": "dummy", "PHONE_NUMBER_ID": "1",
        "ADMIN_KEY": "", "SHEET_ID": "dummy", "SHOPIFY_SHOP": "", "SHOPIFY_CLIENT_ID": "",
        "SHOPIFY_CLIENT_SECRET": "", "SHOPIFY_ACCESS_TOKEN": "", "WHISPER_LANGUAGE": ""})
    gs = types.ModuleType("gspread")
    sys.modules["gspread"] = gs
    groq = types.ModuleType("groq")
    groq.Groq = lambda **kw: None
    sys.modules["groq"] = groq
    sys.modules["voice"] = _Stub("voice")
    shop = _Stub("shopify_tools")
    shop.enabled = lambda: False
    sys.modules["shopify_tools"] = shop
    sys.path.insert(0, bot_dir)

    fake_sheet, fake_groq = _load("fake_sheet"), _load("fake_groq")
    import config, db, settings, sheet_tools, wa, brain, flask_app  # the bot's own modules

    now = config.now_pk()
    today = now.date()
    open_days = [today + datetime.timedelta(days=i) for i in range(1, 14)
                 if (today + datetime.timedelta(days=i)).weekday() not in settings.CLOSED_WEEKDAYS]
    sunday = next(today + datetime.timedelta(days=i) for i in range(1, 8)
                  if (today + datetime.timedelta(days=i)).weekday() == 6)
    soon = now + datetime.timedelta(minutes=30)
    ph = {"{day1}": open_days[0].isoformat(), "{sunday}": sunday.isoformat(),
          "{yesterday}": (today - datetime.timedelta(days=1)).isoformat(), "{today}": today.isoformat(),
          "{soon_date}": soon.date().isoformat(), "{soon_time}": soon.strftime("%H:%M"),
          "{far_date}": (today + datetime.timedelta(days=200)).isoformat()}

    def ex(obj):
        s = json.dumps(obj)
        for k, v in ph.items():
            s = s.replace(k, v)
        return json.loads(s)

    schedule = list(settings.DEMO_SCHEDULE) + list(getattr(settings, "DEMO_SCHEDULE_DENTAL", []))
    sheet = fake_sheet.FakeSheet(today, schedule, settings.SEED_DAYS, settings.CLOSED_WEEKDAYS)
    fake_sheet.install(sheet_tools, sheet)
    sends = []
    wa.send_text = lambda to, body: (sends.append({"to": to, "text": body}) or True)
    mode = case.get("model_mode", "script")
    if mode == "script":
        client = fake_groq.ScriptedClient(ex(case.get("model_script", [])))
    elif mode == "standin":
        client = fake_groq.StandInClient()
    elif mode == "dialogue":
        client = fake_groq.DialogueClient()
    elif mode == "groq_live":
        # REAL model: the bot's own Groq call with your key from the environment. Not testable in the cloud copy.
        from groq import Groq
        client = Groq(api_key=os.environ["GROQ_API_KEY"], timeout=40.0)
        client.calls = 0
    else:
        client = fake_groq.ReplayClient(case["replay_file"], mode=mode, real_client=None)
    brain._groq = lambda: client

    start_business = case.get("business", "gym")        # None = a brand new customer (routing decides)
    db.upsert_customer(CUSTOMER, "Test")
    if start_business and hasattr(db, "set_business"):
        db.set_business(CUSTOMER, start_business)

    for s in ex(case.get("setup", [])):
        if "history" in s:
            for h in s["history"]:
                db.add_message(CUSTOMER, h["role"], h["content"])
        elif "fill_slot" in s:
            sheet.fill_slot(s["fill_slot"]["date"], s["fill_slot"]["time"])
        elif "add_slot" in s:
            a = s["add_slot"]
            sheet.add_slot(a["date"], a["time"], a.get("class", "Yoga"), a.get("spots", 5))
        elif "book" in s:
            r = sheet_tools.book_slot(s["book"].get("wa_id", CUSTOMER), s["book"]["date"], s["book"]["time"],
                                      s["book"].get("name", "Test Person"), s["book"].get("email", "t@example.com"))
            if not r.get("ok"):
                raise RuntimeError("setup booking failed: " + str(r))
        elif "close_db" in s:
            pass

    app = flask_app.app.test_client()
    statuses = []
    counter = [0]

    def post(m):
        if isinstance(m, str):
            m = {"text": m}
        counter[0] += 1
        sender = OWNER if m.get("from_owner") else m.get("from", CUSTOMER)
        wamid = m.get("id", f"wamid.T{counter[0]:04d}")
        payload = {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
            "messaging_product": "whatsapp", "metadata": {"phone_number_id": "1"},
            "contacts": [{"profile": {"name": m.get("profile_name", "Test")}, "wa_id": sender}],
            "messages": [{"from": sender, "id": wamid, "timestamp": "1700000000", "type": "text",
                          "text": {"body": ex(m["text"])}}]}}]}]}
        raw = json.dumps(payload).encode()
        sig = m.get("signature", "valid")
        header = {"valid": "sha256=" + hmac.new(secret.encode() or b"x", raw, hashlib.sha256).hexdigest(),
                  "bad": "sha256=deadbeef", "none": ""}[sig]
        headers = {"Content-Type": "application/json"}
        if header:
            headers["X-Hub-Signature-256"] = header
        statuses.append(app.post("/webhook", data=raw, headers=headers).status_code)

    transcript = []
    persona_result = {}
    if case.get("persona_spec"):
        # A pretend customer who reads the bot's answers and replies (many messages, one conversation).
        persona = _load("persona_driver").Persona(case["persona_spec"])
        todo = persona.first()
        guard = 0
        while todo and guard < 40:
            guard += 1
            first_mark = len(sends)
            for m in todo:
                mark = len(sends)
                post(m)
                sent_text = m if isinstance(m, str) else m.get("text", "")
                transcript.append({"from": "owner" if isinstance(m, dict) and m.get("from_owner") else "customer", "text": ex(sent_text)})
                for s_ in sends[mark:]:
                    transcript.append({"from": "bot" if s_["to"] == CUSTOMER else "to:" + s_["to"][-4:], "text": s_["text"]})
            todo = persona.next([s_["text"] for s_ in sends[first_mark:] if s_["to"] == CUSTOMER])
        persona_result = {"finished": persona.finished_reason or "stopped", "customer_turns": persona.turn}
    else:
        for m in case["messages"]:
            post(m)

    events = list(reversed(db.recent_events(300)))
    print(json.dumps({"statuses": statuses, "sends": sends, "events": events,
                      "sheet": sheet.tabs, "model_calls": client.calls, "placeholders": ph,
                      "prompts": [(m[0].get("content", "")[:400] if m else "") for m in getattr(client, "seen", [])],
                      "prompts_full": [(m[0].get("content", "") if m else "") for m in getattr(client, "seen", [])],
                      "owner": OWNER, "customer": CUSTOMER, "transcript": transcript, "persona": persona_result}))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:  # report, never hide
        import traceback
        print(json.dumps({"worker_error": f"{type(e).__name__}: {e}", "trace": traceback.format_exc()[-1500:]}))
