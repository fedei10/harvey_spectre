import json
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from app.ai_engineering.legal_rag.ingestion_policy import evaluate_segment
from app.models.ingestion import IngestionDecision, RetrievalCollection
from app.repositories.legal_segments import DatasetRecordError, iter_legal_segments
from app.schemas.legal_segment import LegalSegment, SourceLineRange


def record(**changes):
    fields = dict(
        id="seg", parent_id="act", part=1, corpus="journal-officiel", kind="article",
        lang="fr", text_lang="fr", year=2024, issue="1", source_path="journal.md",
        page_range=[0, 0], source_line_ranges=[dict(page=0, start_line=1, end_line=1)],
        text="Droit tunisien " * 10,
    )
    return {**fields, **changes}


class SchemaTests(unittest.TestCase):
    def test_strict_fields_and_text_boundaries(self):
        for changes in ({"year": "2024"}, {"text": " "}, {"text": "x" * 6001},
                        {"id": ""}, {"kind": "other"}, {"corpus": "other"}):
            with self.subTest(changes=list(changes)), self.assertRaises(ValidationError):
                LegalSegment(**record(**changes))
        segment = LegalSegment(**record(text="x" * 6000, note="extra"))
        self.assertEqual(segment.model_extra, {"note": "extra"})
        self.assertEqual(segment.review_flags, [])

    def test_source_line_bounds_and_metadata(self):
        line = SourceLineRange(page=0, start_line=0, end_line=0, source="JORT")
        self.assertEqual(line.model_extra, {"source": "JORT"})
        for field, value in (("page", -1), ("end_line", 0), ("start_line", "1")):
            with self.subTest(field=field), self.assertRaises(ValidationError):
                SourceLineRange(**(dict(page=1, start_line=1, end_line=1) | {field: value}))


class ReaderTests(unittest.TestCase):
    def test_stream_order_limit_and_physical_line_in_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "input.jsonl"
            records = iter_legal_segments(path)
            path.write_text("\n" + json.dumps(record(text="القانون"), ensure_ascii=False)
                            + "\n \n" + json.dumps(record(id="two")) + "\n{\n", encoding="utf-8")
            self.assertEqual(next(records).text, "القانون")
            self.assertEqual(next(records).id, "two")
            with self.assertRaises(DatasetRecordError) as error:
                next(records)
            self.assertIn(f"{path}:5\n", str(error.exception))
            self.assertIsInstance(error.exception.__cause__, ValidationError)
            self.assertEqual([s.id for s in iter_legal_segments(str(path), 2)], ["seg", "two"])

    def test_invalid_limits_precede_file_open(self):
        for limit in (0, -1):
            with self.assertRaisesRegex(ValueError, "limit must be greater than zero"):
                next(iter_legal_segments("absent", limit))

    def test_legacy_names_refer_to_canonical_objects(self):
        from app.ai_engineering.legal_rag import reader
        from app.schemas import index, policy

        self.assertIs(reader.DatasetRecordError, DatasetRecordError)
        self.assertIs(reader.iter_legal_segments, iter_legal_segments)
        self.assertIs(index.LegalSegment, LegalSegment)
        self.assertIs(index.SourceLineRange, SourceLineRange)
        self.assertIs(policy.evaluate_segment, evaluate_segment)
        self.assertIs(policy.RetrievalCollection, RetrievalCollection)
        self.assertIs(policy.IngestionDecision, IngestionDecision)


class PolicyTests(unittest.TestCase):
    def test_collection_for_each_kind(self):
        for kind, collection in {
            "article": "legal", "act": "legal", "act_context": "context",
            "act_signature": "context", "announcement": "business",
            "registration_claim": "review", "tribunal_notice": "review",
        }.items():
            reasons = ("unsupported_segment_kind",) if collection == "review" else ()
            with self.subTest(kind=kind):
                self.assertEqual(evaluate_segment(LegalSegment(**record(kind=kind))),
                                 IngestionDecision(RetrievalCollection(collection), reasons))

    def test_review_precedence_and_reason_order(self):
        cases = [
            (dict(text_lang="ar", text="قانون"), ["unsupported_text_language"]),
            (dict(lang="ar", text="قانون"), ["source_language_mismatch"]),
            (dict(text="قaق"), ["arabic_dominant_text"]),
            (dict(text="قa", review_flags=["kept", "suspected_sommaire_entry"]), []),
            (dict(kind="tribunal_notice", text="قa"), ["short_text", "unsupported_segment_kind"]),
        ]
        for changes, extra in cases:
            segment = LegalSegment(**record(**({"review_flags": ["kept"]} | changes)))
            original = list(segment.review_flags)
            with self.subTest(changes=changes):
                self.assertEqual(evaluate_segment(segment),
                                 IngestionDecision(RetrievalCollection.REVIEW, tuple(original + extra)))
                self.assertEqual(segment.review_flags, original)

    def test_notices_leave_legal_search_but_official_opinions_stay(self):
        cases = [
            (dict(instrument_type="avis", title="AVIS DE BORNAGE"), "business"),
            (dict(instrument_type="avis", title="Avis n° 6-2007 du Conseil constitutionnel"), "legal"),
            (dict(instrument_type="avis", title="AVIS", kind="article"), "legal"),
            (dict(instrument_type="avis", title="AVIS", kind="article", text="Le capital social est fixé à 60.000 dinars. " * 3), "business"),
            (dict(instrument_type="avis", title="AVIS DE CHANGE", kind="act"), "legal"),
            (dict(instrument_type="decision", title="Par décision de l'Assemblée Générale Extraordinaire du 3 mai 1968",
                  text="La société au capital de 10.000 dinars change de gérant. " * 3), "business"),
            (dict(instrument_type="decision", title="Décision de la commission d'agréments n° 2019-20",
                  text="Les actionnaires de l'établissement de paiement. " * 3), "legal"),
            (dict(instrument_type="nomination", text="NOMINATION D'UN GERANT\nSociété X au capital de 10.000 dinars " * 3), "business"),
            (dict(instrument_type="nomination", text="Monsieur X est nommé directeur au ministère. " * 3), "legal"),
        ]
        for changes, collection in cases:
            with self.subTest(changes=changes):
                decision = evaluate_segment(LegalSegment(**record(**({"kind": "act"} | changes))))
                self.assertEqual(decision.collection.value, collection)

    def test_short_text_uses_stripped_length(self):
        for size, reasons in ((99, ("short_text",)), (100, ())):
            segment = LegalSegment(**record(text=" " + "x" * size + " "))
            self.assertEqual(evaluate_segment(segment).reasons, reasons)
