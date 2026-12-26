"""Phase I corpus quality: auditor, cleaning, structure, dedup, alignment, releases."""
import json
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

from app.schemas.legal_segment import LegalSegment
from app.ai_engineering.legal_rag.corpus import (
    alignment, audit, boilerplate, classification, dedup, references, release, sampling, signals, structure,
)

BACKEND = Path(__file__).resolve().parents[1]
ACT = "journal-officiel/fr/1999/061:L10"
LAW_TITLE = "Loi n° 99-71 du 30 juillet 1999, portant code des droits réels."


def segment(**changes) -> LegalSegment:
    fields = dict(
        id=f"{ACT}:article:L20:1", parent_id=ACT, part=1, corpus="journal-officiel", kind="article",
        lang="fr", text_lang="fr", year=1999, issue="061", source_path="journal-officiel/fr/1999/061.md",
        page_range=[3, 4], source_line_ranges=[dict(page=3, start_line=1, end_line=9)],
        title=LAW_TITLE, instrument_type="loi", instrument_number="99-71", article_label="2",
        text="ART. 2. — Le propriétaire jouit de sa chose dans les limites fixées par la loi et les règlements.",
    )
    return LegalSegment(**{**fields, **changes})


def codes(result) -> set[str]:
    return {issue.code for issue in result.issues}


class ReferenceTests(unittest.TestCase):
    def test_french_and_arabic_references_share_canonical_numbers(self):
        fr = references.find_instruments("Loi organique n° 2016-71 du 3 août 2016 et loi n° 99-71")
        ar = references.find_instruments("القانون الأساسي عدد 71 لسنة 2016 مؤرخ في 3 أوت 2016")
        self.assertEqual([(r.type, r.number) for r in fr], [("loi_organique", "2016-71"), ("loi", "1999-71")])
        self.assertEqual((ar[0].type, ar[0].number, ar[0].date), ("loi_organique", "2016-71", date(2016, 8, 3)))
        self.assertEqual(fr[0].date, date(2016, 8, 3))

    def test_articles_dates_and_jort(self):
        labels = [a.label for a in references.find_articles("Article premier, art. 12 bis, الفصل 15، الفصل الوحيد")]
        self.assertEqual(labels, ["1", "12 bis", "15", "unique"])
        self.assertEqual(references.parse_date("le 1er janvier 1957"), date(1957, 1, 1))
        self.assertIsNone(references.parse_date("le 31 février 1957"))
        self.assertEqual(references.find_jort_numbers("JORT n° 61 ; الرائد الرسمي عدد 012"), ["61", "12"])


class SignalTests(unittest.TestCase):
    def test_scores_prose_above_tables_and_detects_script(self):
        prose = signals.measure("Le présent décret sera publié au Journal officiel de la République tunisienne.")
        table = signals.measure("| 9 / 6 | 1.697 | 1.711 |\n|---|---|---|\n| Row | Col F |")
        self.assertGreater(signals.ocr_quality(prose), 0.9)
        self.assertLess(signals.ocr_quality(table), 0.3)
        self.assertEqual(signals.detect_script("يدخل هذا المنشور حيز التنفيذ"), "ar")
        self.assertEqual(prose.script, "fr")

    def test_transcription_notes_are_removed_but_prose_is_kept(self):
        text = "**Top half**\nTexte réel du décret.\n*(No page number is printed on this page.)*"
        self.assertEqual(signals.remove_transcription_notes(text), "Texte réel du décret.")


