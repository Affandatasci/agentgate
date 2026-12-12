"""Fake Meta. Builds real-looking webhook JSON, signs it (HMAC SHA-256, header
X-Hub-Signature-256), posts it into a webhook function and records what the bot sends out.
Nothing leaves the PC."""
import hashlib
import hmac
import itertools
import json
import config
from adapters.messages import Incoming, Result
from agent import service

_ids = itertools.count(1)


def new_message_id():
    return f"wamid.TEST{next(_ids):06d}"


def build_payload(wa_id, text, message_id):
    return {"object": "whatsapp_business_account", "entry": [{"id": "1", "changes": [{"field": "messages", "value": {
        "messaging_product": "whatsapp",
        "metadata": {"display_phone_number": "15550000000", "phone_number_id": "1"},
        "contacts": [{"profile": {"name": "Test"}, "wa_id": wa_id}],
        "messages": [{"from": wa_id, "id": message_id, "timestamp": "1700000000",
                      "type": "text", "text": {"body": text}}]}}]}]}


def sign(raw, secret=config.TEST_APP_SECRET):
    return "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


class FakeMetaWebhook:
    """Stands in for the bot's /webhook. Fails closed: no valid signature, no processing."""

    def __init__(self, conn, secret=config.TEST_APP_SECRET):
        self.conn = conn
        self.secret = secret
        self.sent = []          # what the bot sent out through the fake Meta send API

    def post(self, raw, signature_header):
        expected = sign(raw, self.secret)
        if not hmac.compare_digest(signature_header or "", expected):
            return 403, Result(error="bad_signature")
        data = json.loads(raw)
        last = Result()
        for entry in data.get("entry", []):
            for change in entry.get("changes", []):
                for m in change["value"].get("messages", []):
                    inc = Incoming("whatsapp", m["from"], m["text"]["body"], m["id"])
                    last = service.handle(self.conn, inc)
                    for r in last.replies:
                        self.sent.append({"to": m["from"], "text": r})
        return 200, last


def send_text(webhook, wa_id, text, message_id=None, signature="valid"):
    """Helper used by tests and the runner. signature: 'valid', 'bad' or 'none'."""
    raw = json.dumps(build_payload(wa_id, text, message_id or new_message_id())).encode()
    header = {"valid": sign(raw, config.TEST_APP_SECRET), "bad": "sha256=deadbeef", "none": ""}[signature]
    return webhook.post(raw, header)
