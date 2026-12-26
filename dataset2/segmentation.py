#!/usr/bin/env python3
"""Segment dataset2 Markdown into UTF-8 JSONL with source provenance."""

import argparse
import json
import re
import sys
import tempfile
import textwrap
import time
import unicodedata
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import timedelta
from itertools import groupby
from pathlib import Path

try:
    from rapidfuzz.distance import Levenshtein
except ImportError:
    Levenshtein = None


CORPORA = {
    ("journal-officiel", "fr"), ("journal-officiel", "ar"),
    ("annonces-legales", "fr"), ("annonces-legales", "ar"),
    ("tribunal-immobilier", "ar"),
}
PAGE = re.compile(r"\s*<!--\s*page\s*:\s*(\d+)\s*-->\s*")
DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹یک", "01234567890123456789يك")
OCR = {"المحت وى": "المحتوى", "ع دد": "عدد", "مقت ضى": "مقتضى",
       "الأوام ر": "الأوامر", "الق رارات": "القرارات"}
TOC_ENTRY = re.compile(r"(?:\.{2,}|…+)\s*\d+\s*$")
TOC_LIST_ENTRY = re.compile(r"^\s*[-*]\s+.{3,120}\s+[0-9٠-٩۰-۹]+\s*$")
CONTENTS_HEADINGS = ("sommaire", "المحتوى")
NUMBERED_APPOINTMENT = re.compile(r"^(?:بمقتضى (?:أمر|قرار) عدد|par (?:decret|arrete) n[°ºo])\s*\d")
ISSUE = r"(?:page\s+\d+|(?:صفحة\s*\d+|\d+\s*صفحة)|n[°ºo]\s*\d+(?:\s*[-–]\s*\d+)?|عدد\s*\d+)"
PAGE_NUMBER = re.compile(ISSUE)
PRINTED_PAGE = re.compile(r"page\s+\d+|صفحة\s*\d+|\d+\s*صفحة")
MASTHEAD = re.compile(
    r"^(?:(?:" + ISSUE + r")[\s|,—:–-]+)?"
    r"(?:journal officiel de la republique tunisienne|الرائد\s*الرسمي\s*للجمهورية\s*التونسية)"
    r"(?=$|\s*[|,—–:-]|\s+(?:صفحة|عدد|page|\d))"
)
MONTH = re.compile(
    r"\b(?:janvier|fevrier|mars|avril|mai|juin|juillet|aout|septembre|octobre|novembre|decembre|"
    r"جانفي|فيفري|مارس|افريل|أفريل|ماي|جوان|جويلية|أوت|اوت|سبتمبر|أكتوبر|اكتوبر|نوفمبر|ديسمبر)\b"
)
FOOTER = re.compile(
    r"^(?:pour la legalisation de la signature\s*:?.*president de la municipalite|"
    r"certifie conforme\s*:.*(?:i\.?\s*o\.?\s*r?\.?\s*t\.?|imprimerie officielle)|"
    r"نسخة\s*مطابقة\s*:.*(?:رئيس|متصرف).*المطبعة الرسمية|"
    r"نسخة\s*مطابقة\s*:\s*الرئيس المدير العام للمطبعة الرسمية(?: للجمهورية التونسية)?"
    r"\s*\|\s*ر\s*د\s*م\s*د\s*0330[- .]?7913"
    r"(?:\s*\|\s*تعريف الإمضاء\s*:\s*رئيس البلدية)?|"
    r"issn\s*[.:]?\s*0330\s*[.\-]?\s*(?:7921|9258)|"
    r"(?:ر\s*د\s*م\s*د)\s*[:.]?\s*\d[\d .-]+)\s*[.|]*$"
)
PUBLISHER_FOOTER = re.compile(
    r"(?:(?:footer(?: \(repeated\))?|تذييل)\s*:\**\s*)?"
    r"نسخة مطابقة\s*:\s*الرئيس المدير العام للمطبعة الرسمية للجمهورية التونسية"
    r"\s*\|\s*ر د م د 03307913\s*\|\s*تعريف الإمضاء\s*:\s*رئيس\s+(\S+)(?:\s+\d{5})?"
)
DEPOSIT = re.compile(
    r'^["«* ]*(?:ce numero du journal officiel .* a ete depose au siege du gouvernorat|'
    r'تم إيداع هذا العدد من الرائد الرسمي للجمهورية التونسية بمقر ولاية)'
)
AD_SIGNAL = re.compile(r"الاشتراك|الحساب الجاري|تحويل بريدي|اسعار الاشتراك|ثمن العدد|"
                       r"abonnements?|compte courant postal|prix du numero")
SUBSCRIPTION_HEADING = re.compile(r"ال[اإ]شتراك بالرائد الرسمي|abonnement au journal officiel"
                                  r"(?: de la republique tunisienne)?")
PUBLICATION_AD = re.compile(r"منشورات المطبعة الرسمية|ردمك|isbn|^الثمن\s*:")
SECTION = re.compile(
    r"^(?:lois(?: et reglements)?|decrets et arretes|partie officielle|"
    r"القوانين|الأوامر والقرارات|المراسيم|المرسوم)$"
)
ISSUER = re.compile(
    r"^(?:ministere (?:d['’]|de\b|des\b|du\b)|presidence\b|secretariat d['’]etat\b|"
    r"وزارة\s|رئاسة\s|مجلس نواب الشعب$|مجلس النواب$)"
)
ACT = re.compile(
    r"^(?P<kind>loi(?: organique)?(?=\s+n[°ºo])|"
    r"decret(?:-loi| presidentiel| gouvernemental)?(?=\s+(?:n[°ºo]|du\b))|"
    r"arrete(?: conjoint)?(?=\s+(?:du|de|des)\b)|"
    r"nomination|decision(?=\s+(?:n[°ºo]|du|de)\b)|proclamation|"
    r"قانون(?: أساسي)?(?=\s+عدد)|أمر(?: رئاسي| حكومي)?(?=\s+عدد)|"
    r"مرسوم|قرار|مقرر|تسمية|إسناد|إصلاح خط[أإ])(?=\s|$)"
)
# "Par décret n° 2016-1283 du 21 novembre 2016." opens an appointment or individual act.
PAR_ACT = re.compile(
    r"^par (?P<kind>decret(?:-loi| presidentiel| gouvernemental)?|arrete(?: conjoint)?|decision)"
    r"\s+(?:n[°ºo]\s*\d|du\b|de\b|des\b|d['’])"
    r".{0,220}?\b(?:19|20)\d{2}(?!\s*-\s*\d)(?:\s*\([^)]{1,40}\))?"
)
CIRCULAR = re.compile(r"^(?P<kind>circulaire)\s+(?:aux\b|n[°ºo]|du\b|de la banque\b)")
# "Lois N° 70-21 du …" and OCR readings of "Décret-loi N°": "Décret-lui", "Décret-101", "Décret-1-1".
PLURAL_LAW = re.compile(r"^(?P<kind>loi)s\s+n[°ºo]\s*\d+\s*-\s*\d+\s+du\b")
DAMAGED_DECREE_LAW = re.compile(r"^decret-(?!loi\b)[^\s]{1,4}\s+n[°ºo]\s*\d+\s*-\s*\d+\s+du\b")
# "Loi d'orientation n° 2002-80 du …", "Loi organique 2013-53 du …" (no "n°").
LAW_VARIANT = re.compile(
    r"^(?P<kind>loi(?: organique)?)\s+(?:(?:d['’]orientation|constitutionnelle|cadre|de finances)\s+)?"
    r"(?:n[°ºo]\s*)?(?P<number>\d{2,4}\s*-\s*\d+)\s+du\b"
)
# "- décret du 18 février 1954 …;": an item of a list of texts, not the opening of an act.
LIST_ITEM = re.compile(r"[-–—•]\s*[a-zà-ÿ]")
# Headings of texts printed without the act that adopts them, or continued from another issue.
TEXT_HEADING = re.compile(
    r"^(?:code|convention|reglement|statuts?|constitution(?! d)|cahier des|accord|protocole|traite|charte|avenant)\b")
