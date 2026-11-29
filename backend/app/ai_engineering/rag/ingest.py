"""Build the French legal RAG index from the lois.tn corpus.

    python -m app.ai_engineering.rag.ingest chunks   # PDFs + codes -> corpus/chunks.jsonl (no DB, ~5 min)
    python -m app.ai_engineering.rag.ingest index    # chunks.jsonl -> embeddings -> Neon table legal_chunks

Both stages are safe to re-run: `chunks` rewrites the file, `index` skips chunk ids already stored.
"""
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

CORPUS = Path(__file__).resolve().parents[4] / "dataset" / "lois" / "corpus"
META = CORPUS.parent / "scraper" / "docmeta.jsonl"
CHUNKS = CORPUS / "chunks.jsonl"
MAX_CHARS = 1500  # ~450 tokens; long articles are split on sentence boundaries

MONTHS = {m: i for i, m in enumerate(
    "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split(), 1)}

HEADER = re.compile(
    r"^(N°\s*\d+\s*$|Journal Officiel de la R[ée]publique Tunisienne.*|Page\s+\d+\s*$|Num[ée]ro sp[ée]cial\s*$)",
    re.I)
ARTICLE = re.compile(
    r"^(?:Article|Art\.?)\s+(premier|unique|1er|\d+(?:\s*(?:bis|ter|quater|quinquies|sexies))?)\s*(?:er)?\s*[.\-–—:]",
    re.M)
TITLE_LINE = re.compile(
    r"^(Loi|Loi organique|Décret|Décret-loi|Décret gouvernemental|Décret présidentiel|Arrêté|Décision|Circulaire)"
    r"\b.{0,80}\b(n°|du)\b")


def iso_date(fr):
    """'1er janvier 2020' -> '2020-01-01'; None when unparseable."""
    m = re.match(r"(\d{1,2})(?:er)?\s+([a-zéû]+)\s+(\d{4})", (fr or "").strip().lower())
    if not m or m.group(2) not in MONTHS:
        return None
    return f"{m.group(3)}-{MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"


def norm(s):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", s).replace("’", "'")).strip().lower()


def clean_pdf_text(raw, title):
    """Strip JORT page furniture and cut off the neighbouring texts printed on the same pages."""
    lines = [l.rstrip() for l in unicodedata.normalize("NFKC", raw).split("\n") if not HEADER.match(l.strip())]
    # start: the doc's own title (a JORT page usually begins with the tail of the previous text).
    # lois.tn titles are sometimes prefixed ("Loi de finances 2014 : Loi n° 2014-54 ..."), so also try after " : "
    keys = {k for k in (norm(title)[:40], norm(title.split(" : ", 1)[-1])[:40]) if k}
    for i in range(len(lines)):
        if any(norm(" ".join(lines[i:i + 3])).startswith(k) for k in keys):
            lines = lines[i:]
            break
    # end: the next text's title, once this one has been signed ("Tunis, le ...")
    signed = False
    for i, l in enumerate(lines):
        s = l.strip()
        if re.match(r"Tunis,? le ", s):
            signed = True
        elif signed and TITLE_LINE.match(s):
            lines = lines[:i]
            break
    text = "\n".join(lines)
    text = re.sub(r"([a-zà-ÿ])-\n([a-zà-ÿ])", r"\1\2", text)  # de-hyphenate wrapped words
    # unwrap lines, keeping a break before article headings so they can be split on
    text = re.sub(r"\n(?!(?:Article|Art\.?)\s)", " ", text)
    return re.sub(r"[ \t]+", " ", text).strip()


def windows(text, size=MAX_CHARS):
    """Split on sentence ends into pieces of at most ~size chars."""
    out, cur = [], ""
    sents = re.split(r"(?<=[.;:])\s+", text)
    # tables have no sentence punctuation: hard-cut anything still too long
    sents = [s[i:i + size] for s in sents for i in range(0, len(s), size)]
    for sent in sents:
        if cur and len(cur) + len(sent) > size:
            out.append(cur)
            cur = ""
        cur = f"{cur} {sent}".strip()
    return out + ([cur] if cur else [])


def split_articles(text):
    """-> [(label, body)]; text before the first article is the 'Préambule' (title + visas)."""
    marks = list(ARTICLE.finditer(text))
    if not marks:
        return [("", text)]
    out = [("Préambule", text[:marks[0].start()].strip())]
    for m, nxt in zip(marks, marks[1:] + [None]):
        n = m.group(1).replace("1er", "premier")
        out.append((f"Article {n}", text[m.start():nxt.start() if nxt else len(text)].strip()))
    return [(a, b) for a, b in out if b]


def records(base, articles):
    seq = 0  # per-doc counter: article labels repeat when an amending law quotes the articles it inserts
    for label, body in articles:
        pieces = windows(body)
        if label == "Préambule":
            # ponytail: keep title + start only; the rest is "Vu la loi n° ..." lists that match any query
            # about the laws they cite. Revisit if questions like "which texts apply law X" matter.
            pieces = pieces[:1]
        for piece in pieces:
            yield {**base, "id": f"{base['doc_id']}:{seq}", "article": label, "text": piece}
            seq += 1


def doc_chunks():
    import pymupdf
    pymupdf.TOOLS.mupdf_display_errors(False)  # harmless "Movie annotation" warnings flood stderr
    seen, stats = set(), {"docs": 0, "no_pdf_yet": 0, "no_text_layer": 0, "duplicate": 0, "title_not_found": 0}
    for line in META.open(encoding="utf-8"):
        m = json.loads(line)
        pdf = CORPUS / "pdfs" / f"{m['id']}.fr.pdf"
        if not m.get("pdf_fr"):
            continue
        if not pdf.exists():
            stats["no_pdf_yet"] += 1
            continue
        try:
            raw = "\n".join(p.get_text() for p in pymupdf.open(pdf))
        except Exception:
            raw = ""
        if len(raw.strip()) < 200:  # scanned PDF: needs OCR, skipped for now
            stats["no_text_layer"] += 1
            continue
        title = m.get("title_fr", "")
        text = clean_pdf_text(raw, title)
        if not any(norm(text).startswith(norm(t)[:40]) for t in (title, title.split(" : ", 1)[-1])):
            stats["title_not_found"] += 1
        h = hashlib.md5(norm(text).encode()).hexdigest()
        if h in seen:
            stats["duplicate"] += 1
            continue
        seen.add(h)
        stats["docs"] += 1
        base = {"doc_id": m["id"], "kind": "doc", "type": m.get("type") or m.get("enum_type", ""),
                "ref": m.get("ref", ""), "date": iso_date(m.get("date")), "title": title,
                "source_url": m["url"], "pdf_url": m["pdf_fr"]}
        yield from records(base, split_articles(text))
    print("docs:", stats, flush=True)


def clean_code_article(text):
    text = re.sub(r"(?<=[.;:])\d{1,3}\s*Art\.?\s*\d+.*?Page \d+ sur \d+", "", text)  # glued footnotes
    text = re.sub(r"Page \d+ sur \d+", "", text)
    return re.sub(r"([a-zà-ÿ)])\.([A-ZÀ-Ý])", r"\1. \2", text).strip()  # "antérieure.Si" -> "antérieure. Si"


def code_chunks():
    n = 0
    for f in sorted((CORPUS / "codes").glob("*.fr.md")):
        raw = f.read_text(encoding="utf-8")
        title = re.search(r'^title: "(.*)"', raw, re.M).group(1)
        slug = f.name.split(".")[0]
        base = {"doc_id": f"code-{slug}", "kind": "code", "type": "Code", "ref": slug, "date": None,
                "title": title, "source_url": f"https://lois.tn/code/{slug}", "pdf_url": None}
        articles = []
        for sec in re.split(r"^## ", raw, flags=re.M)[1:]:
            label, _, body = sec.partition("\n")
            if body := clean_code_article(body):
                articles.append((label.strip(), body))
        n += len(articles)
        yield from records(base, articles)
    print("code articles:", n, flush=True)


def stage_index(batch=32):
    from psycopg2.extras import execute_values

    from app.ai_engineering.rag.search import SCHEMA, model, to_pg
    from app.services.PostgreSQL.connection import get_postgres_connection

    conn = get_postgres_connection()
    cur = conn.cursor()
    cur.execute(SCHEMA)
    conn.commit()
    cur.execute("select id from legal_chunks")
    done = {r[0] for r in cur.fetchall()}
    rows = [r for r in map(json.loads, CHUNKS.open(encoding="utf-8")) if r["id"] not in done]
    rows.sort(key=lambda r: len(r["text"]))  # similar lengths per batch = less padding = much faster
    print(f"index: {len(done)} already stored, {len(rows)} to embed", flush=True)
    enc = model()
    cols = ("id", "doc_id", "kind", "type", "ref", "date", "title", "article", "text", "source_url", "pdf_url")
    for i in range(0, len(rows), batch):
        b = rows[i:i + batch]
        # the title travels with every chunk so "Article 5" alone still says which law it belongs to
        vecs = enc.encode([f"{r['title']}\n{r['article']}\n{r['text']}" for r in b],
                          batch_size=batch, normalize_embeddings=True)
        execute_values(
            cur,
            f"insert into legal_chunks ({', '.join(cols)}, embedding) values %s on conflict (id) do nothing",
            [(*(r[c] for c in cols), to_pg(v)) for r, v in zip(b, vecs)],
            template=f"({', '.join(['%s'] * len(cols))}, %s::halfvec)",
        )
        conn.commit()  # commit per batch: an interrupted run resumes from here
        if (i // batch) % 50 == 0:
            print(f"  {i + len(b)}/{len(rows)}", flush=True)
    cur.execute("select count(*), pg_size_pretty(pg_total_relation_size('legal_chunks')) from legal_chunks")
    print("index done: rows=%s size=%s" % cur.fetchone())
    conn.close()


def stage_chunks():
    n = 0
    with CHUNKS.open("w", encoding="utf-8") as out:
        for rec in (*code_chunks(), *doc_chunks()):
            out.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
    print(f"wrote {n} chunks -> {CHUNKS}")


if __name__ == "__main__":
    {"chunks": stage_chunks, "index": stage_index}[sys.argv[1] if len(sys.argv) > 1 else "chunks"]()
