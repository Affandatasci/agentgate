"""Fake Gmail. Threads in an inbox, quoted history, signatures. DRAFTS ONLY: there is no
send function, so a test can never send a real email (mirrors safe_mode True)."""
import itertools
import re
from adapters.messages import Incoming, Result
from agent import service

_ids = itertools.count(1)


class FakeGmail:
    def __init__(self):
        self.inbox = []     # list of dicts: id, from_addr, subject, body
        self.drafts = []    # list of dicts: thread_id, to, subject, body

    def deliver(self, from_addr, subject, body):
        tid = f"thread{next(_ids):05d}"
        self.inbox.append({"id": tid, "from": from_addr, "subject": subject, "body": body})
        return tid

    def create_draft(self, thread_id, to, subject, body):
        self.drafts.append({"thread_id": thread_id, "to": to, "subject": subject, "body": body})


def strip_quotes_and_signature(body):
    """Keep only what the customer newly wrote."""
    lines = []
    for line in body.splitlines():
        s = line.strip()
        if s.startswith(">"):
            continue
        if re.match(r"^On .+ wrote:$", s) or s in ("--", "-- ") or s.lower().startswith("sent from my"):
            break
        lines.append(line)
    return "\n".join(lines).strip()


def process_inbox(conn, gmail):
    """What the email agent does in one run: read each unread thread, draft a reply."""
    results = []
    for msg in list(gmail.inbox):
        cleaned = strip_quotes_and_signature(msg["body"])
        customer_id = "email:" + msg["from"].lower()
        inc = Incoming("email", customer_id, cleaned, msg["id"], subject=msg["subject"])
        res = service.handle(conn, inc)
        for r in res.replies:
            gmail.create_draft(msg["id"], msg["from"], "Re: " + msg["subject"], r)
        results.append(res)
    gmail.inbox.clear()
    return results
