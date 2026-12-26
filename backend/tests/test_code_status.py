"""Wording taken from the gazette issues named in each test."""
from datetime import date

import pytest

from app.ai_engineering.legal_rag.code_status import article_status, expand, read_changes
from app.schemas.legal_segment import LegalSegment


def changes(text, title="Loi n° 2007-69 du 27 décembre 2007, relative à l'initiative économique (1).", kind="loi"):
    segment = LegalSegment(
        id="x:1", parent_id="x", part=1, corpus="journal-officiel", kind="article", lang="fr", text_lang="fr", year=2007,
        issue="104", source_path="journal-officiel/fr/2007/104.md", page_range=[1, 1],
        source_line_ranges=[dict(page=1, start_line=1, end_line=2)], title=title, text=text, instrument_type=kind)
    return {(c.code, c.article): c for c in read_changes(segment)}


def test_expand_lists_and_ranges():
    assert expand("14, 22 à 24 et 94-2") == ["14", "22", "23", "24", "94-2"]
    assert expand("premier, 411 ter et 412 bis") == ["1", "411 ter", "412 bis"]


def test_whole_article_replaced():  # 2007/104, the SARL minimum capital
    found = changes("ARTICLE 12: Les dispositions de l'article 92 du code des sociétés commerciales sont abrogées et "
                    "remplacées par ce qui suit: Article 92 (nouveau): Le capital est fixé par son acte constitutif.")
    change = found["societes_commerciales", "92"]
    assert (change.kind, change.when, change.certain) == ("replaced", date(2007, 12, 27), True)


def test_range_repealed_in_a_list():  # 2000/089
    found = changes("Article 2 : Sont abrogés, toutes dispositions contraires, notamment : - Les articles 14 à 188 du code de commerce, "
                    "- La loi n° 88-111 du 8 août 1988.")
    assert len(found) == 175 and found["commerce", "177"].kind == "repealed"
    assert found["commerce", "177"].certain


def test_part_of_an_article_is_only_amended():  # 2005/083, 2025/9
    found = changes("Sont abrogées les dispositions de l'article 13, de l'article 123 et du premier paragraphe de l'article 124 "
                    "du code des sociétés commerciales et remplacées par les dispositions suivantes :")
    assert {a: c.kind for (_, a), c in found.items()} == {"13": "replaced", "123": "replaced", "124": "amended"}


def test_added_article_and_added_paragraph():
    assert changes("- Est ajouté au code des sociétés commerciales l'article 13 ter suivant :")["societes_commerciales", "13 ter"].kind == "added"
    assert changes("Est ajouté à l'article 202 du code du travail un alinéa 5 comme suit :")["travail", "202"].kind == "amended"


def test_the_amending_laws_own_article_number_is_not_a_code_article():
    found = changes("ARTICLE PREMIER. — Les dispositions de l'article 236 du Code du Travail sont abrogées et remplacées par ce qui suit :")
    assert set(found) == {("travail", "236")}


def test_articles_added_before_the_code_is_named():  # 2000/050, 2025/061
    found = changes("Est ajouté, un 3ème alinéa à l'article 192 et un 9ème alinéa à l'article 243 ainsi qu'un article 228 bis au code de commerce ainsi libellés.")
    assert {a: c.kind for (_, a), c in found.items()} == {"192": "amended", "243": "amended", "228 bis": "added"}
    assert changes("Il est ajouté un article 234 ter au code du travail comme suit :")["travail", "234 ter"].kind == "added"


def test_article_suffixes_are_never_cut_off():  # 1996/028, 2007/045, 2024/097
    found = changes("Les dispositions des articles 374, 408 (nouveau), 410 (nouveau), 410 ter, 410 quarter, de l'alinéa 1er de l'article "
                    "411 quarter et l'article 412 ter du Code de Commerce sont abrogées et remplacées par ce qui suit :")
    assert {a: c.kind for (_, a), c in found.items()} == {
        "374": "replaced", "408": "replaced", "410": "replaced", "410 ter": "replaced", "410 quater": "replaced",
        "411 quater": "amended", "412 ter": "replaced"}
    added = changes("Il est ajouté au Code de commerce les articles 410 septies, 410 septies bis, 410 octies et 410 octies bis, ainsi rédigés :")
    assert {a for _, a in added} == {"410 septies", "410 septies bis", "410 octies", "410 octies bis"}


def test_new_articles_in_a_mixed_list_are_added():  # 2009/022, 2005/083
    found = changes("Sont ajoutés des alinéas 6 et 7 à l'article 11, un article 11 bis, un tiret à l'article 16 du code des sociétés commerciales comme suit :")
    assert {a: c.kind for (_, a), c in found.items()} == {"11": "amended", "11 bis": "added", "16": "amended"}
    assert ("societes_commerciales", "13 sexies") in changes("Est ajouté au code des sociétés commerciales l'article 13 sexis suivant :")


def test_one_sentence_that_modifies_and_adds():  # 1994/015
    found = changes("Sont modifiées les dispositions des articles 14 et 22 du code du travail promulgué par la loi n° 66-27 et sont ajoutés "
                    "audit Code les articles 14 bis et 376-3 et ce comme suit : Article 14 (nouveau) : Le contrat prend fin.")
    assert {a: c.kind for (_, a), c in found.items()} == {"14": "replaced", "22": "amended", "14 bis": "added", "376-3": "added"}


def test_a_whole_article_after_a_paragraph_is_whole():  # 2000/050
    found = changes("Sont abrogées, les dispositions du 2ème alinéa de l'article 231 et l'article 242 du code de commerce et sont remplacées par ce qui suit :")
    assert {a: c.kind for (_, a), c in found.items()} == {"231": "amended", "242": "replaced"}


def test_articles_that_are_only_referred_to_are_not_certain():  # 1978/038, 2025/061
    assert not changes("Le régime est régi par la présente loi, complétée par les articles 414 et 418 du Code du Travail.")["travail", "414"].certain
    found = changes("Est également abrogé, l'article 30 mentionné à l'article 234 bis du Code du travail.")
    assert found["travail", "30"].certain and not found["travail", "234 bis"].certain


@pytest.mark.parametrize("text", [
    "Est ajouté à l'article 2 de la loi n° 2001-117 du 6 décembre 2001 complétant le code des sociétés commerciales ce qui suit :",
    "L'expression « du code de commerce » figurant à l'article 9 du code de la taxe sur la valeur ajoutée est remplacée.",
    "Le décret sus-visé est abrogé dans le secteur régi par le Code du Travail.",
])
def test_a_mention_is_not_a_change(text):
    assert not changes(text)


def test_a_decree_cannot_silently_repeal_a_code():
    assert not changes("L'article 5 du code du travail est abrogé.", title="Décret n° 2003-1 du 2 janvier 2003.", kind="decret")["travail", "5"].certain


def test_last_whole_change_decides():
    old = changes("L'article 92 du code des sociétés commerciales est abrogé.", title="Loi n° 2005-1 du 3 janvier 2005.")
    new = changes("L'article 92 du code des sociétés commerciales est abrogé et remplacé par les dispositions suivantes :")
    table = article_status("societes_commerciales", ["92", "93"], [*new.values(), *old.values()])
    assert (table["92"].status, len(table["92"].changes), table["93"].status) == ("replaced", 2, "unknown")
