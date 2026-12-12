import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from common import signature, masking


def test_signature_fails_closed_on_empty_secret():
    raw = b'{"a":1}'
    good = signature.sign(raw, "s3")
    assert signature.verify(raw, good, "s3")
    assert not signature.verify(raw, "sha256=bad", "s3")
    assert not signature.verify(raw, good, "")          # empty secret must reject, never accept
    assert not signature.verify(raw, "", "s3")


def test_masking_hides_numbers_emails_cards_but_not_names():
    t = masking.mask_text("Ali Khan ali@example.com +92 300 1234567 card 4111 1111 1111 1111")
    assert "ali@example.com" not in t and "1234567" not in t and "4111" not in t and "Ali Khan" in t
