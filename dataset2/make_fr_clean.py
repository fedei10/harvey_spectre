"""Emit segments_fr_clean.jsonl: drop junk rows, dedupe exact-identical text
within the same source file only, flag suspected sommaire captures.

Run:  python3 make_fr_clean.py segments_fr.v3.jsonl segments_fr_clean.v3.jsonl
Same schema, fewer rows. Refuses to overwrite an existing output.
"""
import argparse
import json
import re

PAGEREF = re.compile(r"^!\[img-\d")
ISBN = re.compile(r"\b(978|977)-\d")
PRICE = re.compile(r"Din ?ars?|dinar|F\.O\.D\.E\.C|prix|Prix|Imprimerie Officielle")
PAGESITE = re.compile(r"site web de l'?Imprimerie|Imprimerie Officielle de la R")

# Sommaire/TOC line shape: short record whose content lines are either markdown
# headings or "TITLE <page-number>" entries. Real acts don't end lines with a
# bare gazette page number.
SOMMAIRE_LINE = re.compile(r"^\s*#{0,4}\s*\S.*?\s+\d{3,4}\s*$")
HEADING_ONLY = re.compile(r"^\s*#{1,6}\s+\S")


def drop_reason(text: str) -> str | None:
    t = text or ""
    if len(t) < 20:
        return "id-only/near-empty"
    # banner drops only apply to short stub records: long legal texts legitimately
    # carry the JO colophon ("Prix du numéro ... dinars + 1% F.O.D.E.C.") as a footer
    if len(t) < 600 and (ISBN.search(t) or PAGESITE.search(t)
                         or (PAGEREF.match(t.strip()) and PRICE.search(t))):
        return "ad-banner"
    return None


def suspected_sommaire(text: str) -> bool:
    t = (text or "").strip()
    if not t or len(t) > 400:
        return False
    lines = [l for l in t.splitlines() if l.strip()]
    if not lines or len(lines) > 8:
        return False
    entries = 0
    for l in lines:
        s = l.strip()
        if HEADING_ONLY.match(s):
            continue
        if SOMMAIRE_LINE.match(s):
            entries += 1
        else:
            return False
    if entries >= 2:
        return True
    # single-entry record: only flag when the trailing number cannot be a year
    # (gazette page numbers run into the thousands; years stay 1900-2030)
    if entries == 1 and len(t) < 120:
        m = re.search(r"(\d{4})\s*$", t)
        if m and not (1900 <= int(m[1]) <= 2030):
            return True
    return False


TOC_PAGE_END = re.compile(r"\s\d{1,4}\s*$")


# Several contents lines in one record, usually below the name of their ministry.
CONTENTS_END = re.compile(r"(?<![°º])(?:[^\W\d]{2,}|[.)»\"”])\s+\d{1,4}$")
ENDS_IN_DATE = re.compile(
    r"(?:janvier|f[ée]vrier|mars|avril|mai|juin|juillet|ao[uû]t|septembre|octobre|novembre|d[ée]cembre"
    r"|ann[ée]e|gestion|exercice)\s+(?:19|20)\d\d$", re.IGNORECASE)
SENTENCE = re.compile(r"\b(?:est|sont|a été|ont été|sera|seront|nommée?s?)\b", re.IGNORECASE)


def is_contents_block(r: dict) -> bool:
    text = (r.get("text") or "").strip()
    return (r.get("corpus") == "journal-officiel" and r.get("kind") == "act"
            and len(text) < 500 and len(text.splitlines()) <= 8
            and bool(CONTENTS_END.search(text)) and not ENDS_IN_DATE.search(text)
            and not SENTENCE.search(text))


def is_toc_stub(r: dict) -> bool:
    """A sommaire entry stored as an act: one source line, a title ending in
    its gazette page number ("... importations d'engrais 1526"). Real acts end
    in punctuation, and long titles escape the 400-char sommaire check."""
    ranges = r.get("source_line_ranges") or []
    return (r.get("kind") == "act" and len(ranges) == 1
            and ranges[0].get("start_line") == ranges[0].get("end_line")
            and bool(TOC_PAGE_END.search(r.get("text") or "")))


def strip_trailing_headings(text: str) -> str:
    """Drop the next section's headings ("## CHAPITRE II", "### Recrutement")
    that a chunk boundary left at the end of an article."""
    lines = text.rstrip().splitlines()
    while len(lines) > 1 and (not lines[-1].strip() or HEADING_ONLY.match(lines[-1])):
        lines.pop()
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source")
    parser.add_argument("output")
    parser.add_argument("--keep-distinct-articles", action="store_true",
                        help="Deduplicate articles only within the same parent and article label.")
    args = parser.parse_args()
    # dedupe scope: (source_path, text) — identical text in a *different* issue
    # is kept, because byte-identical source files exist in the corpus and
    # each issue must retain its own records.
    seen: set[int] = set()
    dropped = {"not-french": 0, "id-only/near-empty": 0, "ad-banner": 0, "exact-dup": 0}
    sommaire_flagged = 0
    trimmed = 0
    kept = 0
    with open(args.source, encoding="utf-8") as src, open(args.output, "x", encoding="utf-8") as out:
        for line in src:
            r = json.loads(line)
            if r.get("text_lang") != "fr":
                dropped["not-french"] += 1
                continue
            reason = drop_reason(r.get("text") or "")
            if reason:
                dropped[reason] += 1
                continue
            h = r.get("text") or ""
            scope = (r.get("source_path") or "", h)
            if args.keep_distinct_articles and r.get("kind") == "article":
                scope += (r.get("parent_id"), r.get("article_label"))
            key = hash(scope)
            if key in seen:
                dropped["exact-dup"] += 1
                continue
            seen.add(key)
            # ponytail: stripped here, not at the chunk boundary in segmentation.py,
            # so no full re-segmentation; move it there if segments are rebuilt.
            if r.get("kind") in ("article", "act"):
                stripped = strip_trailing_headings(h)
                if stripped != h.rstrip():
                    r["text"] = stripped
                    trimmed += 1
            if suspected_sommaire(h) or is_toc_stub(r) or is_contents_block(r):
                flags = r.get("review_flags") or []
                if "suspected_sommaire_entry" not in flags:
                    r["review_flags"] = [*flags, "suspected_sommaire_entry"]
                sommaire_flagged += 1
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
            kept += 1
    print(f"kept {kept:,}  dropped {sum(dropped.values()):,} {dropped}  sommaire_flagged {sommaire_flagged:,}  trailing_headings_trimmed {trimmed:,}")


if __name__ == "__main__":
    main()
