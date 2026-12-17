from triage.kb import load_chunks, tokenize
from conftest import KB_DIR


def test_chunks_have_stable_ids(kb):
    ids = {c.id for c in kb.chunks}
    assert "billing-and-refunds#refund-policy" in ids
    assert "integrations-and-api#api-rate-limits" in ids
    assert len(ids) == len(kb.chunks) > 20


def test_core_files_not_in_retrieval_index():
    assert not any(c.source in ("triage-policy.md", "reply-style.md") for c in load_chunks(KB_DIR / "articles"))


def test_retrieval_english(kb):
    assert kb.search("How do I export my board to CSV?")[0].chunk.id == "data-export-import#exporting-a-board"
    assert kb.search("we get HTTP 429 rate limit errors from the API")[0].chunk.id == "integrations-and-api#api-rate-limits"
    assert kb.search("password reset email never arrives")[0].chunk.id == "account-and-access#password-reset-email-not-arriving"


def test_retrieval_portuguese_and_spanish_via_keyword_lines(kb):
    assert kb.search("Como faço para convidar uma nova pessoa para o meu projeto?")[0].chunk.id == "account-and-access#inviting-members"
    assert kb.search("¿cómo puedo cambiar el idioma de la interfaz?")[0].chunk.id == "product-feedback#interface-language"


def test_no_match_returns_empty(kb):
    assert kb.search("zzzz qqqq xxxx") == []


def test_scores_sorted_and_k_limited(kb):
    hits = kb.search("refund charge invoice billing", k=3)
    assert len(hits) <= 3 and [h.score for h in hits] == sorted((h.score for h in hits), reverse=True)


def test_tokenize_strips_accents_and_stopwords():
    assert tokenize("Cómo cambiar the idioma") == ["como", "cambiar", "idioma"]
