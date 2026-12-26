import json
import sys

import make_fr_clean
from rebuild_fr_recovery import expand_titles


def test_same_wording_distinct_articles(tmp_path, monkeypatch):
    source = tmp_path / "source.jsonl"
    rows = [dict(source_path="issue.md", kind="article", text_lang="fr",
                 parent_id=p, article_label="2", text="Art. 2. - Le ministre est chargé de l'exécution.")
            for p in ["A", "A", "B"]]
    source.write_text("".join(json.dumps(r) + "\n" for r in rows))
    for name, opts, expected in [("default", [], ["A"]),
                                  ("distinct", ["--keep-distinct-articles"], ["A", "B"])]:
        dest = tmp_path / name
        monkeypatch.setattr(sys, "argv", ["clean", str(source), str(dest), *opts])
        make_fr_clean.main()
        assert [json.loads(line)["parent_id"] for line in dest.read_text().splitlines()] == expected


def test_title_expansion_respects_parent_and_stops_at_preamble():
    title = "Décret n° 95-1600 du 30 août 1995 relatif à"
    full = title + " titre privé."
    rows = [dict(parent_id="A", kind="act_context", title=title,
                 text=full + " Le Président de la République, Vu la loi"),
            dict(parent_id="A", kind="article", title=title),
            dict(parent_id="B", kind="article", title=title)]
    expand_titles(rows)
    assert [r["title"] for r in rows] == [full, full, title]


def test_wrapped_references_preserve_source_without_starting_new_acts():
    import segmentation as seg
    from fr_recovery_boundaries import continuations

    for previous, text in [
        ("Vu le décret portant", "nomination du ministre de la santé,"),
        ("affecté au", "Ministère des Affaires Culturelles : Président;"),
        ("modifié par le", "décret n° 90-1003 du 11 juin 1990"),
    ]:
        first = seg.Line(1, 10, previous, seg.matching_text(previous), False)
        second = seg.Line(1, 11, text, seg.matching_text(text), False)
        line = list(continuations([first, second]))[1]
        assert line.text == text and line.number == 11
        assert not seg.title_kind(line) and not seg.ISSUER.match(line.key)
        for boundary in (seg.replace(second, blank_before=True), seg.replace(second, page=2)):
            assert list(continuations([first, boundary]))[1] == boundary
