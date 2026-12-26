"""Which articles of a code were replaced, amended or repealed, by which law, and when.

`legal_graph` follows instruments cited by number. Codes are cited by name
("l'article 92 du code des sociétés commerciales"), often by lists and ranges
("les articles 14 à 188"), so they are read here. Every change keeps the
sentence it was read from: this is a list for a jurist to check, not a
consolidated code.
"""
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date

from app.ai_engineering.legal_rag.corpus.references import find_dates
from app.schemas.legal_segment import LegalSegment

CODES = {
    "societes_commerciales": r"code\s+des\s+soci[ée]t[ée]s\s+commerciales",
    "commerce": r"code\s+de\s+commerce(?!\s+(?:maritime|ext[ée]rieur))",
    "travail": r"code\s+du\s+travail(?!\s+maritime)",
}
# Only these rank high enough to change a code; anything else is reported for review.
LEGISLATIVE = {"loi", "loi organique", "decret-loi"}

# With the gazette's own spellings: "411 quarter", "410 sextiés".
_SUFFIX = (r"(?:\s*(?:bis|ter|quar?ter|quinquies|quinter|sext?i[eé]s|sexis|septi[eè]s|octi[eè]s|noni[eè]s|deci[eè]s)\b"
           r"(?:\s+(?:bis|ter|quar?ter)\b)?)?")
_NUMBER = rf"(?:premier|1er|\d{{1,3}}(?:\s*-\s*\d{{1,2}}(?!\d))?{_SUFFIX})"
_LIST = rf"{_NUMBER}(?:\s*(?:,\s*(?:et\s+)?|et\s+|à\s+|au\s+){_NUMBER})*"
MENTION = re.compile(rf"\barticles?\s+(?P<list>{_LIST})(?P<open>\s+et\s+suivants)?", re.I)
PARTIAL = re.compile(
    r"\b(?:alin[ée]as?|paragraphes?|sous-paragraphes?|num[ée]ros?|points?|tirets?|phrases?|expressions?"
    r"|mots?|termes?|intitul[ée]s?|fin|d[ée]but)\b", re.I)
REPEAL = re.compile(r"\babrog", re.I)
REPLACE = re.compile(r"\bremplac", re.I)
AMEND = re.compile(r"\b(?:modifi[ée]|compl[ée]t[ée])", re.I)
ADD = re.compile(r"\b(?:ajout[ée]|ins[ée]r[ée])", re.I)
SUSPEND = re.compile(r"\bsuspendu", re.I)
OTHER_TEXT = re.compile(r"\b(?:de\s+la\s+loi|du\s+d[ée]cret|de\s+l['’]arr[êe]t[ée]|du\s+(?:pr[ée]sent\s+)?code|de\s+la\s+pr[ée]sente)\b", re.I)
# "complétées par les articles 414 et 418", "mentionné à l'article 234 bis".
INDIRECT = re.compile(r"(?:\b(?:par|selon|aux?|à|dans|suivant)\s+)(?:(?:les?\s+|l['’]\s*)?(?:dispositions\s+(?:des?|de\s+l['’])\s*)?)$", re.I)
# The code is named here as background: "loi n° 2001-117 complétant le code …", "tel que modifié par".
BACKGROUND = re.compile(r"\b(?:vu\s|conform[ée]ment|pr[ée]vue?s?\s+(?:à|par)|vis[ée]e?s?\s+à|au\s+sens|en\s+application|sous\s+r[ée]serve)", re.I)


# The amending law's own heading: "ARTICLE PREMIER. — L'article 236 du Code …".
OWN_HEADING = re.compile(rf"^\W*art(?:icle|\.)?\s*{_NUMBER}\s*(?:\(\d+\))?[\s.:*–—-]*", re.I)
DIVISION = re.compile(r"\b(?:livre|titre|chapitre|section)\b", re.I)


@dataclass(frozen=True)
class Change:
    code: str
    article: str
    kind: str               # repealed | replaced | amended | added | suspended
    law: str
    when: date | None
    evidence: str           # chunk id
    sentence: str
    certain: bool = True
    note: str = ""


@dataclass
class ArticleStatus:
    code: str
    article: str
    status: str = "unknown"
    changes: list[Change] = field(default_factory=list)


def canonical(label: str) -> str:
    label = re.sub(r"\s+", " ", label.strip().casefold())
    label = re.sub(r"\s*-\s*", "-", label)
    label = re.sub(r"^(\d+)(?=[a-z])", r"\1 ", label)
    label = label.replace("quarter", "quater").replace("sextiés", "sexies").replace("sexties", "sexies").replace("sexis", "sexies")
    return "1" if label in ("premier", "1er", "1 er") else label


