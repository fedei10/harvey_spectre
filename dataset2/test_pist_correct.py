"""python3 test_pist_correct.py"""
import json
import tempfile
from pathlib import Path

from pist_correct import FIELDS, STATUTE, apply, drop_invented, key, missing_headings, similarity, subject

m = STATUTE.match("Loi N° 71-53 du 14 mai 1975, portant promulgation de la loi organique des Communes (1).")
assert key(m) == "1971-53" and key(STATUTE.match("Décret- loi n° 2011-1 du 19 février 2011")) == "2011-1"
right = subject(STATUTE.match("Loi n° 75-33 du 14 Mai 1975, portant promulgation de la loi organique des communes")["rest"])
other = subject(STATUTE.match("Loi N° 75-35 du 14 mai 1975, portant loi organique du budget des collectivités")["rest"])
assert similarity(right, subject(m["rest"])) == 1 and similarity(right, other) < 0.6
assert similarity(subject(" du 2 mai 1975, portant ratification"), subject(" du 3 mai 1975, portant ratification")) == 0

laws = {f"2003-{n}": {"subject": subject(t)} for n, t in ((29, "accord garantie banque"), (30, "code minier"), (31, "pension enfant"))}
page = lambda n, s: [f"Loi n° 2003-{n} du 28 avril 2003, portant {s}.", "", "Au nom du peuple,", "Article premier. - Texte.", "Tunis, le 28 avril 2003."]
lost = ["", "Au nom du peuple,", "Article premier. - Code minier.", "Tunis, le 28 avril 2003."]
assert missing_headings(page(29, "accord") + lost + page(31, "pension"), laws, {"2003-30"}) == {6: "2003-30"}
assert missing_headings(page(29, "accord") + ["", *lost[2:]] + page(31, "pension"), laws, {"2003-30"}) == {6: "2003-30"}
assert missing_headings(page(29, "accord") + ["", "Article premier. - Autre chose."] + page(31, "pension"), laws, {"2003-30"}) == {}

looped = [f"Art. {n}. — Les cotisations sont conformes à l'article 1 de la loi." for n in range(9, 14)] + ["Art. 14. — La présente loi sera publiée au Journal officiel."]
assert drop_invented(looped) == 5 and looped[:5] == [""] * 5 and looped[5]

with tempfile.TemporaryDirectory() as tmp:
    data, fixes, out = Path(tmp, "a"), Path(tmp, "b"), Path(tmp, "c")
    rows = [{"parent_id": p, "instrument_number": "71-53", "instrument_type": "loi", "title": t, "text": "Loi N° 71-53"}
            for p, t in (("x:L1", "Annexe — Loi"), ("x:L10", "Loi"))]
    data.write_text("".join(json.dumps(r) + "\n" for r in rows))
    fixes.write_text(";".join(FIELDS) + "\nx:L1;1;1;;;loi;75-33;Loi n° 75-33;1;;1\n")
    apply(data, fixes, out)
    a, b = map(json.loads, out.read_text().splitlines())
    assert (a["instrument_number"], a["title"], a["text"]) == ("75-33", "Annexe — Loi n° 75-33", "Loi N° 71-53")
    assert b == rows[1]
print("ok")
