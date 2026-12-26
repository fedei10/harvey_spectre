"""Legal reference, article and date extraction for French and Arabic (D09, L02, J03).

Canonical forms let the auditor, the lexical retriever and the legal graph
agree on identity:

* instrument numbers become "YYYY-N" ("Loi n° 99-71" and
  "قانون عدد 71 لسنة 1999" are both "1999-71");
* instrument types become ASCII French slugs ("loi_organique", "decret", …);
* article labels become "1", "12 bis", ….
"""
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date

FR_MONTHS = {
    "janvier": 1, "février": 2, "fevrier": 2, "mars": 3, "avril": 4, "mai": 5,
    "juin": 6, "juillet": 7, "août": 8, "aout": 8, "septembre": 9,
    "octobre": 10, "novembre": 11, "décembre": 12, "decembre": 12,
}
# Tunisian (Maghreb) month names, with the Mashreq names as fallbacks.
AR_MONTHS = {
    "جانفي": 1, "فيفري": 2, "مارس": 3, "أفريل": 4, "افريل": 4, "ماي": 5,
    "جوان": 6, "جويلية": 7, "أوت": 8, "اوت": 8, "سبتمبر": 9, "أكتوبر": 10,
    "اكتوبر": 10, "نوفمبر": 11, "ديسمبر": 12,
    "يناير": 1, "فبراير": 2, "أبريل": 4, "مايو": 5, "يونيو": 6, "يوليو": 7,
    "أغسطس": 8,
}
AR_ORDINALS = {
    "الأول": "1", "الاول": "1", "الثاني": "2", "الثالث": "3", "الرابع": "4",
    "الخامس": "5", "السادس": "6", "السابع": "7", "الثامن": "8", "التاسع": "9",
    "العاشر": "10", "الوحيد": "unique",
}

FR_TYPES = [
    (r"loi\s+organique", "loi_organique"),
    (r"loi\s+constitutionnelle", "loi_constitutionnelle"),
    (r"d[ée]cret[\s-]+loi", "decret_loi"),
    (r"d[ée]cret\s+gouvernemental", "decret_gouvernemental"),
    (r"d[ée]cret\s+pr[ée]sidentiel", "decret_presidentiel"),
    (r"loi", "loi"),
    (r"d[ée]cret", "decret"),
    (r"arr[êe]t[ée]", "arrete"),
    (r"circulaire", "circulaire"),
    (r"ordonnance", "ordonnance"),
    (r"code", "code"),
]
AL = r"(?:ال)?"
AR_TYPES = [
    (rf"{AL}قانون\s+{AL}أساسي", "loi_organique"),
    (rf"{AL}مرسوم", "decret_loi"),
    (rf"{AL}أمر\s+{AL}حكومي", "decret_gouvernemental"),
    (rf"{AL}أمر\s+{AL}رئاسي", "decret_presidentiel"),
    (rf"{AL}قانون", "loi"),
    (rf"{AL}أمر", "decret"),
    (rf"{AL}قرار", "arrete"),
    (rf"{AL}منشور", "circulaire"),
]
_FR_TYPE = "|".join(f"(?:{p})" for p, _ in FR_TYPES)
_AR_TYPE = "|".join(f"(?:{p})" for p, _ in AR_TYPES)

FR_INSTRUMENT = re.compile(
    rf"\b(?P<type>{_FR_TYPE})\s+n\s*[°ºo]\.?\s*(?P<num>\d{{2,4}}\s*-\s*\d{{1,5}}|\d{{1,5}})"
    rf"(?:\s+du\s+(?P<date>\d{{1,2}}(?:er)?\s+\w+\s+\d{{4}}))?",
    re.IGNORECASE,
)
AR_INSTRUMENT = re.compile(
    rf"(?P<type>{_AR_TYPE})\s+عدد\s+(?P<num>\d{{1,5}})\s+لسنة\s+(?P<year>\d{{4}})"
    rf"(?:\s+مؤرخ\s+في\s+(?P<date>\S+\s+\S+\s+\d{{4}}))?"
)
FR_ARTICLE = re.compile(
    r"\b(?:art(?:icle)?s?\.?)\s*(?P<label>premier|1er|unique|\d{1,4}(?:\s*[-‐‑–]\s*\d{1,3}(?!\d))?)"
    r"(?:\s*(?P<suffix>bis|ter|quater|quinquies|sexies)\b)?",
    re.IGNORECASE,
)
AR_ARTICLE = re.compile(
    r"الفصل\s+(?P<label>\d{1,4}|" + "|".join(AR_ORDINALS) + r")"
    r"(?:\s+(?P<suffix>مكرر|ثالثا))?"
)
FR_DATE = re.compile(r"\b(?P<day>\d{1,2})(?:er)?\s+(?P<month>[a-zéû]+)\s+(?P<year>1[89]\d\d|20\d\d)\b", re.IGNORECASE)
AR_DATE = re.compile(r"(?P<day>\d{1,2})\s+(?P<month>[؀-ۿ]+)\s+(?P<year>1[89]\d\d|20\d\d)")
FR_JORT = re.compile(
    r"(?:J\.?\s?O\.?\s?R\.?\s?T\.?|Journal\s+officiel(?:\s+de\s+la\s+R[ée]publique\s+tunisienne)?)"
    r"\s+n\s*[°ºo]\.?\s*(?P<num>\d{1,4})",
    re.IGNORECASE,
)
AR_JORT = re.compile(r"الرائد\s+الرسمي(?:\s+للجمهورية\s+التونسية)?\s+عدد\s+(?P<num>\d{1,4})")