def expand(listing: str) -> list[str]:
    """"14, 22 à 24 et 94-2" → 14, 22, 23, 24, 94-2."""
    found: list[str] = []
    previous_range = False
    for match in re.finditer(rf"(?P<n>{_NUMBER})|(?P<range>\bà\b|\bau\b)", listing, re.I):
        if match["range"]:
            previous_range = True
            continue
        label = canonical(match["n"])
        if previous_range and found and found[-1].isdigit() and label.split()[0].isdigit():
            found += [str(n) for n in range(int(found[-1]) + 1, int(label.split()[0]))]
        elif previous_range and found and "-" in found[-1] and "-" in label:
            base, start = found[-1].split("-", 1)
            other, end = label.split("-", 1)
            if base == other and start.isdigit() and end.isdigit():
                found.extend(f"{base}-{n}" for n in range(int(start) + 1, int(end)))
        previous_range = False
        found.append(label)
    return found


def sentences(text: str) -> list[str]:
    """Sentences; a list keeps its opening words ("Sont abrogés : - Les articles …")."""
    text = " ".join(re.sub(r"\(\s*nouve(?:au|lle|aux)\s*\)", "", text.replace("**", "")).split())
    text = re.sub(r"\s+([,.;])", r"\1", text)
    # The replacement text after "comme suit :" is the new law, not an instruction.
    parts = re.split(r"(?<=[;:])\s+(?=[-–•])|(?<=[.;])\s+(?=[A-ZÀ-Ý«\"“(\-–])|(?<=:)\s+|\s+(?=\d{1,2}\)\s)"
                     r"|\s+(?=et\s+(?:il\s+est|est|sont)\s+(?:ajout|ins[ée]r|abrog))", text)
    result, lead = [], ""
    for part in parts:
        if re.match(r"[-–•]", part) and lead:
            result.append(f"{lead} {part}")
            continue
        result.append(part)
        lead = part if part.endswith(":") else ""
    return result


def _kind(sentence: str, whole: bool) -> str | None:
    if SUSPEND.search(sentence):
        return "suspended"
    if REPEAL.search(sentence):
        if REPLACE.search(sentence):
            return "replaced" if whole else "amended"
        return "repealed" if whole else "amended"
    if ADD.search(sentence) or AMEND.search(sentence) or REPLACE.search(sentence):
        return "amended"
    return None


