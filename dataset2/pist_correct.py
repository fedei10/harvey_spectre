#!/usr/bin/env python3
"""Correct law numbers and titles that a scan misread, using the pist.tn catalogue.

A law the catalogue places in an issue, but the dataset lacks, is often present under
a misread number ("71-53" for 75-33) or without a title. An act is corrected only when
its own title matches the catalogue's title for that issue, clearly better than any
other act there. Untitled articles are named only when the law's heading stands
directly above them.

`restore` puts back law headings that the scan dropped at the top of a page. The laws
of an issue are printed in number order and each opens with "Au nom du peuple", so a law
is placed by its position between its neighbours. Line numbers stay the same.

    python3 pist_correct.py restore CLEAN.jsonl OUT_DIR           # corrected copies of issues
    python3 pist_correct.py plan CLEAN.jsonl CORRECTIONS.csv      # proposals to read
    python3 pist_correct.py apply CLEAN.jsonl CORRECTIONS.csv OUT.jsonl
"""
import collections
import csv
import json
import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATUTE = re.compile(
    r"\W*(?P<type>loi(?:[\s-]+(?:organique|constitutionnelle|d.orientation))?|d[ée]cret\s*-\s*loi(?: cadre)?)\s+n\s*[°oº]?\s*"
    r"(?P<year>\d{4}|\d{2})\s*[-.]\s*(?P<number>\d{1,4})\b(?P<rest>.*)", re.I | re.S)
TYPES = {"loi": "loi", "loi organique": "loi organique", "loi constitutionnelle": "loi", "decret-loi": "decret-loi"}
FIELDS = ["parent_id", "first_line", "last_line", "old_number", "old_title", "type", "number", "title", "score", "why", "articles"]
STOP = {"portant", "relative", "relatif", "modifiant", "completant", "modification", "tunisie", "tunisienne", "republique",
        "gouvernement", "entre", "conclu", "conclue", "approbation", "ratification", "dispositions", "certaines", "article",
        "articles", "date", "code", "loi", "lois", "decret", "arrete"}


