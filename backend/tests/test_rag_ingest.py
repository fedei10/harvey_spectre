import unittest

from app.ai_engineering.rag.ingest import clean_code_article, clean_pdf_text, iso_date, split_articles, windows

# Synthetic JORT extract: tail of the previous text, page header, our text, then the next text.
JORT = """fin du texte précédent publié sur la même page.
N° 60
Journal Officiel de la République Tunisienne — 27 juillet 2004
Page 2100
Loi n° 2004-61 du 27 juillet 2004, complétant
le code des hydrocarbures.
Au nom du peuple,
Article premier. - Il est ajouté au code un article 52 bis ainsi con-
çu.
Art. 2. - La présente loi sera publiée au Journal Officiel.
Tunis, le 27 juillet 2004.
Décret n° 2004-1700 du 27 juillet 2004, portant nomination.
Article premier. - Texte d'un autre décret."""


class IngestTests(unittest.TestCase):
    def test_clean_pdf_text_keeps_only_this_document(self):
        text = clean_pdf_text(JORT, "Loi n° 2004-61 du 27 juillet 2004, complétant le code des hydrocarbures.")
        self.assertTrue(text.startswith("Loi n° 2004-61"))
        self.assertNotIn("Journal Officiel de la République Tunisienne —", text)
        self.assertNotIn("Décret n° 2004-1700", text)
        self.assertIn("ainsi conçu.", text)  # de-hyphenated

        labels = [label for label, _ in split_articles(text)]
        self.assertEqual(labels, ["Préambule", "Article premier", "Article 2"])

    def test_text_without_articles_is_one_piece(self):
        self.assertEqual(split_articles("Une circulaire sans articles."), [("", "Une circulaire sans articles.")])

    def test_windows_respect_size_and_keep_all_text(self):
        text = " ".join(f"Phrase numéro {i}." for i in range(300))
        parts = windows(text, size=200)
        self.assertTrue(all(len(p) <= 220 for p in parts))
        self.assertEqual(" ".join(parts), text)

    def test_windows_cut_text_without_punctuation(self):
        self.assertTrue(all(len(p) <= 200 for p in windows("x" * 1000, size=200)))

    def test_title_with_lois_tn_prefix_is_found(self):
        raw = "tail of previous text\nLoi n° 2014-54 du 19 août 2014, portant loi de finances.\nArticle premier. - Texte."
        text = clean_pdf_text(raw, "Loi de finances complémentaire 2014 : Loi n° 2014-54 du 19 août 2014, portant loi")
        self.assertTrue(text.startswith("Loi n° 2014-54"))

    def test_iso_date(self):
        self.assertEqual(iso_date("17 août 2022"), "2022-08-17")
        self.assertEqual(iso_date("1er janvier 2020"), "2020-01-01")
        self.assertIsNone(iso_date(""))

    def test_clean_code_article(self):
        raw = "La peine est exécutée.2 Art. 5 – Tiret 6 ajouté par la loi n° 2009-68.Page 4 sur 58 Suite.Fin"
        self.assertEqual(clean_code_article(raw), "La peine est exécutée. Suite. Fin")


if __name__ == "__main__":
    unittest.main()
