"""Run: python3 -m pytest dataset2/test_segmentation.py  (or python3 test_segmentation.py)"""
import tempfile
from pathlib import Path

from segmentation import segment


def records(text):
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "journal-officiel/fr/2019/010.md"
        path.parent.mkdir(parents=True)
        path.write_text(text, encoding="utf-8")
        return list(segment(path, Path(directory), 6000))


def articles(text):
    return [r for r in records(text) if r["kind"] == "article"]


ORDER = """## Arrêté de la ministre de l'emploi du 24 décembre 2018, portant délégation de signature.

Article premier - Monsieur X est autorisé à signer.

Art. 2 - Le présent arrêté sera publié.

Tunis, le 24 décembre 2018.
"""


def test_circular_does_not_inherit_the_previous_order():
    # JORT 2019-010: BCT circular 2018-16 was stored under a delegation of signature.
    found = articles(ORDER + "\nBanque Centrale de Tunisie\n\nCIRCULAIRE DE LA BANQUE CENTRALE DE TUNISIE N° 2018-16\n\n"
                     "Article premier : La présente circulaire fixe les conditions.\n\nArticle 2 - Les établissements.\n")
    assert [a["instrument_type"] for a in found] == ["arrete", "arrete", "circulaire", "circulaire"]
    assert found[2]["instrument_number"] == "2018-16"
    assert found[2]["issuer"] == "Banque Centrale de Tunisie"
    assert found[2]["parent_id"] != found[0]["parent_id"]


def test_text_holds_only_the_source_text():
    first = articles(ORDER)[0]
    assert first["text"] == "Article premier - Monsieur X est autorisé à signer."


def test_unknown_text_after_a_signature_gets_no_title():
    last = articles(ORDER + "\nArticle premier - Une nouvelle pièce est mise en circulation.\n")[-1]
    assert last["title"] is None and last["instrument_number"] is None and last["issuer"] is None
    assert "uncertain_parent" in last["review_flags"]


def test_annex_stays_with_the_act_that_approves_it():
    text = ORDER.replace("délégation de signature", "agrément de la convention collective nationale")
    found = articles(text + "\nArticle premier - Objet de la convention.\n")
    assert found[-1]["parent_id"] == found[0]["parent_id"]
    assert found[-1]["is_annex"] and found[-1]["title"].startswith("Annexe — Arrêté")
    assert "is_annex" not in found[0]


def test_numbering_that_continues_after_a_signature_is_the_same_act():
    last = articles(ORDER + "\nArt. 3 - Suite du même arrêté.\n")[-1]
    assert last["title"].startswith("Arrêté") and "is_annex" not in last


def test_consecutive_par_decret_acts_are_separate_and_titled():
    acts = records("# MINISTERE DES AFFAIRES SOCIALES\n\nNOMINATION\n\n"
                   "## Par décret gouvernemental n° 2016-1283 du 21 novembre 2016.\n\nMonsieur A est nommé directeur.\n\n"
                   "Par décret n° 2016-1284 du 22 novembre 2016 : Madame B est nommée directrice.\n")
    assert [a["instrument_number"] for a in acts] == ["2016-1283", "2016-1284"]
    assert acts[1]["title"] == "Par décret n° 2016-1284 du 22 novembre 2016"
    assert "Madame B" in acts[1]["text"]


def test_contents_entry_is_not_the_title_of_the_law_below_it():
    # JORT 1970-024: loi 70-21 was stored under "AVIS de bornage 557".
    found = articles("AVIS de bornage 557\n\nANNONCES 560\n\nLois N° 70-21 du 30 avril 1970, portant définition de la responsabilité.\n\n"
                     "ARTICLE PREMIER. — Sont considérés comme fautes de gestion.\n")
    assert found[0]["instrument_type"] == "loi" and found[0]["instrument_number"] == "70-21"


def test_damaged_decree_law_heading():
    found = articles("Décret-lui N° 62-18 du 21 août 1962, modifiant le décret du 27 mars 1919.\n\nARTICLE PREMIER. — Le paragraphe a).\n")
    assert found[0]["instrument_type"] == "decret-loi" and found[0]["instrument_number"] == "62-18"


def test_articles_never_take_a_nomination_as_title():
    found = articles("Nomination des membres du personnel consulaire\n\nARTICLE 28 - L'Etat de résidence accorde toutes facilités.\n")
    assert found[0]["title"] is None and "uncertain_parent" in found[0]["review_flags"]


def test_a_mention_inside_a_sentence_does_not_split():
    found = records(ORDER.replace("est autorisé à signer.", "est autorisé\npar décret n° 2016-12 du 3 mai 2016 à signer."))
    assert len({r["parent_id"] for r in found}) == 1


def test_code_printed_without_its_law_takes_its_own_heading():
    # JORT 1959-060, 1966-021: the Code de commerce and the Code du travail had no title.
    found = articles("# LOIS\n\n# CODE DE COMMERCE\n\n(Suite et fin)\n\n# LIVRE III\n\nART. 269. — La lettre de change est commerciale.\n")
    assert found[0]["title"] == "CODE DE COMMERCE (Suite et fin)"
    assert found[0]["instrument_number"] is None and "title_from_heading" in found[0]["review_flags"]