class AuditTests(unittest.TestCase):
    def test_clean_article_has_no_issues(self):
        result = audit.audit_segment(segment())
        self.assertEqual(result.issues, [])
        self.assertIsNone(result.worst)

    def test_content_defects(self):
        cases = {
            "transcription_notes": dict(text="**Top section (header and title)**\n" + "Texte de loi. " * 10),
            "numeric_table": dict(text="| 1 | 2.5 | 3.75 |\n|---|---|---|\n| 4 | 5.25 | 6.5 |\n| 7 | 8 | 9 |"),
            "empty_after_cleaning": dict(text="*(No page number is printed on this page.)*"),
            "script_mismatch": dict(text="يدخل هذا المنشور حيز التنفيذ بداية من تاريخ الإشعار به"),
            "title_only": dict(kind="act", text=LAW_TITLE, article_label=None),
            "page_number_in_title": dict(title=LAW_TITLE[:-1] + ". 186"),
        }
        for code, changes in cases.items():
            with self.subTest(code=code):
                self.assertIn(code, codes(audit.audit_segment(segment(**changes))))

    def test_metadata_and_provenance_defects(self):
        earlier = "journal-officiel/fr/1998/061:L10"
        cases = {
            "article_label_mismatch": dict(article_label="3"),
            "instrument_number_not_in_title": dict(instrument_number="29"),
            "act_dated_after_publication": dict(year=1998, id=f"{earlier}:x", parent_id=earlier,
                                                source_path="journal-officiel/fr/1998/061.md"),
            "id_metadata_mismatch": dict(issue="062"),
            "id_not_under_parent": dict(parent_id="other"),
            "line_range_outside_pages": dict(source_line_ranges=[dict(page=9, start_line=1, end_line=2)]),
        }
        for code, changes in cases.items():
            with self.subTest(code=code):
                self.assertIn(code, codes(audit.audit_segment(segment(**changes))))
        unique = segment(article_label="unique", text="ARTICLE UNIQUE. — L'article 3 de la loi est modifié.")
        self.assertNotIn("article_label_mismatch", codes(audit.audit_segment(unique)))

    def test_article_sequence_reports_gaps_and_repeats(self):
        sequence = audit.ArticleSequence()
        for label in ("premier", "2", "2", "5"):
            sequence.add(segment(article_label=label))
        found = {issue.code: issue.detail for issue in sequence.flush(ACT)}
        self.assertEqual(found, {"missing_articles": "[3, 4]", "repeated_articles": "[2]"})
        self.assertEqual(sequence.flush(ACT), [])


class CleaningAndClassificationTests(unittest.TestCase):
    def test_page_furniture_is_stripped_and_content_kept(self):
        text = ("Art. 3. — Texte.\nJOURNAL OFFICIEL DE LA REPUBLIQUE TUNISIENNE — 12 Décembre 1957\n"
                "N° 12\n345\nCapital social : 1.000 dinars")
        cleaned, removed = boilerplate.strip_page_furniture(text)
        self.assertEqual((cleaned, removed), ("Art. 3. — Texte.\nCapital social : 1.000 dinars", 3))

    def test_rules_name_their_evidence(self):
        cases = [
            (segment(), "law"),
            (segment(title="Décret n° 2017-12 du 5 janvier 2017", instrument_type=None), "decree"),
            (segment(corpus="annonces-legales", kind="announcement"), "legal_announcement"),
            (segment(kind="act", title=None, instrument_type=None,
                     text="M. Ali Ben Salah est nommé directeur général."), "appointment"),
            (segment(kind="act_signature"), "signature"),
        ]
        for record, label in cases:
            with self.subTest(label=label):
                self.assertEqual(classification.classify(record).label, label)


class StructureTests(unittest.TestCase):
    TEXT = (
        "Loi n° 99-71 du 30 juillet 1999.\nAu nom du peuple,\n"
        "TITRE PREMIER — Dispositions générales\nChapitre 1 — Champ\n"
        "Article premier. — Premier article.\n**Art. 2.** — Deuxième article.\n"
        "Chapitre 2\nArticle 3 bis : Troisième.\nالفصل 4 : الفصل الرابع."
    )

    def test_split_articles_keeps_preamble_labels_and_heading_path(self):
        blocks = structure.split_articles(self.TEXT)
        self.assertEqual([b.label for b in blocks], [None, "1", "2", "3 bis", "4"])
        self.assertEqual(blocks[1].path, ("Titre PREMIER — Dispositions générales", "Chapitre 1 — Champ"))
        self.assertEqual(blocks[3].path, ("Titre PREMIER — Dispositions générales", "Chapitre 2"))
        self.assertTrue(blocks[2].text.startswith("**Art. 2.**"))
        self.assertEqual(self.TEXT[blocks[1].start:blocks[1].end].strip(), blocks[1].text)

    def test_long_articles_split_inside_the_article_only(self):
        body = "Article 7. — " + " ".join(f"Phrase numéro {i} du texte." for i in range(200))
        block = structure.split_articles(body)[0]
        chunks = structure.chunk_article(block, max_chars=500, overlap=50)
        self.assertGreater(len(chunks), 3)
        self.assertTrue(all(len(c.text) <= 500 and c.article == "7" for c in chunks))
        self.assertEqual([c.part for c in chunks], list(range(1, len(chunks) + 1)))
        self.assertEqual(chunks[0].context, "Article 7")