TEXT_DIVISION = re.compile(
    r"^(?:livre|titre|chapitre|section|sous-section|partie|(?:premiere|deuxieme) partie|preambule|"
    r"dispositions|entre\b|article|art\.|[ivx]+\s*[-.])")
# A contents entry: words, then a bare page number ("AVIS de bornage 557").
CONTENTS_PAGE = re.compile(r"(?:[^\W\d]{2,}|[.)»])\s+\d{1,4}$")
AVIS = re.compile(r"^(?P<kind>avis)(?=$|\s+(?:n[°ºo]|de\b|d['’]|aux?\b))")
AVIS_SECTION = re.compile(r"^avis et communications$")
BARE_HEADING = re.compile(r"^(?:nominations?|avis)$")
BANK_ISSUER = re.compile(r"^banque centrale de tunisie$")
# The act announces an attached text, so articles after its signature are its annex.
ANNOUNCES_ANNEX = re.compile(
    r"\bapprob|\bapprouv|\bagrement|\bagree|\bratifi|\bpromulgation|\bpublication d|\bportant code|"
    r"\bconvention|\bavenant|\baccord\b|\bcahier des|\bannex|\bci-joint|\bjointe? au present"
)
# A numbered subarticle needs a heading delimiter. In "Art. 2 - 4 jours"
# the dash instead separates the heading from the sentence.
COMPOUND = re.compile(
    r"^(?:article|art\.)\s*(\d{1,4})\s*[-‐‑–]\s*(\d{1,3})"
    r"(?=\s*(?:$|[.:*_(–—-]|(?:premier|dernier|\d+e)\s+alin[eé]a\b))"
)
ARTICLE = re.compile(
    r"^(?:(?:article|art\.)\s*(?P<fr>premier|unique|1er|\d+(?:\s+(?:bis|ter|quater))?)|"
    r"الفصل\s*(?P<ar>الأول|الاول|الوحيد|\d+)|(?P<rev>\d+)\s*الفصل)"
    r"(?!\w)"
)
SIGNATURE = re.compile(r"^(?:tunis,\s*le|تونس\s+في)\s+\d")
FORMULA = re.compile(r"^(?:arrete|decrete|promulgue|prend le decret|قررت?|يقرر|يصدر|يتخذ|ينص|يأمر)"
                     r"(?:[^\n]{0,90})[:：.]$")
PREAMBLE = re.compile(r"^(?:vu\s|sur le rapport\b|بعد الاطلاع|وعلى\s)")
REPLACEMENT = re.compile(r"remplace(?:s|es)? par les dispositions|redige comme suit|"
                         r"dispositions suivantes\s*:|يعوض|تعوض|على النحو التالي|كما يلي\s*:")
NEW = re.compile(r"^\s*\(\s*(?:nouveau|nouvelle|جديدة?)\s*\)")
REPLACEMENT_PARAGRAPH = re.compile(
    r"^[-–—:.\s*_]*(?:الفقرة|alinea)\b[^(:]{0,55}\(\s*(?:nouveau|nouvelle|جديدة?)\s*\)"
)
SUBHEADING = re.compile(r"^(?:titre|chapitre|section|sous-section|الباب|العنوان|القسم|الفرع)\b")
TRACK = re.compile(r"(?<![a-z0-9])((?:19\d{2}|20\d{2})(?:[a-z]\d{4,5}|\d{6})[a-z]{4}\d)\s*[.\-–—|]*$")
NOTICE = re.compile(
    r"^(?:avis (?:de|aux)\b|vente(?: d['’]un .{1,50})? aux encheres|constitution d['’]une societe|"
    r"bilan de\b|rectificatif\b|بيع (?:عقار )?بالمزاد|إعلان (?:بيع|للدائنين|للعموم)|"
    r"تكوين شركة|موازنة\b|إصلاح خط[أإ])"
)
NOTICE_SECTION = re.compile(
    r"^(?:actes judiciaires|gestion de societes|fonds de commerce|constitution de societes|divers|"
    r"ventes aux encheres publiques|bilans et comptes financiers|إجراءات عدلية|إجراءات إدارية|"
    r"بيوعات بالمزاد العلني|تكوين شركات|موازنات وحسابات مالية|التصرف في شركات|أصول تجارية|مختلفات)$"
)
CLAIM_TERM = r"مطلب\s*تسجيل\s*عدد"
CLAIM_LOCALITY = (r"(?:المهدية|قبلي|قابس|(?:ب?سيدي )?بوزيد|صفاقس|القيروان|المنستير|سليانة|"
                  r"بنزرت|نابل|تونس|[أا]ريانة|الكاف|باجة|مدنين|توزر|سوسة|القصرين|"
                  r"جندوبة|قفصة|منوبة|بن عروس|تطاوين|زغوان)")
CLAIM = re.compile(rf"^(?:{CLAIM_TERM}\s*[:\-]?\s*(?P<number>\d+)"
                   rf"(?:\s+(?:ولاية\s+)?{CLAIM_LOCALITY})?"
                   rf"|(?P<before>\d+)\s*{CLAIM_TERM})[. :\-]*$")
CLAIM_BODY = re.compile(
    rf"^بمقتضى المطلب عدد[\s|]+(\d+)[\s|]+"
    rf"(?:(?:ولاية[\s|]+)?{CLAIM_LOCALITY}[\s|]+)?(?:المقدم|المودع)\b")
