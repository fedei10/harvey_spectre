"""python3 test_pist_recover.py"""
from pist_recover import is_arabic, masthead_matches, pdf_url, reflow

assert pdf_url("1959", "059").endswith("/1959F/Jo05959.pdf") and pdf_url("2018", "084").endswith("Jo0842018.pdf")
assert is_arabic("الرائد الرسمي JORT") and not is_arabic("Journal officiel الرائد")
assert masthead_matches("N° 24  Journal Officiel — 22 mars 2019", "2019", "024")
assert not masthead_matches("N° 25  Journal Officiel — 22 mars 2019", "2019", "024")
text = """Loi n° 2019-25 du 26 février 2019, relative à la
sécurité sanitaire.
Vu la constitution et notamment son
article 65 et la
loi n° 2005-60 du 18 juillet 2005,
Article premier - Les établis-
sements sont soumis au
Décret n° 90-1 du 2 mai 1990.
Art. 2 - Fin."""
assert reflow(text, "2019").split("\n\n") == [
    "Loi n° 2019-25 du 26 février 2019, relative à la sécurité sanitaire.",
    "Vu la constitution et notamment son article 65 et la loi n° 2005-60 du 18 juillet 2005,",
    "Article premier - Les établissements sont soumis au Décret n° 90-1 du 2 mai 1990.",
    "Art. 2 - Fin.\n",
]
assert reflow("Les périmètres sont\nN° 98 \nJournal Officiel de la République Tunisienne — 6 octobre 2026 \nPage 2049 \ncréés.", "2026") == "Les périmètres sont créés.\n"
assert reflow("Loi n° 47-36 du 28 septembre 1957 (3 rabia)", "1957").startswith("Loi n° 57-36 du")
assert reflow("Loi n° 57.8 du 12 août 1957", "1957").startswith("Loi n° 57-8 du")
assert reflow("Vu la loi n° 47-36 du 3 mai 1957", "1957") == "Vu la loi n° 47-36 du 3 mai 1957\n"
assert reflow("Loi n° 57-23 du 25 septembre 1937", "1957").startswith("Loi n° 57-23 du")
assert reflow("Loi n° 85-109 du 31 décembre 1985", "1986").startswith("Loi n° 85-109 du")
print("ok")
