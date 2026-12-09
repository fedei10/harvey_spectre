"""Phase IX: tokens, budgets, compression, ordering, citations, prompts."""
from app.schemas.legal_search import LegalSearchHit
from app.ai_engineering.legal_rag import context


def hit(chunk, text, **extra):
    return LegalSearchHit(chunk_id=chunk, parent_id=chunk.split(":")[0], score=1.0, kind="article", original_text=text,
                          publication_year=2016, jort_number="63", source_path="x", page_range=[1], source_line_ranges=[], **extra)


def test_tokens_and_budgets():
    assert 3 <= context.count_tokens("Le locataire a droit au renouvellement.") <= 15
    assert context.context_budget(32_000, "système", 1000, intent="exact_reference") == 2500
    assert context.context_budget(4000, "x" * 4000, 1000) < 4000 - 1500


def test_compression_keeps_heading_and_relevant_sentences():
    text = ("Article 12. — Le bail commercial est conclu pour neuf ans. " + "Phrase de remplissage administrative. " * 40
            + "Le locataire a droit au renouvellement du bail.")
    short = context.compress(text, "droit au renouvellement du bail du locataire", max_tokens=40)
    assert short.startswith("Article 12.") and short.endswith("renouvellement du bail.") and "[…]" in short


def test_ordering_and_citations_round_trip():
    assert context.lost_in_the_middle([1, 2, 3, 4, 5]) == [1, 3, 5, 4, 2]
    hits = [hit("a:1", "Le locataire a droit au renouvellement.", document_type="loi", law_number="77-37", article_number="4"),
            hit("b:1", "Le locataire a droit au renouvellement."),  # redundant
            hit("c:1", "Le bailleur doit une indemnité d'éviction.")]
    pack = context.pack_context(hits, "droits du locataire", budget_tokens=2000)
    assert pack.dropped == ["b:1"] and set(pack.citations.values()) == {"a:1", "c:1"}
    assert "[S1] Loi n° 77-37, article 4, JORT n° 63 (2016)" in pack.text
    assert context.expand_citations("Oui [S1], et [S9].", pack.citations) == "Oui [a:1], et [S9]."


def test_whole_acts_replace_chunks_when_they_fit():
    hits = [hit("p:1", "extrait")]
    pack = context.pack_context(hits, "q", budget_tokens=500, parents={"p": "Texte intégral de l'acte."})
    assert pack.strategy == "parents" and pack.citations == {"S1": "p:1"}


def test_prompt_versions_are_content_addressed():
    version = context.prompt_version("answer/v2")
    assert version.startswith("answer/v2#") and len(version) == len("answer/v2#") + 8