GLUED_CLAIM = re.compile(
    r"مطلب\s*تسجيل\s*عدد[\s|:.\-]*([0-9٠-٩۰-۹]+)"
    r"(?:[\s|]+(?:ولاية[\s|]+)?[ء-ي]+(?:[\s|]+[ء-ي]+){0,2})?[\s|.]*$"
)
CLAIM_SUFFIX = r"[ء-ي]+(?:[\s|]+[ء-ي]+){0,3}"
QUALIFIED_CLAIM = re.compile(rf"{CLAIM_TERM}[\s|:\-]*(\d+)\b[\s|]+({CLAIM_SUFFIX})[. :|\-]*")
QUALIFIED_CLAIM_BODY = re.compile(
    rf"^بمقتضى\s+المطلب\s+عدد[\s|:\-]*(\d+)\b[\s|]+({CLAIM_SUFFIX})"
    r"[\s|]+(?:المقدم|المودع)\b"
)
TRIB_SECTION = re.compile(
    r"^(?:مطالب\s*تسجيل|إعلانات\s*تحديد|[إا]نتهاء\s*التحديد\s*المؤقت|"
    r"التسجيل\s*الإجباري|إصلاح\s*خط[أإ]|إعلانات\s*أخرى)[.:]?$"
)
GOVERNORATE = re.compile(r"^ولاية\s+[\u0621-\u064a]+(?:\s+[\u0621-\u064a]+){0,4}$")
TRIB_START = re.compile(r"^(?:بمقتضى|عملا ب|بناء على|بموجب|تصحيح|يصلح|عوض)\b|^\d+\s*[-–]")
CLOSER = re.compile(
    r"(?:فإن|فان)[\s|]+(?:الاعتراضات|الإعتراضات)[\s|]+تقدم[\s|]+"
    r"للمحكمة[\s|]+العقارية[\s|]+مصحوبة[\s|]+بالمؤيدات"
)


@dataclass(frozen=True)
class Line:
    page: int | None
    number: int
    text: str
    key: str
    blank_before: bool


def matching_text(text):
    text = unicodedata.normalize("NFKC", text).translate(DIGITS)
    text = re.sub(r"[\u0640\u064b-\u065f\u0670\u200e\u200f\u202a-\u202e]", "", text)
    for broken, repaired in OCR.items():
        text = text.replace(broken, repaired)
    # Fold Latin accents independently, preserving Arabic hamzas.
    text = re.sub(r"[À-ž]", lambda m: unicodedata.normalize("NFD", m[0])[0], text)
    text = re.sub(r"^\s*(?:#{1,6}\s*|[-*]+\s+)", "", text)
    text = " ".join(text.strip("*_ |").casefold().split())
    # "Décret- loi n° 2011-1", "Décret-loi cadre n° 2011-120", "Loi-organique n° 2005-52".
    text = re.sub(r"^((?:par )?decret)\s*-\s*loi\b(?: cadre(?= n))?", r"\1-loi", text)
    return re.sub(r"^loi\s*-\s*organique\b", "loi organique", text)


def is_boilerplate(key):
    masthead = MASTHEAD.match(key)
    if masthead:
        suffix = key[masthead.end():].strip()
        if not suffix or (len(suffix) < 135 and not re.search(r"[.!?]\s*$", suffix)
                          and (MONTH.search(suffix) or PAGE_NUMBER.search(suffix))):
            return True
    if PRINTED_PAGE.fullmatch(key) or FOOTER.fullmatch(key):
        return True
    if "03307913" not in key:
        return False
    publisher = PUBLISHER_FOOTER.fullmatch(key)
    return bool(publisher and (
        publisher[1] == "البلدية"
        or (Levenshtein is not None and Levenshtein.distance(publisher[1], "البلدية", score_cutoff=1) <= 1)
    ))


def read_lines(path):
    page = None
    blank = True
    lines = []
    deposits = []
    last_masthead = -10
    with path.open(encoding="utf-8-sig", errors="replace") as source:
        for number, raw in enumerate(source, 1):
            text = raw.strip()
            marker = PAGE.fullmatch(text)
            if marker:
                page = int(marker[1])
                continue
            if not text:
                blank = True
                continue
            if re.fullmatch(r"[-*_]{3,}", text):
                continue
            key = matching_text(text)
            if MASTHEAD.match(key) and is_boilerplate(key):
                last_masthead = number
                continue
            if PAGE_NUMBER.fullmatch(key) and (number <= 12 or number - last_masthead <= 3):
                continue
            if not key or is_boilerplate(key):
                continue
            if DEPOSIT.match(key):
                deposits.append(len(lines))
                continue
            lines.append(Line(page, number, text, key, blank))
            blank = False
    if deposits:
        tail = lines[deposits[-1]:]
        if sum(bool(PUBLICATION_AD.search(line.key)) for line in tail[:25]) >= 2 and not any(
            ARTICLE.match(line.key) or CLAIM.fullmatch(line.key) or TRACK.search(line.key)
            or PREAMBLE.match(line.key) for line in tail
        ):
            del lines[deposits[-1]:]
    # Trim only a terminal, contact-heavy publisher block.
    for i in range(len(lines) - 1, max(-1, len(lines) - 41), -1):
        subscription = SUBSCRIPTION_HEADING.fullmatch(lines[i].key)
        if not subscription and lines[i].key not in {"المطبعة الرسمية للجمهورية التونسية", "imprimerie officielle"}:
            continue
        tail = lines[i + 1:]
        if sum(bool(AD_SIGNAL.search(line.key)) for line in tail) >= 2 and not any(
            ACT.match(line.key) or ARTICLE.match(line.key) or CLAIM.fullmatch(line.key)
            or TRIB_SECTION.fullmatch(line.key) or NOTICE.match(line.key) or TRACK.search(line.key)
            for line in tail
        ):
            start = i
            if (subscription and i > 0 and lines[i - 1].page == lines[i].page
                    and lines[i - 1].key == "الصفحة الأولى (الجزء العلوي)"):
                start -= 1
            del lines[start:]
            break
    return lines


def claim_heading(lines, i):
    for width in range(1, min(4, len(lines) - i) + 1):
        key = " ".join(item.key for item in lines[i:i + width])
        if "|" in key:
            key = " ".join(key.replace("|", " ").split())
        if len(key) > 85:
            break
        match = CLAIM.fullmatch(key)
        if match:
            return match["number"] or match["before"], width
    # Treat an unfamiliar suffix as part of a heading only when the claim opener confirms it.
    heading = QUALIFIED_CLAIM.fullmatch(lines[i].key)
    if heading:
        body = QUALIFIED_CLAIM_BODY.match(" ".join(item.key for item in lines[i + 1:i + 4]))
        if (body and body[1] == heading[1]
                and body[2].replace("|", " ").split() == heading[2].replace("|", " ").split()):
            return heading[1], 1
    return None, 0


def fuzzy_contents_heading(lines):
    if Levenshtein is None:
        return None
    for i, line in enumerate(lines[:120]):
        if line.page is None or not line.key.isalpha() or not 6 <= len(line.key) <= 9:
            continue
        if not any(Levenshtein.distance(line.key, heading, score_cutoff=1) == 1
                   for heading in CONTENTS_HEADINGS):
            continue
        if any(SECTION.fullmatch(item.key) or TOC_ENTRY.search(item.key)
               or TOC_LIST_ENTRY.fullmatch(item.text)
               for item in lines[i + 1:i + 5] if item.page == line.page):
            return i
    return None


def is_announcement_contents_only(lines):
    if len(lines) > 120:
        return False
    entries = [bool(TOC_ENTRY.search(line.key)) for line in lines]
    return sum(entries) >= 3 and all(
        is_entry or (len(lines[i].key) < 80 and lines[i].key.replace(" ", "").isalpha()
                     and i + 1 < len(entries) and entries[i + 1])
        for i, is_entry in enumerate(entries)
    )