@dataclass(frozen=True)
class InstrumentReference:
    type: str          # canonical slug, e.g. "loi_organique"
    number: str        # "YYYY-N" when the year is known, else the bare number
    date: date | None
    raw: str
    start: int = field(default=-1, compare=False)  # offset in the searched text


@dataclass(frozen=True)
class ArticleReference:
    label: str         # "1", "12 bis"
    raw: str


def _canonical_type(raw: str, table) -> str:
    raw = " ".join(raw.split())
    for pattern, slug in table:
        if re.fullmatch(pattern, raw, re.IGNORECASE):
            return slug
    return raw.casefold()


def canonical_number(number: str, year: int | None = None) -> str:
    """'99-71' -> '1999-71'; '2016-71' -> '2016-71'; ('71', 1999) -> '1999-71'."""
    number = re.sub(r"\s+", "", number)
    if "-" in number:
        head, tail = number.split("-", 1)
        if len(head) == 2:
            # Tunisian numbering used two-digit years until 1999.
            head = "19" + head
        return f"{int(head)}-{int(tail)}"
    if year:
        return f"{year}-{int(number)}"
    return str(int(number))


def parse_date(text: str) -> date | None:
    for pattern, months in ((FR_DATE, FR_MONTHS), (AR_DATE, AR_MONTHS)):
        match = pattern.search(text)
        if not match:
            continue
        month = months.get(match["month"].casefold())
        if month is None:
            continue
        try:
            return date(int(match["year"]), month, int(match["day"]))
        except ValueError:
            return None
    return None


def find_dates(text: str) -> list[date]:
    found = []
    for pattern, months in ((FR_DATE, FR_MONTHS), (AR_DATE, AR_MONTHS)):
        for match in pattern.finditer(text):
            month = months.get(match["month"].casefold())
            if month is None:
                continue
            try:
                found.append(date(int(match["year"]), month, int(match["day"])))
            except ValueError:
                continue
    return found


def find_instruments(text: str) -> list[InstrumentReference]:
    text = unicodedata.normalize("NFC", text)
    found: list[InstrumentReference] = []
    for match in FR_INSTRUMENT.finditer(text):
        when = parse_date(match["date"]) if match["date"] else None
        found.append(InstrumentReference(
            type=_canonical_type(match["type"], FR_TYPES),
            number=canonical_number(match["num"], when.year if when and "-" not in match["num"] else None),
            date=when,
            raw=match.group(0),
            start=match.start(),
        ))
    for match in AR_INSTRUMENT.finditer(text):
        found.append(InstrumentReference(
            type=_canonical_type(match["type"], AR_TYPES),
            number=canonical_number(match["num"], int(match["year"])),
            date=parse_date(match["date"]) if match["date"] else None,
            raw=match.group(0),
            start=match.start(),
        ))
    return sorted(found, key=lambda r: r.start)


def canonical_article(label: str, suffix: str | None = None) -> str:
    label = re.sub(r"(?<=\d)\s*[-‐‑–]\s*(?=\d)", "-", label.strip().casefold())
    if label in ("premier", "1er"):
        label = "1"
    label = AR_ORDINALS.get(label, label)
    if suffix:
        suffix = {"مكرر": "bis", "ثالثا": "ter"}.get(suffix, suffix.casefold())
        return f"{label} {suffix}"
    return label


def find_articles(text: str) -> list[ArticleReference]:
    found = [
        ArticleReference(canonical_article(m["label"], m["suffix"]), m.group(0))
        for m in FR_ARTICLE.finditer(text)
    ]
    found += [
        ArticleReference(canonical_article(m["label"], m["suffix"]), m.group(0))
        for m in AR_ARTICLE.finditer(text)
    ]
    return found


def find_jort_numbers(text: str) -> list[str]:
    return [str(int(m["num"])) for p in (FR_JORT, AR_JORT) for m in p.finditer(text)]