class DuplicateTests(unittest.TestCase):
    def test_exact_and_near_duplicates(self):
        base = " ".join(f"mot{i}" for i in range(300))
        index = dedup.DuplicateIndex(threshold=0.8)
        self.assertEqual(index.add("a", base), [])
        self.assertEqual(index.add("b", "## " + base.upper()), [("exact", "a", 1.0)])
        near = index.add("c", base.replace("mot150", "autre"))
        self.assertEqual(near[0][:2], ("near", "a"))
        self.assertEqual(index.add("d", " ".join(f"x{i}" for i in range(300))), [])


class SamplingAlignmentReleaseTests(unittest.TestCase):
    def test_reservoir_keeps_population_per_stratum(self):
        sampler = sampling.StratifiedSampler(per_stratum=3, seed=1)
        for i in range(50):
            sampler.offer(("a",), {"id": i})
        sampler.offer(("b",), {"id": "only"})
        rows = list(sampler.records())
        self.assertEqual(len(rows), 4)
        self.assertEqual({r["stratum_population"] for r in rows if r["stratum"] == "a"}, {50})

    def test_french_arabic_acts_align_by_reference(self):
        aligner = alignment.Aligner()
        fr = segment(kind="act", id=f"{ACT}:act:L10:1", text=LAW_TITLE)
        ar = segment(kind="act", lang="ar", text_lang="ar", id="journal-officiel/ar/1999/061:L5:act:L5:1",
                     parent_id="journal-officiel/ar/1999/061:L5", source_path="journal-officiel/ar/1999/061.md",
                     title="قانون عدد 71 لسنة 1999 مؤرخ في 30 جويلية 1999", text="قانون عدد 71 لسنة 1999")
        for record in (fr, ar):
            aligner.add(alignment.act_key(record))
        self.assertEqual(
            [(a.fr_parent, a.ar_parent, a.method) for a in aligner.alignments()],
            [(ACT, "journal-officiel/ar/1999/061:L5", "reference")],
        )
        self.assertIsNone(alignment.act_key(segment()))  # articles are not act heads

    def test_release_diff(self):
        change = release.diff_releases({"a": "1", "b": "2", "c": "3"}, {"a": "1", "b": "9", "d": "4"})
        self.assertEqual(change.summary(), {"added": 1, "changed": 1, "removed": 1})
        self.assertEqual(change.upserts, {"b", "d"})


class AuditCommandTests(unittest.TestCase):
    def test_command_writes_reports_from_a_temporary_jsonl(self):
        records = [
            segment(article_label="2"),
            segment(id=f"{ACT}:article:L30:1", article_label="4", text="ART. 4. — Texte.\n" + "x " * 5),
            segment(id=f"{ACT}:article:L40:1", article_label="5", text=segment().text),
        ]
        with tempfile.TemporaryDirectory() as directory:
            dataset, out = Path(directory) / "in.jsonl", Path(directory) / "audit"
            dataset.write_text("\n".join(r.model_dump_json() for r in records) + "\n", encoding="utf-8")
            subprocess.run(
                [sys.executable, "scripts/audit_corpus.py", "--dataset", str(dataset), "--out", str(out)],
                cwd=BACKEND, env={"PYTHONPATH": str(BACKEND)}, check=True, capture_output=True,
            )
            report = json.loads((out / "report.json").read_text())
            issues = [json.loads(line) for line in (out / "issues.jsonl").read_text().splitlines()]
            self.assertEqual(report["totals"]["segments"], 3)
            self.assertIn("exact_duplicate:info", report["issues"])
            self.assertIn({"code": "missing_articles", "severity": "warning", "detail": "[1, 3]"},
                          next(i for i in issues if i["id"] == ACT)["issues"])
            self.assertEqual(len((out / "sample.jsonl").read_text().splitlines()), 3)