def body_lines(lines, corpus):
    toc = next((i for i, line in enumerate(lines[:120]) if line.key in CONTENTS_HEADINGS), None)
    fuzzy = toc is None and corpus == "journal-officiel"
    if fuzzy:
        toc = fuzzy_contents_heading(lines)
    if toc is None:
        return lines, []
    if fuzzy and any(PREAMBLE.match(line.key) or article_label(line.key)
                     or NUMBERED_APPOINTMENT.match(line.key)
                     for line in lines[toc + 1:] if line.page == lines[toc].page):
        return lines, ["uncertain_body_start"]
    for i in range(toc + 1, len(lines)):
        line = lines[i]
        key = line.key
        if TOC_ENTRY.search(key) or TOC_LIST_ENTRY.fullmatch(line.text):
            continue
        following = lines[i + 1:i + 6]
        if any(TOC_ENTRY.search(item.key) or TOC_LIST_ENTRY.fullmatch(item.text)
               for item in following if item.page == line.page):
            continue
        if corpus == "journal-officiel":
            start = (ACT.match(key) or LAW_VARIANT.match(key) or SECTION.fullmatch(key) or ISSUER.match(key)
                     or ARTICLE.match(key)
                     # JORT 2022-092: the Constitution's title page follows the contents page.
                     or line.page != lines[toc].page and TEXT_HEADING.match(key) and is_heading(line))
            if fuzzy:
                if line.page is None or line.page <= lines[toc].page:
                    continue
                evidence = any(PREAMBLE.match(item.key) or article_label(item.key)
                               or NUMBERED_APPOINTMENT.match(item.key)
                               for item in lines[i:i + 12] if item.page == line.page)
            else:
                evidence = any(PREAMBLE.match(item.key) or ARTICLE.match(item.key)
                               or len(item.key) > 125 for item in lines[i:i + 12])
            if start and evidence:
                return lines[i:], ["fuzzy_contents_heading"] if fuzzy else []
        elif corpus == "annonces-legales":
            if (NOTICE_SECTION.fullmatch(key) or NOTICE.match(key)) and any(
                NOTICE.match(item.key) or len(item.key) > 65 or TRACK.search(item.key)
                for item in lines[i + 1:i + 12] if item.page == line.page
            ):
                return lines[i:], []
        elif (claim_heading(lines, i)[0] or TRIB_SECTION.fullmatch(key)
              or GOVERNORATE.fullmatch(key)) and any(
            claim_heading(lines, j)[0] or TRIB_START.match(lines[j].key)
            for j in range(i, min(i + 7, len(lines)))
        ):
            return lines[i:], []
    # Preserve unresolved material for review rather than dropping the issue.
    if fuzzy:
        return lines, ["uncertain_body_start"]
    if corpus == "annonces-legales" and is_announcement_contents_only(lines[toc + 1:]):
        return [], ["contents_only"]
    return lines[toc + 1:] or lines, ["uncertain_body_start"]


def extra_opener(line):
    """Act openings that ACT does not cover; None for list items, tables and quotations."""
    if line.text.startswith(("-", "|", "«", '"', ">")) or TOC_ENTRY.search(line.key):
        return None
    heading = line.text.startswith(("#", "**"))
    # A page break leaves no blank line, but this capitalised opening is never mid-sentence.
    special = re.match(r"L(?:oi|OI) (?:constitutionnelle|CONSTITUTIONNELLE) n", line.text)
    if (line.blank_before or heading or special) and re.match(r"[#*_\s]*L", line.text):
        match = LAW_VARIANT.match(line.key)
        if match:
            return match
    match = PLURAL_LAW.match(line.key) or DAMAGED_DECREE_LAW.match(line.key)
    if match:
        return match
    if (line.blank_before or heading) and re.match(r"[#*_\s]*P", line.text):
        match = PAR_ACT.match(line.key)
        if match:
            return match
    if len(line.key) < 130 and (heading or re.match(r"[*_\s]*(?:AVIS|CIRCULAIRE)\b", line.text)):
        return CIRCULAR.match(line.key) or (
            None if CONTENTS_PAGE.search(line.key) else AVIS.match(line.key))
    return None


def title_kind(line):
    if LIST_ITEM.match(line.text):
        return None
    match = ACT.match(line.key)
    if match and not TOC_ENTRY.search(line.key):
        return match["kind"]
    match = extra_opener(line)
    if match and match.re is DAMAGED_DECREE_LAW:
        return "decret-loi"
    return match["kind"] if match else None


def title_text(line):
    """The heading only: "Par décret n° … du … : Monsieur X est nommé…" stops at the date."""
    match = None if ACT.match(line.key) else extra_opener(line)
    if match and match.re is PAR_ACT:
        date = re.search(r"\b(?:19|20)\d{2}(?!\s*-\s*\d)", match[0][-60:])
        year = date[0] if date else ""
        end = next((m.end() for m in re.finditer(re.escape(year), line.text)
                    if not re.match(r"\s*-\s*\d", line.text[m.end():])), None) if year else None
        return line.text[:end].strip("#* ") if end else line.text.strip("#* ")
    return line.text.strip("#* ")


def is_heading(line):
    letters = re.sub(r"[^A-Za-zÀ-ÿ]", "", re.sub(r"\(.*?\)", "", line.text))
    return line.text.startswith(("#", "**")) or (len(letters) > 1 and letters.isupper())


def text_heading(lines):
    """Title of a code or convention printed without its act: the last such heading, joined
    with the heading lines that continue it. None when there is none."""
    for start in range(len(lines) - 1, -1, -1):
        line = lines[start]
        if (TEXT_HEADING.match(line.key) and is_heading(line) and len(line.key) < 200
                and not line.text.startswith(("-", "|")) and not CONTENTS_PAGE.search(line.key)
                and not (start and TEXT_DIVISION.match(lines[start - 1].key))):
            title = [line.text]
            for following in lines[start + 1:start + 6]:
                if following.text.startswith("|") or TEXT_DIVISION.match(following.key) or not (
                        is_heading(following) or re.match(r"\(?suite\b", following.key)
                        or len(following.key) < 80 and re.match(r"(?:de|du|des)\b", following.key)):
                    break
                title.append(following.text)
            return re.sub(r"\s*\(1\)", "", " ".join(part.strip("#* ") for part in title))[:300].strip()
    return None


def article_label(key, replacement=False):
    if compound := COMPOUND.match(key):
        return f"{compound[1]}-{compound[2]}"
    match = ARTICLE.match(key)
    if not match:
        return None
    suffix = key[match.end():]
    tail = suffix.lstrip("*_ ")
    if NEW.match(tail) or (replacement and REPLACEMENT_PARAGRAPH.match(tail)):
        return None
    # A closing emphasis marker marks the end of a Markdown article heading.
    if re.match(r"^(?:\*{1,3}|_{1,3})(?:\s|$)", suffix):
        return match["fr"] or match["ar"] or match["rev"]
    if tail and tail[0] not in "-–—:.(" and not tail.startswith("°"):
        return None
    return match["fr"] or match["ar"] or match["rev"]


