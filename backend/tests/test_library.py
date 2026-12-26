import json

import pytest
from fastapi.testclient import TestClient

from app.api.v1.library import get_library
from app.infrastructure.library import Library, match_expression
from scripts import build_library as build
from scripts.serve_library import app


@pytest.fixture
def library(tmp_path):
    pdfs, markdown = tmp_path / "jort/journal-officiel", tmp_path / "md"
    for key, text in {
        "fr/1994/015": "<!-- page:1 -->\nSommaire\n<!-- page:2 -->\nLe préavis de rupture est notifié.",
        "ar/2018/032": "<!-- page:1 -->\nقانون عدد 20 لسنة 2018 يتعلق بالمؤسسات الناشئة",
    }.items():
        (markdown / key).parent.mkdir(parents=True)
        (markdown / f"{key}.md").write_text(text, encoding="utf-8")
    (pdfs / "fr/1994").mkdir(parents=True)
    (pdfs / "fr/1994/015.pdf").write_bytes(b"%PDF-1.4 test")
    segments = tmp_path / "segments.jsonl"
    segments.write_text("".join(json.dumps({
        "corpus": "journal-officiel", "parent_id": number, "title": title, "page_range": [2, 2],
        "source_path": "journal-officiel/fr/1994/015.md", "instrument_type": kind, "instrument_number": number,
    }) + "\n" for number, title, kind in [
        ("94-29", "Lois n° 94-29 du 21 février 1994, portant modification du code du travail (1).", "loi"),
        ("94-30", "Décret n° 94-30, portant nomination", "decret")]), encoding="utf-8")
    (tmp_path / "index").mkdir()
    out = build.Writer(tmp_path / "index/library.sqlite")
    build.add_statutes(out, segments, build.add_gazettes(out, pdfs, markdown))
    out.db.commit()
    out.db.close()
    return Library(tmp_path / "index/library.sqlite", jort=tmp_path / "jort", corpus=tmp_path / "corpus")


@pytest.mark.parametrize("query", ["94-29", "loi n° 1994-29", "Loi 94‑29", "modifications du code du travail"])
def test_a_statute_is_found_by_number_or_title(library, query):
    top = library.search(query)["items"][0]
    assert (top["ref"], top["kind"], top["page"], top["has_pdf"]) == ("94-29", "lois", 2, True)
    assert top["title"].endswith("code du travail")


def test_page_text_accents_and_arabic(library):
    hit = library.search("preavis de rupture")["items"][0]
    assert hit["key"] == "jort-fr-1994-015" and hit["page"] == 2 and "préavis" in hit["excerpt"]
    for query in ("2018-20", "المؤسسات الناشئة", "قانون عدد ٢٠ لسنة ٢٠١٨"):
        hit = library.search(query)["items"][0]
        assert hit["key"] == "jort-ar-2018-032" and not hit["has_pdf"]


def test_filters_browse_and_odd_input(library):
    assert [i["ref"] for i in library.search(kind="decrets")["items"]] == ["94-30"]
    assert library.search(kind="jort", lang="ar")["total"] == 1
    assert library.search("travail", year=2001)["total"] == 0
    for query in ('"', "* OR (", "de la", "NEAR(a b)", "-", "'"):
        library.search(query)
    assert match_expression("  ") is None


def test_routes_are_public_and_serve_ranges(library):
    app.dependency_overrides[get_library] = lambda: library
    try:
        client = TestClient(app)
        assert client.get("/v1/library/search", params={"q": "94-29"}).json()["total"] >= 1
        assert len(client.get("/v1/library/documents/jort-fr-1994-015").json()["laws"]) == 2
        partial = client.get("/v1/library/documents/jort-fr-1994-015/pdf", headers={"Range": "bytes=0-3"})
        assert partial.status_code == 206 and partial.content == b"%PDF"
        assert client.get("/v1/library/documents/jort-ar-2018-032/pdf").status_code == 404
        assert client.get("/v1/library/documents/jort-..%2Fx/pdf").status_code in (404, 422)
    finally:
        app.dependency_overrides.clear()


def test_contents_and_lists_do_not_duplicate_a_statute(tmp_path):
    rows = [("Loi n° 99-71, portant promulgation du code de la route", 1), ("- Loi n° 99-71 portant promulgation", 4),
            ("Loi n° 99-71, portant promulgation du code de la route", 3)]
    segments = tmp_path / "s.jsonl"
    segments.write_text("".join(json.dumps({"corpus": "journal-officiel", "parent_id": str(i), "title": title,
        "page_range": [page, page], "source_path": "journal-officiel/fr/1999/061.md", "instrument_type": "loi",
        "instrument_number": "99-71"}) + "\n" for i, (title, page) in enumerate(rows)), encoding="utf-8")
    out = build.Writer(tmp_path / "l.sqlite")
    assert build.add_statutes(out, segments, {"fr/1999/061": 1}) == 1
    assert out.db.execute("SELECT kind, page FROM entries").fetchall() == [("codes", 3)]