def plain(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().lower()


def key(match: re.Match) -> str:
    year = match["year"]
    return f"{'19' + year if len(year) == 2 else year}-{int(match['number'])}"


def subject(rest: str) -> set[str]:
    """Meaningful words after the date, without what every law title says."""
    rest = re.sub(r"\([^)]*\)", " ", plain(rest).split(" - art.")[0])
    rest = re.sub(r"^\s*du\s+\S+\s+\w+\s+\d{4}", " ", rest)
    return {w for w in re.findall(r"[a-z]{4,}|\d{2,}", rest)} - STOP


def similarity(a: set[str], b: set[str]) -> float:
    return len(a & b) / len(a | b) if min(len(a), len(b)) >= 2 else 0.0


def catalogue() -> dict[str, dict[str, dict]]:
    """source_path -> law key -> entry."""
    out = collections.defaultdict(dict)
    for name in ("pist_tn/records.jsonl", "pist_tn_laws/records.jsonl"):
        for line in (ROOT / name).open(encoding="utf-8"):
            record = json.loads(line)
            title = record["title"]
            if "Ã" in title or "Â" in title:  # the export was read as Latin-1
                title = title.encode("latin-1", "ignore").decode("utf-8", "replace")
            match, where = STATUTE.match(title), re.match(r"(\d+)\D+(\d{4})", record["year_issue"])
            if match and where:
                path = f"journal-officiel/fr/{where[2]}/{where[1].zfill(3)}.md"
                out[path].setdefault(key(match), {"title": title, "subject": subject(match["rest"]),
                                                  "type": re.sub(r"\s*-\s*", "-", plain(match["type"]))})
    return out


def acts(dataset: Path, paths: set[str]) -> dict[str, dict[str, list[dict]]]:
    out = collections.defaultdict(lambda: collections.defaultdict(list))
    for line in dataset.open(encoding="utf-8"):
        if '"journal-officiel"' in line[:700]:
            record = json.loads(line)
            if record["source_path"] in paths and record["kind"].startswith(("article", "act_")):
                out[record["source_path"]][record["parent_id"]].append(record)
    return out


def held(dataset: Path) -> set[tuple[str, str]]:
    """(source_path, law key) of every law found in its own issue."""
    numbers = set()
    for line in dataset.open(encoding="utf-8"):
        if '"journal-officiel"' in line[:700] and '"instrument_type": "' in line:
            record = json.loads(line)
            match = re.fullmatch(r"(\d{4}|\d\d)\s*-\s*(\d+)", record.get("instrument_number") or "")
            if match and "loi" in (record["instrument_type"] or ""):
                numbers.add((record["source_path"], f"{'19' + match[1] if len(match[1]) == 2 else match[1]}-{int(match[2])}"))
    return numbers


def start(record: dict) -> int:
    return record["source_line_ranges"][0]["start_line"]


def plan(dataset: Path, output: Path) -> None:
    listed, present = catalogue(), held(dataset)
    missing = {path: {k: v for k, v in laws.items() if (path, k) not in present | CATALOGUE_ERRORS} for path, laws in listed.items()}
    missing = {path: laws for path, laws in missing.items() if laws}
    found, rows, seen = acts(dataset, set(missing)), [], set()
    for path, laws in sorted(missing.items()):
        titled = {}
        for parent, records in found[path].items():
            title = next((r["title"] for r in records if r["title"]), "")
            match = STATUTE.match(re.sub(r"^Annexe — ", "", title))
            if match:
                titled[parent] = (key(match), title, subject(match["rest"]), records)
        for number, entry in laws.items():
            scores = sorted(((similarity(entry["subject"], s), p) for p, (_, _, s, _) in titled.items()), reverse=True)
            best, parent = scores[0] if scores else (0, None)
            second = scores[1][0] if len(scores) > 1 else 0
            if best >= 0.6 and best - second >= 0.25 and parent not in seen:
                old, title, words, records = titled[parent]
                own = listed[path].get(old)  # is the printed number right for this very title?
                if own is None or similarity(own["subject"], words) < best - 0.25:
                    seen.add(parent)
                    rows.append(row(parent, records, number, entry, best, "title matches", old, title))
                    continue
            rows += headed(path, number, entry, found[path])
    with output.open("x", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(rows)
    print(json.dumps({"missing_laws": sum(map(len, missing.values())), "corrections": len(rows)}))


def row(parent, records, number, entry, score, why, old="", title="") -> dict:
    printed = number[2:] if number.startswith("19") else number
    clean = re.sub(r"\s+", " ", re.sub(r"\(rectificatif\)", "", entry["title"]).split(":")[0].split(" - Art.")[0]).strip()
    return {"parent_id": parent, "first_line": min(map(start, records)), "last_line": max(map(start, records)),
            "old_number": old, "old_title": title, "type": TYPES.get(entry["type"], "loi"), "number": printed, "title": clean,
            "score": round(score, 2), "why": why, "articles": sum(r["kind"] == "article" for r in records)}


def headed(path: str, number: str, entry: dict, parents: dict) -> list[dict]:
    """Untitled articles that follow the law's own heading, before any other act."""
    source = ROOT / path
    if not source.exists():
        return []
    for index, line in enumerate(source.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
        match = STATUTE.match(line)
        if not match or key(match) != number or re.search(r"\.{2,}|…|\|\s*$|\s\d{2,4}\s*$", line):
            continue
        if similarity(entry["subject"], subject(match["rest"])) < 0.5:
            continue
        after = sorted((min(map(start, records)), parent) for parent, records in parents.items() if min(map(start, records)) >= index)
        if after:
            first, parent = after[0]
            records = parents[parent]
            if first - index <= 40 and not any(r["title"] or r["instrument_number"] for r in records):
                return [row(parent, records, number, entry, 1, "heading above untitled articles")]
    return []


OPENING = re.compile(r"\W*au nom du peuple", re.I)
FIRST_ARTICLE = re.compile(r"[#*_\s]*article\s+(?:premier|unique|1\s*er)\b(?!\s*\()", re.I)
ENDING = re.compile(r"travaux pr[ée]paratoires|journal officiel de la r[ée]publique|loi de l.[ée]tat|^\W*(?:fait à )?tunis,? le", re.I)
OTHER_ACT = re.compile(r"[#*_\s]*(?:d[ée]cret|arr[êe]t[ée]|avis|d[ée]crets et arr[êe]t[ée]s|minist[èe]re)\b", re.I)


# The printed gazette was checked on pist.tn and says otherwise (89-63, twice).
CATALOGUE_ERRORS = {("journal-officiel/fr/1989/049.md", "1989-66"),
                    ("journal-officiel/fr/2009/051.md", "2009-39"),  # 2009-39 is the early-retirement law of 8 July
                    ("journal-officiel/fr/2012/001.md", "2012-27")}  # filed under the wrong issue
# The first scan invented articles here: one sentence repeated under many article numbers.
INVENTED = {f"journal-officiel/fr/{issue}.md" for issue in ("1959/001", "1959/022", "1959/045", "1960/028")}
# The scan lost the heading, the opening and the first article: placed by reading the page.
BY_HAND = {"journal-officiel/fr/2010/051.md": {"2010-33": "La liste des experts judiciaires contient"},
           "journal-officiel/fr/1981/042.md": {"1981-49": "L'Office est réputé commerçant"}}


def missing_headings(lines: list[str], laws: dict[str, dict], lacking: set[str]) -> dict[int, str]:
    """Index of the line that a dropped heading precedes -> law key. `laws` is in printed order."""
    order, starts, head, seen = list(laws), [], None, 0  # starts: (line index, printed law or None)
    for i, line in enumerate(lines):
        match = STATUTE.match(line)
        if match and not re.search(r"\.{2,}|…|\s\d{2,4}\s*$", line):
            head, seen = key(match), i
        elif OPENING.match(line):
            starts.append((i, head if head and i - seen <= 8 else None))
            head = None
    known = [law for _, law in starts if law]
    if len(starts) == len(order) and all(printed in (None, law) for (_, printed), law in zip(starts, order)):
        return {i: law for (i, printed), law in zip(starts, order) if printed is None and law in lacking}
    out = {}
    for i, printed in starts:  # a damaged heading ("Les N° 74-00 du …") may still show its subject
        above = next((lines[j] for j in range(i - 1, max(i - 8, -1), -1) if lines[j].strip()), "")
        words = subject(re.sub(r"^.*?\b(?=du \d)", "", above))
        for law in lacking - set(out.values()):
            if printed is None and similarity(laws[law]["subject"], words) >= 0.6:
                out[i] = law
    if [k for k in order if k in known] != known:  # numbers misread or out of order: position proves nothing
        return out
    where = {law: i for i, law in starts if law}
    for n, law in enumerate(order[1:], 1):
        # The opening went with the heading: the law begins at the second "Article premier" after its neighbour.
        if law in where or law not in lacking or order[n - 1] not in where:
            continue
        end = next((where[k] for k in order[n + 1:] if k in where), len(lines))
        firsts, ended = 0, False
        for i in range(where[order[n - 1]], end):
            if firsts and OTHER_ACT.match(lines[i]):
                break
            ended = ended or bool(firsts and ENDING.search(lines[i]))
            if FIRST_ARTICLE.match(lines[i]):
                firsts += 1
                if firsts == 2:
                    title, text = laws[law]["subject"], plain(" ".join(lines[i:i + 8]))
                    if ended and title and sum(w in text for w in title) >= len(title) / 2:
                        out[i] = law
                    break
    return out


def drop_invented(lines: list[str]) -> int:
    """Blank article lines whose sentence appears under four or more article numbers."""
    article = re.compile(r"\W*art(?:icle|\.)?\s*\.?\s*\d+\W*(.{30,})", re.I)
    where = collections.defaultdict(list)
    for i, line in enumerate(lines):
        if match := article.match(line):
            where[re.sub(r"[\d\W_]+", " ", plain(match[1])).strip()].append(i)
    bad = [i for places in where.values() if len(places) >= 4 for i in places]
    for i in bad:
        lines[i] = ""
    return len(bad)


def restore(dataset: Path, output: Path) -> None:
    present = held(dataset)
    listed = catalogue()
    for path in sorted(listed.keys() | INVENTED):
        laws, source = listed.get(path, {}), ROOT / path
        laws = {k: laws[k] for k in sorted(laws, key=lambda k: [*map(int, k.split("-"))]) if not laws[k]["type"].startswith("decret")}
        lacking = {k for k in laws if (path, k) not in present | CATALOGUE_ERRORS}
        if not source.exists() or not (lacking or path in INVENTED):
            continue
        lines = source.read_text(encoding="utf-8", errors="replace").splitlines()
        contents = {key(m): line for line in lines[:120] if (m := STATUTE.match(line)) and len(subject(m["rest"])) > 1}
        places = missing_headings(lines, laws, lacking)
        for law, begins in BY_HAND.get(path, {}).items():
            places |= {i: law for i, line in list(enumerate(lines))[::-1] if law in lacking and line.startswith(begins)}
        places = {i: law for i, law in places.items() if i == min(j for j, k in places.items() if k == law)}
        added = 0
        if path in INVENTED:
            added = drop_invented(lines)
            print(path[-11:-3], added, "invented lines removed", sep=" | ")
        for index, law in sorted(places.items()):
            blank = next((j for j in range(index - 1, max(index - 4, -1), -1) if not lines[j].strip()), None)
            if blank is None:
                print(path[-11:-3], law, "no blank line")
                continue
            title = re.sub(r"[\s.…]*\d{1,4}\s*$", "", contents.get(law) or laws[law]["title"].split(":")[0].split(" - Art.")[0])
            print(path[-11:-3], index + 1, title[:100], " ".join(lines[index:index + 5])[:110], sep=" | ")
            lines[blank] = title.strip()
            added += 1
        if added:
            target = output / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("\n".join(lines) + "\n", encoding="utf-8")


def apply(dataset: Path, corrections: Path, output: Path) -> None:
    with corrections.open(encoding="utf-8-sig", newline="") as stream:
        wanted = {r["parent_id"]: r for r in csv.DictReader(stream, delimiter=";")}
    ids, changed = [(p, p.encode()) for p in wanted], collections.Counter()
    pattern = re.compile(rb'"parent_id": ?"([^"]+)"')
    index = {encoded: wanted[p] for p, encoded in ids}
    with dataset.open("rb") as inp, output.open("xb") as out:
        for line in inp:
            fix = index.get(pattern.search(line)[1])
            if fix:
                record = json.loads(line)
                annex = (record["title"] or "").startswith("Annexe — ")
                record |= {"instrument_number": fix["number"], "instrument_type": fix["type"],
                           "title": ("Annexe — " if annex else "") + fix["title"]}
                changed[fix["parent_id"]] += 1
                line = (json.dumps(record, ensure_ascii=False) + "\n").encode()
            out.write(line)
    assert set(changed) == set(wanted), set(wanted) - set(changed)
    print(json.dumps({"laws": len(changed), "records": sum(changed.values())}))


if __name__ == "__main__":
    {"restore": restore, "plan": plan, "apply": apply}[sys.argv[1]](*map(Path, sys.argv[2:]))
