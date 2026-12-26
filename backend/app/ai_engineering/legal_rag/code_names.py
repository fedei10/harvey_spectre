"""Find "article N of code X" when the user names a code, not a law number.

Codes are indexed under titles such as "CODE DE COMMERCE (Suite et fin)" or
"Annexe — Loi n° 2000-93 …, portant promulgation du code des sociétés
commerciales". The gazette never republishes a code after amending it, so the
code's own article may be outdated: `later_versions` finds the laws that
rewrote it, and callers must show both.
"""
import re
import unicodedata
from typing import Any

# Name as written in titles -> other ways users write it. Accents are folded.
# ponytail: hand-kept list of codes present in the index; add a line per new code.
CODES: dict[str, tuple[str, ...]] = {
    "code des societes commerciales": ("code des societes", "csc"),
    "code de commerce maritime": (),
    "code de commerce": ("code du commerce",),
    "code penal": (),
    "code du statut personnel": ("code de statut personnel", "csp"),
    "code des obligations et des contrats": ("code des obligations",),
    "code du travail maritime": (),
    "code du travail": ("code de travail",),
    "code des droits reels": (),
    "code de procedure penale": (),
    "code de procedure civile": ("code de procedure civile et commerciale", "cpcc"),
    "code du pecheur": (),
    "code des douanes": (),
    "code de la route": (),
    "code de la comptabilite publique": (),
    "code des assurances": (),
    "code de l'arbitrage": (),
    "code de droit international prive": (),
    "code des hydrocarbures": (),
    "code des telecommunications": (),
    "code des droits et procedures fiscaux": ("cdpf",),
    "code de la fiscalite locale": (),
    "code de la taxe sur la valeur ajoutee": ("code de la tva",),
    "code des droits d'enregistrement et de timbre": (),
    "code de l'impot sur le revenu des personnes physiques": ("code de l'irpp", "code irpp"),
    "code de l'amenagement du territoire et de l'urbanisme": (),
    "code des organismes de placement collectif": (),
    "code forestier": (),
    "code des eaux": (),
}
# "la constitution d'une société" is not the Constitution.
CONSTITUTION = re.compile(
    r"\bconstitution\s+(?:de\s+la\s+republique|(?:de\s+la\s+)?tunisie(?:nne)?\b|(?:de\s+|du\s+)?(?:\d+\s+\w+\s+)?(?:19|20)\d\d)"
    r"|\bla\s+constitution\b(?!\s+(?:d|initiale))|^\s*constitution\s*$")
_NAMES = sorted(((alias, name) for name, aliases in CODES.items() for alias in (name, *aliases)),
                key=lambda pair: -len(pair[0]))
# Texts about a code that are not the code itself.
_ABOUT = ("modifiant", "completant", "modification", "fixant", "relatif", "relative")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.casefold().replace("’", "'"))
    return re.sub(r"\s+", " ", "".join(c for c in text if not unicodedata.combining(c)))


def find_codes(text: str) -> tuple[str, ...]:
    """Codes named in `text`; the longest name wins ("code de commerce maritime")."""
    text, found = _fold(text), []
    for alias, name in _NAMES:
        text, count = re.subn(rf"(?<!\w){re.escape(alias)}(?!\w)", " ", text)
        if count and name not in found:
            found.append(name)
    if CONSTITUTION.search(text):
        found.append("constitution")
    return tuple(found)


def _phrase(field: str, value: str) -> dict[str, Any]:
    return {"match_phrase": {f"{field}.phrase": value}}


def own_article(code: str, labels: list[str], years: tuple[int, ...] = ()) -> dict[str, Any]:
    """The article as printed in the code itself."""
    article = {"terms": {"article_number": labels}}
    if code == "constitution":
        # Only the 2022 text is indexed: "constitution de 2014" must not return it.
        year = [{"terms": {"publication_year": list(years)}}] if years else []
        return {"bool": {"filter": [
            article, *year, {"prefix": {"title.raw": {"value": "constitution de la", "case_insensitive": True}}},
        ]}}
    longer = [other for other in CODES if other != code and other.startswith(code)]
    return {"bool": {
        "filter": [article, _phrase("title", code)],
        "should": [
            {"prefix": {"title.raw": {"value": "code", "case_insensitive": True}}},
            *(_phrase("title", f"{verb} {link} {code}".replace("  ", " "))
              for verb, link in (("promulgation", "du"), ("approbation", "du"), ("portant", ""))),
        ],
        "minimum_should_match": 1,
        "must_not": [_phrase("title", word) for word in (*_ABOUT, *longer)],
    }}


def later_versions(code: str, labels: list[str]) -> list[dict[str, Any]]:
    """Laws that restate the article: "Article 92 (nouveau)". Decrees and orders
    cannot change a code; the 2022 Constitution has no amendment indexed."""
    if code == "constitution":
        return []
    # A statute amending maritime law may mention civil procedure elsewhere.
    # Match the title's target before accepting a mere cross-reference in the body.
    foreign_titles = [_phrase("title", other) for other in CODES
                      if other != code and not code.startswith(other)]
    return [{"bool": {"must_not": [{"bool": {
        "should": foreign_titles, "minimum_should_match": 1,
        "must_not": [_phrase("title", code)],
    }}, *[_phrase("title", other) for other in CODES if other.startswith(code + " ")]], "filter": [
        {"bool": {"should": [_phrase("title", code), _phrase("content", code)], "minimum_should_match": 1}},
        {"bool": {"should": [{"prefix": {"title.raw": {"value": start, "case_insensitive": True}}}
                             for start in ("loi", "décret-loi", "annexe — loi", "annexe — décret-loi")],
                  "minimum_should_match": 1}},
        {"bool": {"should": [_phrase("content", f"{word} {label} nouveau") for word in ("article", "art")
                             for label in dict.fromkeys(x.casefold() for x in labels)],
                  "minimum_should_match": 1}},
    ]}}]
