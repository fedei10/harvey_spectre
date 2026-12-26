from segmentation import article_label
from test_segmentation import articles


def test_compound_headings_keep_the_subnumber():
    for raw, expected in [
        ("article 6-4 : texte", "6-4"),
        ("article 6 - 4 (nouveau) : texte", "6-4"),
        ("art. 94-2 premier alinéa (nouveau) : texte", "94-2"),
        ("art. 21‑12. — texte", "21-12"),
        ("article 6 - 4 jours de congé.", "6"),
        ("article 2 - 2025 est une année.", "2"),
        ("article 6 - 2° texte", "6"),
        ("article 2 (nouveau) : texte", None),
    ]:
        assert article_label(raw) == expected, raw


def test_amending_law_keeps_distinct_provisions():
    text = """Loi n° 2025-9 du 21 mai 2025, portant réglementation des contrats de travail.

Article premier - Sont abrogées les dispositions des articles 6-2, 6-3, 6-4 du Code du travail, et remplacées par ce qui suit :

Article 6 - 2 (nouveau) : Un article.

Article 6 - 3 (nouveau) : Un autre article.

Article 6 - 4 (nouveau) : Dernier article.

Art. 2 - Le présent texte sera publié."""
    assert [r["article_label"] for r in articles(text)] == ["premier", "6-2", "6-3", "6-4", "2"]
