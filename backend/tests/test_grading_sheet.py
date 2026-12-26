import csv
import json

import pytest

from scripts.grading_sheet import COLUMNS, import_grades


def sheet(path, notes, delimiter=","):
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle, delimiter=delimiter)
        writer.writerow(COLUMNS)
        for i, note in enumerate(notes):
            writer.writerow([note, "R001", "Question, avec virgule ?", "Loi", "1", 2000, "ligne 1\nligne; 2", f"chunk{i}"])
    return path


@pytest.mark.parametrize("delimiter", [",", ";"])
def test_import_keeps_grades_and_counts_blanks(tmp_path, delimiter):
    out = tmp_path / "qrels.jsonl"
    assert import_grades(sheet(tmp_path / "s.csv", ["2", "", "0"], delimiter), out) == {"graded": 2, "left_blank": 1}
    assert [json.loads(l)["relevance"] for l in out.read_text().splitlines()] == [2, 0]


def test_a_wrong_grade_imports_nothing(tmp_path):
    out = tmp_path / "qrels.jsonl"
    with pytest.raises(SystemExit):
        import_grades(sheet(tmp_path / "s.csv", ["2", "3"]), out)
    assert not out.exists()
