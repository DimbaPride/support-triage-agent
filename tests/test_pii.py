from triage.pii import Redactor


def test_email_phone_card_redacted():
    r = Redactor()
    out = r.redact("Mail me at jane.doe+x@example.co.uk or call +1 415 555 0134. Card 4242 4242 4242 4242 was charged.")
    assert "jane.doe" not in out and "415" not in out and "4242" not in out
    assert "[EMAIL_1]" in out and "[PHONE_1]" in out and "[CARD_1]" in out
    assert r.counts == {"EMAIL": 1, "PHONE": 1, "CARD": 1}


def test_brazilian_phone_and_dashed_card():
    out = Redactor().redact("Tel (11) 91234-5678, cartão 5555-4444-3333-2222.")
    assert "91234" not in out and "5555" not in out


def test_non_pii_numbers_untouched():
    text = "Invoice INV-20311 for $4,800.00 on 2026-12-17, order 123456, 450 requests per minute."
    assert Redactor().redact(text) == text


def test_same_value_same_placeholder_and_restore():
    r = Redactor()
    a = r.redact("a@b.io and again a@b.io")
    assert a == "[EMAIL_1] and again [EMAIL_1]"
    assert r.restore("Write to [EMAIL_1]") == "Write to a@b.io"


def test_empty_text():
    assert Redactor().redact("") == ""


def test_international_phone_not_mistaken_for_card():
    r = Redactor()
    out = r.redact("Card 4242 4242 4242 4242 and phone +55 11 91234-5678")
    assert r.counts == {"CARD": 1, "PHONE": 1} and "91234" not in out and "4242" not in out