def test_a_second_code_does_not_take_the_title_of_the_first():
    # JORT 1959-059: the Code de procédure civile was filed under the Code de commerce.
    found = articles("# LOIS\n\n# CODE DE COMMERCE\n\nARTICLE PREMIER. — Une.\n\nART. 2. — Deux.\n\n# CODE DE COMMERCE\n\n"
                     "ART. 3. — Trois.\n\nA suivre...\n\n## CODE DE PROCEDURE\n\n## CIVILE ET COMMERCIALE\n\n(Suite et fin)\n\n"
                     "### TITRE V\n\nART. 201. — En référé.\n")
    assert [(a["article_label"], a["title"]) for a in found] == [
        ("premier", "CODE DE COMMERCE"), ("2", "CODE DE COMMERCE"), ("3", "CODE DE COMMERCE"),
        ("201", "CODE DE PROCEDURE CIVILE ET COMMERCIALE (Suite et fin)")]
    assert found[2]["parent_id"] != found[3]["parent_id"]


def test_repealed_texts_in_a_list_do_not_open_an_act():
    # JORT 1966-020: the Code du travail was filed under a repealed decree of 1954.
    found = articles("Loi N° 66-27 du 30 avril 1966 portant promulgation du Code du Travail.\n\nART. 4. — Sont abrogés :\n\n"
                     "- décret du 18 février 1954 relatif à l'emploi des femmes;\n\n## LIVRE I\n\nARTICLE PREMIER. — Le présent Code.\n")
    assert [a["instrument_number"] for a in found] == ["66-27", "66-27"]


def test_law_heading_variants():
    for heading, kind, number in (
            ("Loi d'orientation n° 2002-80 du 23 juillet 2002, relative à l'éducation.", "loi", "2002-80"),
            ("Loi organique 2013-53 du 24 décembre 2013, relative à la justice transitionnelle.", "loi organique", "2013-53")):
        found = articles(f"lois\n\n{heading}\n\nArticle premier. - Une priorité.\n")
        assert (found[0]["instrument_type"], found[0]["instrument_number"]) == (kind, number)


def test_nomination_as_the_subject_of_a_chapter_stays_in_the_act():
    found = articles("Décret N° 60-10 du 3 mai 1960, fixant le statut des inspecteurs.\n\nART. 20. — Le grade.\n\n### CHAPITRE II\n\n"
                     "#### Nomination\n\nART. 21. — Les inspecteurs sont nommés.\n")
    assert {a["instrument_number"] for a in found} == {"60-10"}


def test_constitution_after_a_contents_page_keeps_its_title():
    found = articles("<!-- page:1 -->\nSommaire\n\nConstitution de la République Tunisienne\n\n<!-- page:2 -->\n# Constitution\n\n"
                     "de la République Tunisienne\n\n25 juillet 2022\n\n<!-- page:3 -->\nVu la décision de l'instance,\n\n"
                     "# Chapitre premier\n\nArticle premier :\n\nLa Tunisie est un État libre.\n")
    assert found[0]["title"] == "Constitution de la République Tunisienne"


def test_an_unclosed_quotation_does_not_swallow_the_next_articles():
    # JORT 2000-089: articles 68 to 478 of the Code des sociétés commerciales were filed under article 67.
    text = "Loi n° 2000-93 du 3 novembre 2000, portant promulgation du code.\n\n" + "\n\n".join(
        f"Article {n} : " + ("La société est dite « en commandite." if n == 5 else "Une règle.") for n in range(1, 10))
    assert [a["article_label"] for a in articles(text)] == [str(n) for n in range(1, 10)]


def test_articles_quoted_by_an_amending_law_stay_inside_it():
    text = ("Loi n° 2005-65 du 27 juillet 2005, modifiant le code.\n\nArticle premier : Sont ajoutés :\n\n« Article 7 : Une.\n\n"
            "Article 8 : Deux.\n\nArticle 9 : Trois. »\n\nArticle 2 : La présente loi est publiée.\n")
    assert [a["article_label"] for a in articles(text)] == ["premier", "2"]


def test_a_law_heading_with_a_stray_space_or_after_a_page_break_is_recognised():
    body = "\n\nArticle premier : Une règle.\n\nArticle 2 : Une autre.\n"
    for heading, kind, number in (
        ("Décret- loi n° 2011-1 du 19 février 2011, portant amnistie.", "decret-loi", "2011-1"),
        ("Loi organique n° 2013- 44 du 1er novembre 2013, modifiant la loi.", "loi organique", "2013-44"),
        ("# Décret-loi cadre n° 2011-120 du 14 novembre 2011, relatif à la corruption.", "decret-loi", "2011-120"),
        ("Loi-organique n° 2005-52 du 18 juillet 2005, étendant.", "loi organique", "2005-52"),
        ("<!-- page:2 -->\nLoi constitutionnelle n° 2002-51 du 1er juin 2002, portant modification.", "loi", "2002-51"),
    ):
        found = articles("LOIS\n\n" + heading + body)
        assert {(a["instrument_type"], a["instrument_number"]) for a in found} == {(kind, number)}, (heading, found)


if __name__ == "__main__":
    for name, check in list(globals().items()):
        if name.startswith("test_"):
            check()
    print("ok")