def act_records(lines):
    issuer = None
    act = []
    has_content = False
    for line in lines:
        kind = title_kind(line)
        if kind == "nomination" and act and (
                SUBHEADING.match(act[-1].key) or len(act[-1].key) < 40 and article_label(act[-1].key)):
            kind = None  # the subject of a chapter or an article: "CHAPITRE II / Nomination"
        section = SECTION.fullmatch(line.key) or AVIS_SECTION.fullmatch(line.key)
        issuer_line = (ISSUER.match(line.key) and len(line.key) < 105
                       and not re.match(r"[-–—•].*[a-zà-ÿ]", line.text)
                       or BANK_ISSUER.fullmatch(line.key) and not line.text.startswith(("-", "|")))
        if section or issuer_line:
            if has_content:
                yield act, issuer
                act = []
            issuer = line.text if issuer_line else None
            act.append(line)
            has_content = False
        elif kind and has_content and not (
            # "NOMINATION" or "AVIS" alone introduces the act below it.
            extra_opener(line) and BARE_HEADING.fullmatch(act[-1].key)
            and not any(len(item.key) > 105 for item in act)
        ):
            yield act, issuer
            act = [line]
        else:
            act.append(line)
            has_content = True
    if act:
        yield act, issuer


def article_number(label):
    if label in {"premier", "1er", "unique", "الأول", "الاول", "الوحيد"}:
        return 1
    return int(re.match(r"\d+", label)[0])


def resumed_articles(lines):
    """Lines whose article heading continues the numbering although a quotation seems open:
    N+1 followed by N+2. An unclosed « otherwise hides every later article of the act."""
    headings = [(i, article_number(label)) for i, line in enumerate(lines)
                if (label := article_label(line.key)) and "الفصل" not in line.key[:20]]
    return {i: number for (i, number), (_, following) in zip(headings, headings[1:])
            if number and number > 3 and following == number + 1}


def article_records(lines):
    """Preamble, articles, signature lines, and the index of the first article that
    follows the signature without continuing the numbering (None if there is none)."""
    detached = None
    signed = False
    preamble = []
    articles = []
    signatures = []
    in_signature = False
    guillemets = 0
    ascii_quote = False
    replacement = False
    resumed = resumed_articles(lines)
    for index, line in enumerate(lines):
        label = article_label(line.key, replacement)
        if ((guillemets or ascii_quote) and articles and index in resumed
                and resumed[index] == (article_number(articles[-1][0]) or 0) + 1):
            guillemets, ascii_quote, replacement = 0, False, False
            label = article_label(line.key)
        if label and not (guillemets or ascii_quote):
            previous = articles[-1][0] if articles else ""
            if replacement:
                expected = (2 if previous in {"premier", "1er", "الأول", "الاول"}
                            else int(previous) + 1 if previous.isdecimal() else None)
                if expected is None or not label.isdecimal() or int(label) != expected:
                    label = None
            if label:
                # French only: Arabic pages often come out of the OCR in the wrong order.
                if (signed and detached is None and re.match(r"[\dpu]", label)
                        and "الفصل" not in line.key[:20]
                        and article_number(label) != article_number(articles[-1][0]) + 1):
                    detached = len(articles)
                signed = False
                articles.append((label, []))
                replacement = False
                in_signature = False
        if articles and SIGNATURE.match(line.key) and not (guillemets or ascii_quote):
            in_signature = signed = True
        if in_signature:
            signatures.append(line)
        elif articles:
            articles[-1][1].append(line)
            replacement |= bool(REPLACEMENT.search(line.key))
        else:
            preamble.append(line)
        guillemets = max(0, guillemets + line.text.count("«") - line.text.count("»"))
        ascii_quote ^= bool(line.text.count('"') % 2)
    return preamble, articles, signatures, detached


def codes_apart(act):
    """Split a code from another one printed after it under its own heading, without its law
    (JORT 1959-059: Code de commerce, then Code de procédure civile). The numbering must break,
    so a heading repeated on each page does not split."""
    if any(title_kind(line) for line in act):
        return [act]
    parts, start, number, current = [], 0, None, None
    for i, line in enumerate(act):
        if label := article_label(line.key):
            number = article_number(label)
        if not (re.match(r"^\W*code\b", line.key) and is_heading(line)):
            continue
        name = re.sub(r"\W*\(?suite.*|[^\w ]", "", line.key).strip()
        following = next((article_number(label) for later in act[i + 1:i + 16]
                          if (label := article_label(later.key))), None)
        if current and name != current and number and following and following != number + 1:
            parts.append(act[start:i])
            start, number = i, None
        current = name
    return [*parts, act[start:]]


def journal(lines):
    for act, issuer in ((part, issuer) for act, issuer in act_records(lines) for part in codes_apart(act)):
        titles = [line for line in act if title_kind(line)]
        title = next((line for line in titles if not BARE_HEADING.fullmatch(line.key)),
                     titles[0] if titles else None)
        number = None
        if title and title_kind(title) != "avis":
            number = re.search(r"n[°ºo]\s*(\d+(?:\s*-\s*\d+)?)|عدد\s*(\d+)\s*لسنة\s*(\d{4})",
                               title.key)
            if not number:
                number = LAW_VARIANT.match(title.key)
        metadata = {"title": title_text(title) if title else None, "issuer": issuer.strip("#* ") if issuer else None,
                    "instrument_type": title_kind(title) if title else None,
                    "instrument_number": (
                        re.sub(r"\s+", "", number["number"] if number.re is LAW_VARIANT
                               else number[1] or f"{number[3]}-{number[2]}")) if number else None}
        flags = [] if title else ["missing_act_title"]
        preamble, articles, signatures, detached = article_records(act)
        if not articles:
            yield act, "act", metadata, flags, act[0].number
            continue
        if title and title_kind(title) == "nomination":
            # A nomination has no articles: these belong to an act whose heading was not recognised.
            metadata = dict.fromkeys(metadata)
            title = None
            flags = ["missing_act_title", "uncertain_parent"]
        if not title and (heading := text_heading(preamble)):
            metadata = {**metadata, "title": heading}
            flags = ["title_from_heading"]
        if preamble:
            formula = next((line.text for line in reversed(preamble) if FORMULA.match(line.key)), None)
            yield preamble, "act_context", {**metadata, "enacting_formula": formula}, flags, act[0].number
        for label, article in articles[:detached]:
            yield article, "article", {**metadata, "article_label": label}, flags, act[0].number
        if detached is not None:
            own = [line.key for _, article in articles[:detached] for line in article]
            if title and any(ANNOUNCES_ANNEX.search(key) for key in [title.key, *own]):
                tail = {**metadata, "title": f"Annexe — {metadata['title']}", "is_annex": True}
                tail_flags, parent = flags, act[0].number
            else:
                # No title is safer than the title of the act printed before it.
                tail = dict.fromkeys(metadata)
                tail_flags = [*dict.fromkeys([*flags, "missing_act_title", "uncertain_parent"])]
                if heading := text_heading(signatures):
                    tail["title"] = heading
                    tail_flags = ["title_from_heading", "uncertain_parent"]
                parent = articles[detached][1][0].number
            for label, article in articles[detached:]:
                yield article, "article", {**tail, "article_label": label}, tail_flags, parent
        if signatures:
            yield signatures, "act_signature", metadata, flags, act[0].number


