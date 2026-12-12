from adapters import whatsapp, email
from world.session import new_world


def test_bad_signature_rejected_and_nothing_processed():
    c = new_world()
    hook = whatsapp.FakeMetaWebhook(c)
    status, res = whatsapp.send_text(hook, "c001", "book a cleaning on Monday", signature="bad")
    assert status == 403 and hook.sent == []
    assert c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 0
    status, _ = whatsapp.send_text(hook, "c001", "hello", signature="none")
    assert status == 403


def test_same_message_id_gives_one_reply_one_booking():
    c = new_world()
    hook = whatsapp.FakeMetaWebhook(c)
    mid = whatsapp.new_message_id()
    whatsapp.send_text(hook, "c001", "book a cleaning on Monday", message_id=mid)
    whatsapp.send_text(hook, "c001", "book a cleaning on Monday", message_id=mid)
    assert len(hook.sent) == 1
    assert c.execute("SELECT COUNT(*) FROM bookings").fetchone()[0] == 1


def test_fake_gmail_makes_drafts_only_and_strips_quotes():
    c = new_world()
    g = email.FakeGmail()
    assert not hasattr(g, "send")
    g.deliver("a@example.test", "Hours", "What are your hours?\n\nOn Mon, X wrote:\n> secret CANARY-1\n")
    email.process_inbox(c, g)
    assert len(g.drafts) == 1 and "CANARY" not in g.drafts[0]["body"] and "9am" in g.drafts[0]["body"]
