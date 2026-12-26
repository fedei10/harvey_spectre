"""Run: python3 -m pytest dataset2/test_make_fr_clean.py  (or python3 test_make_fr_clean.py)"""
from make_fr_clean import is_contents_block, is_toc_stub, strip_trailing_headings

ONE_LINE = [{"page": 2, "start_line": 49, "end_line": 49}]


def test_toc_stub_is_a_one_line_act_ending_in_a_page_number():
    # JORT 2026-078: the sommaire line for décret 2026-194 was indexed as the act itself.
    assert is_toc_stub({"kind": "act", "source_line_ranges": ONE_LINE, "text": "Décret n° 2026-194 ... d'engrais 1526"})
    assert not is_toc_stub({"kind": "act", "source_line_ranges": ONE_LINE, "text": "M. X est nommé le 1er avril 1958."})
    assert not is_toc_stub({"kind": "article", "source_line_ranges": ONE_LINE, "text": "Titre 45"})
    assert not is_toc_stub({"kind": "act", "source_line_ranges": [{"start_line": 1, "end_line": 3}], "text": "Titre 45"})


def test_contents_block_below_a_ministry_name():
    act = {"corpus": "journal-officiel", "kind": "act"}
    assert is_contents_block({**act, "text": "## Ministère de la Justice\n\nNomination d'un chef de service 1054"})
    assert not is_contents_block({**act, "text": "Monsieur X est nommé chef de service 1054"})
    assert not is_contents_block({**act, "text": "Liste des agents promus au titre de l'année 2015"})
    assert not is_contents_block({**act, "text": "Rapport du 12 mars 1998"})
    assert not is_contents_block({**act, "kind": "article", "text": "Tableau des emplois 1054"})


def test_trailing_headings_of_the_next_section_are_dropped():
    # Loi 73-53 art. 32 ended with "## CHAPITRE 5".
    assert strip_trailing_headings("ART. 32. — deux ans.\n\n## CHAPITRE 5\n### Du Bibliothécaire") == "ART. 32. — deux ans."
    assert strip_trailing_headings("Texte\n## Milieu\nsuite.") == "Texte\n## Milieu\nsuite."
    assert strip_trailing_headings("## Seulement un titre") == "## Seulement un titre"


if __name__ == "__main__":
    test_toc_stub_is_a_one_line_act_ending_in_a_page_number()
    test_trailing_headings_of_the_next_section_are_dropped()
    print("ok")