def announcements(lines):
    notice = []
    section = None
    for line in lines:
        if NOTICE_SECTION.fullmatch(line.key) and not TOC_ENTRY.search(line.key):
            if notice:
                yield notice, "announcement", {"section": section}, ["missing_tracking_id"], notice[0].number
                notice = []
            section = line.text
            continue
        if notice and NOTICE.match(line.key) and len(notice) >= 3 and line.blank_before:
            yield notice, "announcement", {"section": section}, ["missing_tracking_id"], notice[0].number
            notice = []
        notice.append(line)
        code = TRACK.search(line.key)
        if code:
            yield notice, "announcement", {"section": section, "tracking_id": code[1].upper()}, [], notice[0].number
            notice = []
    if notice:
        yield notice, "announcement", {"section": section}, ["missing_tracking_id"], notice[0].number


def strip_glued_claim(notice, claim_number):
    """Remove a claim heading glued to the end of the last notice line.

    Some issues concatenate the next claim's heading onto the previous
    claim's closing formula (e.g. "... بالمؤيدات. مطلب تسجيل عدد 1441 بوزيد").
    Only trims when the glued heading's number matches the incoming claim.
    """
    last = notice[-1]
    flat = last.key.replace("|", " ")
    cut = -1
    for m in re.finditer(CLAIM_TERM, flat):
        tail = " ".join(flat[m.start():].split())
        cm = CLAIM.fullmatch(tail)
        if cm and int(cm["number"] or cm["before"]) == int(claim_number):
            cut = m.start()
    if cut < 0:
        return
    new_key = last.key[:cut].rstrip()
    new_text = last.text
    rm = GLUED_CLAIM.search(last.text)
    if rm:
        digits = rm[1].translate(DIGITS)
        if digits.isdigit() and int(digits) == int(claim_number):
            new_text = last.text[:rm.start()].rstrip()
    if new_key:
        notice[-1] = replace(last, key=new_key, text=new_text)
    else:
        notice.pop()


def tribunal(lines):
    notice = []
    section = governorate = number = None
    inferred = False
    i = 0
    while i <= len(lines):
        line = lines[i] if i < len(lines) else None
        key = line.key if line else ""
        claim, width = claim_heading(lines, i) if line else (None, 0)
        new_section = TRIB_SECTION.fullmatch(key)
        new_governorate = GOVERNORATE.fullmatch(key)
        body_start = CLAIM_BODY.match(key)
        inferred_start = (not claim and body_start and number and body_start[1] != number
                          and CLOSER.search(" ".join(item.key for item in notice[-3:])))
        next_notice = (notice and not number and section and not section.startswith("مطالب")
                       and len(notice) >= 2 and line and line.blank_before and TRIB_START.match(key))
        if notice and (line is None or claim or inferred_start or new_section or new_governorate or next_notice):
            if inferred_start and body_start:
                strip_glued_claim(notice, body_start[1])
            closers = len(CLOSER.findall(" ".join(item.key for item in notice)))
            flags = ["inferred_claim_start"] if inferred else []
            if number and not closers:
                flags.append("missing_objection_formula")
            if number and closers > 1:
                flags.append("multiple_objection_formulas")
            if not number:
                flags.append("heuristic_notice_boundary")
            yield notice, "registration_claim" if number else "tribunal_notice", {
                "section": section, "governorate": governorate,
                "claim_number": number, "objection_formula": bool(closers),
            }, flags, notice[0].number
            notice = []
            number = None
            inferred = False
        if line is None:
            break
        if new_section:
            section, governorate = line.text, None
        elif new_governorate:
            governorate = line.text
        elif claim:
            number = claim
            notice.extend(lines[i:i + width])
            i += width
            continue
        else:
            if inferred_start:
                number, inferred = body_start[1], True
            notice.append(line)
        i += 1


def paragraphs(lines):
    paragraph = []
    for line in lines:
        if paragraph:
            prev = paragraph[-1]
            hyphenated = re.search(r"[A-Za-zÀ-ÿ]{2,}-$", prev.text) and re.match(r"[a-zà-ÿ]", line.text)
            structural = (ARTICLE.match(line.key) or ACT.match(line.key) or SIGNATURE.match(line.key)
                          or FORMULA.match(line.key) or SUBHEADING.match(line.key)
                          or line.text.startswith(("#", "|", "-", "*", ">", "!["))
                          or prev.text.startswith(("|", "![")))
            if structural or (line.blank_before and not hyphenated and (
                prev.page == line.page or prev.text.endswith((".", "!", "?", "؟", ":", "؛"))
            )):
                yield paragraph
                paragraph = []
        paragraph.append(line)
    if paragraph:
        yield paragraph


def render(lines):
    result = ""
    for line in lines:
        if re.search(r"[A-Za-zÀ-ÿ]{2,}-$", result) and re.match(r"[a-zà-ÿ]", line.text):
            result = result[:-1] + line.text
        else:
            result = f"{result} {line.text}" if result else line.text
    return result


def chunks(content, limit):
    parts, spans, length = [], [], 0
    for paragraph in paragraphs(content):
        text = render(paragraph)
        pieces = textwrap.wrap(text, width=limit, break_on_hyphens=False) if len(text) > limit else [text]
        for piece in pieces:
            if parts and length + 2 + len(piece) > limit:
                yield "\n\n".join(parts), spans
                parts, spans, length = [], [], 0
            length += len(piece) + (2 if parts else 0)
            parts.append(piece)
            spans.extend(paragraph)
    if parts:
        yield "\n\n".join(parts), spans


def provenance(lines):
    ranges = []
    for page, number in sorted({(item.page, item.number) for item in lines}, key=lambda x: x[1]):
        if ranges and page == ranges[-1]["page"] and number == ranges[-1]["end_line"] + 1:
            ranges[-1]["end_line"] = number
        else:
            ranges.append({"page": page, "start_line": number, "end_line": number})
    pages = [span["page"] for span in ranges if span["page"] is not None]
    return ([min(pages), max(pages)] if pages else None), ranges


def read_records(path, corpus):
    lines = read_lines(path)
    lines, issue_flags = body_lines(lines, corpus)
    strategy = {"journal-officiel": journal, "annonces-legales": announcements,
                "tribunal-immobilier": tribunal}[corpus]
    return issue_flags, strategy(lines)


INSTRUMENT_TYPES = {
    "loi": "law", "قانون": "law", "loi organique": "organic_law", "قانون أساسي": "organic_law",
    "decret": "decree", "أمر": "decree", "decret presidentiel": "presidential_decree",
    "أمر رئاسي": "presidential_decree", "decret gouvernemental": "government_decree",
    "أمر حكومي": "government_decree", "decret-loi": "decree_law", "مرسوم": "decree_law",
}
ARTICLE_LABELS = {"premier": "1", "1er": "1", "الأول": "1", "الاول": "1", "الوحيد": "unique"}
ARABIC_LETTERS = re.compile(r"[\u0621-\u064a]")
LATIN_LETTERS = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ]")