def read_changes(segment: LegalSegment, full_text: str | None = None, act_text: str | None = None) -> list[Change]:
    """Changes to a code stated by one article of a law. `full_text` joins all its parts;
    `act_text` is the whole law, where "Article 14 (nouveau)" may stand as a record of its own."""
    text = OWN_HEADING.sub("", full_text or segment.text, count=1)
    law = segment.title or segment.parent_id
    dates = find_dates((segment.title or "")[:200])
    when = dates[0] if dates else None
    legislative = (segment.instrument_type or "") in LEGISLATIVE
    new_text = {canonical(m[1]) for m in re.finditer(
        rf"\bart(?:icle)?\.?\s*({_NUMBER})\s*[.:–—-]*\s*\(\s*nouveau", act_text or text, re.I)}
    changes: dict[tuple[str, str], Change] = {}

    def add(code: str, article: str, kind: str, sentence: str, certain: bool, note: str) -> None:
        if not legislative:
            certain, note = False, note or "texte de rang inférieur ou non identifié"
        order = ("amended", "suspended", "added", "replaced", "repealed")
        known = changes.get((code, article))
        if known is None or order.index(kind) > order.index(known.kind):
            changes[code, article] = Change(code, article, kind, law, when, segment.id, sentence[:400], certain, note)

    last_code = None
    for sentence in sentences(text):
        if sentence.startswith(("«", '"', "“")):
            continue
        if last_code:  # "sont ajoutés audit Code les articles …"
            sentence = re.sub(r"\b(au|du)dit\s+code\b", rf"\1 {last_code}", sentence, flags=re.I)
            sentence = re.sub(r"\bà ce code\b", f"au {last_code}", sentence, flags=re.I)
        if named := re.search("|".join(CODES.values()), sentence, re.I):
            last_code = named[0]
        for code, name in CODES.items():
            for named in re.finditer(name, sentence, re.I):
                before = sentence[: named.start()]
                previous = max((m.end() for other in CODES.values() for m in re.finditer(other, before, re.I)), default=0)
                scope = before[previous:]
                after = sentence[named.end():]
                # "Est ajouté au code … un article 13 ter", "un article 234 ter au code …"
                into = re.search(r"\b(?:au|dans\s+le)\s+$", before, re.I)
                division = re.search(r"\b(?:livre|titre|chapitre|section)\b[^,;]{0,40}\bdu\s+$", before, re.I)
                if ADD.search(sentence) and (into or division):
                    tail = re.split(r"\b(?:promulgu|apr[èe]s)", after)[0][:1500]
                    for source in (scope, tail) if into else (tail,):
                        end = 0
                        for mention in MENTION.finditer(source):
                            partial = PARTIAL.search(re.split(r"\bainsi\s+qu", source[end: mention.start()])[-1])
                            end = mention.end()
                            if source is scope and OTHER_TEXT.search(scope[mention.end():]):
                                continue
                            for article in expand(mention["list"]):
                                add(code, article, "amended" if partial else "added", sentence, True, "")
                    continue
                # "Sont abrogés les articles du code du travail ci-après : 6, 7 …"
                if REPEAL.search(sentence) and re.search(r"\barticles\s+du\s+$", before, re.I):
                    listed = re.search(rf"{re.escape(after[-30:])}\W*(?:(?:les\s+)?articles?\s+)?({_LIST})", " ".join(text.split()), re.I)
                    for article in expand(listed[1]) if listed else []:
                        add(code, article, "repealed", sentence, True, "")
                    continue
                if not re.search(r"\bdu\s+(?:m[êe]me\s+|pr[ée]sent\s+)?$", before, re.I):
                    continue
                mentions = list(MENTION.finditer(scope))
                for index, mention in enumerate(mentions):
                    if OTHER_TEXT.search(scope[mention.end():]):
                        continue  # these articles belong to another text
                    clause = scope[mentions[index - 1].end() if index else 0: mention.start()]
                    whole = not PARTIAL.search(clause)
                    kind = _kind(sentence, whole)
                    if kind is None:
                        continue
                    adding = ADD.search(sentence) and not REPEAL.search(sentence)
                    certain, note = True, ""
                    if not adding and INDIRECT.search(clause) or BACKGROUND.search(clause) or BACKGROUND.search(sentence[:40]):
                        certain, note = False, "le code est peut-être seulement cité"
                    elif re.search(r"contraires?", sentence, re.I) and not re.search(r"notamment", before, re.I):
                        certain, note = False, "abrogation des seules dispositions contraires"
                    elif mention["open"]:
                        certain, note = False, "« et suivants » : étendue inconnue"
                    for article in expand(mention["list"]):
                        if adding and whole and re.search(r"\b(?:un|deux|trois)\s+$", clause, re.I):
                            add(code, article, "added", sentence, certain, note)
                            continue
                        final = "replaced" if kind == "amended" and whole and not adding and article in new_text else kind
                        add(code, article, final, sentence, certain, note)
    return list(changes.values())


def unread_change(segment: LegalSegment, full_text: str | None = None) -> str | None:
    """The sentence that changes a code without naming articles (a whole title, an expression
    used throughout): only a person can tell which articles it reaches."""
    if (segment.instrument_type or "") not in LEGISLATIVE:
        return None
    for sentence in sentences(OWN_HEADING.sub("", full_text or segment.text, count=1)):
        for name in CODES.values():
            for named in re.finditer(name, sentence, re.I):
                near = sentence[max(0, named.start() - 160): named.end() + 160]
                if (REPEAL.search(near) or REPLACE.search(near) or ADD.search(near)) and (
                        DIVISION.search(near) or re.search(r"\b(?:expressions?|termes?|d[ée]nomination)\b", near, re.I)):
                    return sentence[:400]
    return None


def article_status(code: str, articles: Iterable[str], changes: Iterable[Change]) -> dict[str, ArticleStatus]:
    """The last whole-article change decides; a later amendment does not undo a replacement."""
    table = {article: ArticleStatus(code, article) for article in map(canonical, articles)}
    for change in sorted((c for c in changes if c.code == code), key=lambda c: c.when or date.min):
        entry = table.setdefault(change.article, ArticleStatus(code, change.article, "unknown"))
        entry.changes.append(change)
        if not change.certain or change.kind == "suspended":  # a suspension ends; it is listed, not a final state
            continue
        if change.kind == "amended" and entry.status in ("replaced", "added"):
            continue
        entry.status = change.kind
    return table