class ReleaseCommandTests(unittest.TestCase):
    def run_command(self, directory: Path, dataset: Path, *args: str) -> dict:
        done = subprocess.run(
            [sys.executable, "scripts/corpus_release.py", "--dataset", str(dataset),
             "--releases", str(directory / "releases"), *args],
            cwd=BACKEND, env={"PYTHONPATH": str(BACKEND)}, check=True, capture_output=True, text=True,
        )
        return json.loads(done.stdout)

    def test_build_diff_and_dry_apply(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            dataset = directory / "in.jsonl"
            first = [segment(), segment(id=f"{ACT}:article:L30:1", text="ART. 3. — Ancien texte. " * 6)]
            dataset.write_text("\n".join(r.model_dump_json() for r in first) + "\n", encoding="utf-8")
            self.assertEqual(self.run_command(directory, dataset, "build", "v1")["records"], 2)
            second = [first[0], segment(id=f"{ACT}:article:L30:1", text="ART. 3. — Nouveau texte. " * 6),
                      segment(id=f"{ACT}:article:L40:1", text="ART. 4. — Ajouté. " * 8)]
            dataset.write_text("\n".join(r.model_dump_json() for r in second) + "\n", encoding="utf-8")
            self.run_command(directory, dataset, "build", "v2")
            self.assertEqual(self.run_command(directory, dataset, "diff", "v1", "v2"),
                             {"added": 1, "changed": 1, "removed": 0})
            applied = self.run_command(directory, dataset, "apply", "v1", "v2", "--index", "x", "--dry-run")
            self.assertEqual(applied["to_index"], 2)
            with self.assertRaises(subprocess.CalledProcessError):
                self.run_command(directory, dataset, "build", "v2")  # releases are immutable

    def test_title_only_correction_is_a_change_but_keeps_the_text_hash(self):
        with tempfile.TemporaryDirectory() as directory:
            directory = Path(directory)
            dataset = directory / "in.jsonl"
            for version, title, flags in (("v1", "Mauvais titre", []), ("v2", None, ["suspected_sommaire_entry"])):
                dataset.write_text(segment(title=title, review_flags=flags).model_dump_json() + "\n", encoding="utf-8")
                self.run_command(directory, dataset, "build", version)
            self.assertEqual(self.run_command(directory, dataset, "diff", "v1", "v2")["changed"], 1)
            applied = self.run_command(directory, dataset, "apply", "v1", "v2", "--index", "x", "--dry-run")
            self.assertEqual((applied["to_index"], applied["not_legal"]), (0, 1))
            old, new = (release.read_chunk_hashes(directory / "releases" / v / "chunks.tsv") for v in ("v1", "v2"))
            self.assertEqual(old, new)  # judgments still follow the text


class AliasTests(unittest.IsolatedAsyncioTestCase):
    async def test_promote_swaps_atomically_and_rollback_picks_previous_version(self):
        from unittest.mock import AsyncMock
        from app.infrastructure.elasticsearch import aliases

        client = AsyncMock()
        client.indices.exists_alias.return_value = True
        client.indices.get_alias.return_value = {"legal_v2": {}}
        client.indices.get.return_value = {"legal_v1": {}, "legal_v2": {}, "legal_v10": {}, "legal_other": {}}
        self.assertEqual(await aliases.list_versions(client, "legal"), [1, 2, 10])
        self.assertEqual(await aliases.promote(client, "legal", "legal_v10"), "legal_v2")
        client.indices.update_aliases.assert_awaited_with(actions=[
            {"remove": {"index": "legal_v2", "alias": "legal"}},
            {"add": {"index": "legal_v10", "alias": "legal"}},
        ])
        self.assertEqual(await aliases.rollback(client, "legal"), "legal_v1")
        client.indices.get_alias.return_value = {"legal_v1": {}}
        with self.assertRaises(RuntimeError):
            await aliases.rollback(client, "legal")


if __name__ == "__main__":
    unittest.main()