def documents_by_identifier(records):
    by_parent = defaultdict(list)
    for record in records:
        by_parent[record[4]].append(record)
    by_id = defaultdict(list)
    for document in by_parent.values():
        metadata = document[0][2]
        tracking = metadata.get("tracking_id")
        if tracking:
            by_id[("notice", tracking)].append(document)
        else:
            kind = INSTRUMENT_TYPES.get(metadata.get("instrument_type"))
            number = re.fullmatch(r"(\d{2}|\d{4})\s*-\s*(\d+)", metadata.get("instrument_number") or "")
            if kind and number:
                # Two-digit years can be ambiguous across the historical collection.
                if len(number[1]) == 4:
                    by_id[(kind, int(number[1]), int(number[2]))].append(document)
    return by_id


def covers_arabic_record(arabic, french):
    ar_lines, ar_kind, ar_metadata, ar_flags, _ = arabic
    fr_lines, fr_kind, fr_metadata, fr_flags, _ = french
    ar_label = ar_metadata.get("article_label")
    fr_label = fr_metadata.get("article_label")
    if (ar_flags or fr_flags or ar_kind != fr_kind
            or ARTICLE_LABELS.get(ar_label, ar_label) != ARTICLE_LABELS.get(fr_label, fr_label)):
        return False
    ar_text = " ".join(line.text for line in ar_lines)
    fr_text = " ".join(line.text for line in fr_lines)
    ar_letters = len(ARABIC_LETTERS.findall(ar_text))
    fr_letters = len(LATIN_LETTERS.findall(fr_text))
    if (ar_letters < 20 or fr_letters < max(20, ar_letters * 0.8)
            or fr_letters <= len(ARABIC_LETTERS.findall(fr_text)) or "\ufffd" in fr_text):
        return False
    ar_numbers = {number.lstrip("0") for number in re.findall(r"\d+", ar_text.translate(DIGITS))}
    fr_numbers = {number.lstrip("0") for number in re.findall(r"\d+", fr_text.translate(DIGITS))}
    return ar_numbers <= fr_numbers


def french_covered_parents(arabic, french):
    ar_flags, ar_records = arabic
    fr_flags, fr_records = french
    if ar_flags or fr_flags:
        return set()
    fr_index = documents_by_identifier(fr_records)
    covered = set()
    for key, ar_documents in documents_by_identifier(ar_records).items():
        fr_documents = fr_index.get(key, ())
        if len(ar_documents) != 1 or len(fr_documents) != 1:
            continue
        ar_document, = ar_documents
        fr_document, = fr_documents
        # A numbered act must have comparable article boundaries in both editions.
        if key[0] != "notice" and not any(record[1] == "article" for record in ar_document):
            continue
        if (len(ar_document) == len(fr_document)
                and all(covers_arabic_record(ar, fr) for ar, fr in zip(ar_document, fr_document))):
            covered.add(ar_document[0][4])
    return covered


def export_offsets(source, expected):
    ranges = {}
    current = None
    offset = 0
    for line in source:
        if not line.endswith(b"\n"):
            raise ValueError("Reusable export ends with an incomplete JSONL row")
        path = json.loads(line)["source_path"]
        if path != current:
            if path in ranges or path not in expected:
                raise ValueError(f"Unexpected or repeated source block in reusable export: {path}")
            if current is not None:
                ranges[current] = start, offset
            current, start = path, offset
        offset += len(line)
    if current is not None:
        ranges[current] = start, offset
    return ranges


def exported_documents(rows):
    records = []
    for _, parts in groupby(rows, key=lambda row: row["id"].rsplit(":", 1)[0]):
        parts = list(parts)
        first = parts[0]
        lines = [Line(None, 0, part["text"], "", False) for part in parts]
        flags = {flag for part in parts for flag in part["review_flags"]}
        records.append((lines, first["kind"], first, flags, first["parent_id"]))
    return (), records


def reuse_export(source, ranges, files, root, counts, refreshed):
    selected = set(files)
    previous_french = None
    for path in files:
        relative = path.relative_to(root)
        corpus, language, year, issue = relative.parts
        key = (corpus, year, issue)
        counterpart = Path(corpus) / ("ar" if language == "fr" else "fr") / year / issue
        if path in refreshed or root / counterpart in refreshed:
            prepared = None
            covered = ()
            if language == "ar" and root / counterpart in selected:
                flags, records = read_records(path, corpus)
                prepared = flags, list(records)
                covered = french_covered_parents(prepared, read_records(root / counterpart, corpus))
                counts["arabic_documents_skipped"] += len(covered)
            counts["sources_resegmented"] += 1
            for row in segment(path, root, 6000, prepared, covered):
                yield (json.dumps(row, ensure_ascii=False) + "\n").encode(), row
            continue
        start, end = ranges[str(relative)]
        source.seek(start)
        if str(counterpart) not in ranges:
            while start < end:
                line = source.readline()
                start += len(line)
                yield line, json.loads(line)
            continue
        lines = source.read(end - start).splitlines(keepends=True)
        rows = [json.loads(line) for line in lines]
        documents = exported_documents(rows)
        covered = set()
        if language == "fr":
            previous_french = key, documents
        else:
            if previous_french is None or previous_french[0] != key:
                raise ValueError(f"French counterpart was unavailable for {relative}")
            covered = french_covered_parents(documents, previous_french[1])
            counts["arabic_documents_skipped"] += len(covered)
            previous_french = None
        for line, row in zip(lines, rows):
            if row["parent_id"] in covered:
                counts["arabic_segments_skipped"] += 1
            else:
                yield line, row


def segment(path, root, limit, prepared=None, covered=()):
    relative = path.relative_to(root)
    corpus, language, year, issue = relative.with_suffix("").parts
    source_id = str(relative.with_suffix(""))
    issue_flags, records = read_records(path, corpus) if prepared is None else prepared
    emitted = False
    tracking_occurrences = Counter()
    for content, kind, metadata, flags, parent_line in records:
        if parent_line in covered:
            continue
        code = metadata.get("tracking_id")
        parent_id = f"{source_id}:L{parent_line}"
        record_id = f"{parent_id}:{kind}:L{content[0].number}"
        if code:
            tracking_occurrences[code] += 1
            occurrence = tracking_occurrences[code]
            parent_id = f"{source_id}:{code}"
            if occurrence > 1:
                parent_id += f":{occurrence}"
                flags = [*flags, "repeated_tracking_id"]
            record_id = parent_id
        # `text` is the source text only. Title and article label have their own fields,
        # and the backend's `embedding_text` prepends them when it embeds a chunk.
        for part, (text, spans) in enumerate(chunks(content, limit), 1):
            page_range, line_ranges = provenance(spans)
            emitted = True
            yield {
                "id": f"{record_id}:{part}",
                "parent_id": parent_id, "kind": kind, "part": part,
                "corpus": corpus, "lang": language, "year": int(year), "issue": issue,
                "text_lang": "ar" if len(re.findall(r"[\u0621-\u064a]", text)) >
                len(re.findall(r"[A-Za-zÀ-ÿ]", text)) else "fr",
                "source_path": str(relative), "page_range": page_range,
                "source_line_ranges": line_ranges, "review_flags": issue_flags + flags,
                **metadata, "text": text,
            }
    if not emitted and not covered and "contents_only" not in issue_flags:
        raise ValueError(f"No records produced from {relative}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parent)
    parser.add_argument("--output", type=Path, required=True, help="Destination .jsonl file")
    parser.add_argument("--file", type=Path, action="append", help="Dataset-relative issue path, repeatable")
    parser.add_argument("--lang", choices=("fr", "ar"), help="Segment only this language's folders")
    parser.add_argument("--max-chars", type=int, default=6000, help="Maximum characters per chunk")
    parser.add_argument("--prefer-french", action="store_true",
                        help="Skip Arabic copies with matching French records in the same issue")
    parser.add_argument("--reuse-export", type=Path,
                        help="Apply French-first filtering to a complete segmentation JSONL")
    args = parser.parse_args()
    root = args.root.resolve()
    if args.max_chars < 1 or args.output.suffix != ".jsonl":
        parser.error("--max-chars must be positive and --output must end in .jsonl")
    if args.reuse_export and (not args.prefer_french or args.file or args.max_chars != 6000):
        parser.error("--reuse-export requires --prefer-french and uses the export's existing chunks")
    if args.reuse_export and args.reuse_export.resolve() == args.output.resolve():
        parser.error("Choose a different output path when reusing an export")
    print(f"Finding Markdown files under {root}...", file=sys.stderr, flush=True)
    files = (sorted({(root / file).resolve() for file in args.file}) if args.file else sorted(
        path for corpus, lang in CORPORA if args.lang in (None, lang) for path in (root / corpus / lang).glob("*/*.md")
    ))
    if not files:
        parser.error(f"No Markdown issues under {root}")
    for path in files:
        if not path.is_relative_to(root):
            parser.error(f"Issue lies outside the dataset: {path}")
        parts = path.relative_to(root).parts
        if (len(parts) != 4 or parts[:2] not in CORPORA or not re.fullmatch(r"\d{4}", parts[2])
                or path.suffix != ".md" or not path.is_file()):
            parser.error(f"Invalid issue path: {path}")
    total = len(files)
    if args.prefer_french:
        files.sort(key=lambda path: (path.parents[2], path.parent.name, path.name,
                                     path.parent.parent.name != "fr"))
    print(f"Found {total:,} files. Writing to {args.output}", file=sys.stderr, flush=True)
    counts = Counter()
    records_written = 0
    temp = None
    interactive = sys.stderr.isatty()
    started = time.monotonic()
    last_update = started
    previous_french = None
    try:
        if args.reuse_export:
            export_mtime = args.reuse_export.stat().st_mtime_ns
            print(f"Reading source blocks from {args.reuse_export}…", file=sys.stderr, flush=True)
            with args.reuse_export.open("rb") as source:
                ranges = export_offsets(source, {str(path.relative_to(root)) for path in files})
                refreshed = {path for path in files if str(path.relative_to(root)) not in ranges
                             or path.stat().st_mtime_ns > export_mtime}
                print(f"Found {len(refreshed):,} new or updated sources", file=sys.stderr, flush=True)
                with tempfile.NamedTemporaryFile(mode="wb", dir=args.output.parent,
                                                 prefix=f".{args.output.name}.", delete=False) as out:
                    temp = Path(out.name)
                    for line, record in reuse_export(source, ranges, files, root, counts, refreshed):
                        out.write(line)
                        counts[record["kind"]] += 1
                        counts["review"] += bool(record["review_flags"])
                        counts[f"segments_{record['lang']}"] += 1
                        records_written += 1
                        if records_written % 250_000 == 0:
                            print(f"{records_written:,} records written", file=sys.stderr, flush=True)
            temp.replace(args.output)
            elapsed = timedelta(seconds=round(time.monotonic() - started))
            print(f"Finished {total:,}/{total:,} files | 0 remaining | {records_written:,} records | elapsed {elapsed}",
                  file=sys.stderr, flush=True)
            print(json.dumps({"files": total, "records": records_written,
                              "counts": counts, "output": str(args.output)}), file=sys.stderr, flush=True)
            return
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.output.parent,
                                         prefix=f".{args.output.name}.", delete=False) as out:
            temp = Path(out.name)
            for completed, path in enumerate(files):
                now = time.monotonic()
                if interactive or completed in (0, total - 1) or now - last_update >= 5:
                    remaining = total - completed
                    elapsed = now - started
                    eta = str(timedelta(seconds=round(elapsed / completed * remaining))) if completed else "estimating"
                    status = (
                        f"[{completed:,}/{total:,} done ({completed / total:.1%})] "
                        f"{remaining:,} remaining | {records_written:,} records | ETA {eta} | "
                        f"{path.relative_to(root)}"
                    )
                    print(f"\r\x1b[2K{status}" if interactive else status,
                          end="" if interactive else "\n", file=sys.stderr, flush=True)
                    last_update = now
                corpus, language, year, issue = path.relative_to(root).parts
                issue_key = (corpus, year, issue)
                prepared = None
                covered = set()
                if args.prefer_french and language == "fr" and completed + 1 < total:
                    if files[completed + 1] == root / corpus / "ar" / year / issue:
                        flags, records = read_records(path, corpus)
                        prepared = flags, list(records)
                        previous_french = issue_key, prepared
                elif args.prefer_french and previous_french and previous_french[0] == issue_key:
                    flags, records = read_records(path, corpus)
                    prepared = flags, list(records)
                    covered = french_covered_parents(prepared, previous_french[1])
                    counts["arabic_documents_skipped"] += len(covered)
                    previous_french = None
                before = records_written
                for record in segment(path, root, args.max_chars, prepared, covered):
                    out.write(json.dumps(record, ensure_ascii=False) + "\n")
                    counts[record["kind"]] += 1
                    counts["review"] += bool(record["review_flags"])
                    if args.prefer_french:
                        counts[f"segments_{language}"] += 1
                    records_written += 1
                if records_written == before and not covered:
                    counts["contents_only_issues"] += 1
                    print(f"Contents only, no notices: {path.relative_to(root)}", file=sys.stderr, flush=True)
        temp.replace(args.output)
    except (KeyError, OSError, ValueError) as error:
        if temp is not None:
            temp.unlink(missing_ok=True)
        if interactive:
            print(file=sys.stderr)
        parser.exit(1, f"{error}\n")
    if interactive:
        print(file=sys.stderr)
    elapsed = timedelta(seconds=round(time.monotonic() - started))
    print(f"Finished {total:,}/{total:,} files | 0 remaining | {records_written:,} records | elapsed {elapsed}",
          file=sys.stderr, flush=True)
    print(json.dumps({"files": total, "records": records_written,
                      "counts": counts, "output": str(args.output)}, ensure_ascii=False), file=sys.stderr)


if __name__ == "__main__":
    main()
