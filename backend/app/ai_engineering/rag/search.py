"""Hybrid retrieval over the legal_chunks table: BGE-M3 vectors + French full-text, merged by rank (RRF)."""
from functools import lru_cache

from app.services.PostgreSQL.connection import get_postgres_connection

MODEL = "BAAI/bge-m3"  # multilingual: an Arabic or English question still matches the French text
DIM = 1024

SCHEMA = f"""
create extension if not exists vector;
create table if not exists legal_chunks (
    id text primary key,
    doc_id text not null,
    kind text not null,          -- 'code' (consolidated, current wording) or 'doc' (text as published in the JORT)
    type text, ref text, date date,
    title text, article text, text text not null,
    source_url text, pdf_url text,
    embedding halfvec({DIM}) not null,
    tsv tsvector generated always as
        (to_tsvector('french', coalesce(title, '') || ' ' || coalesce(article, '') || ' ' || text)) stored
);
create index if not exists legal_chunks_tsv on legal_chunks using gin (tsv);
"""
# ponytail: no vector index; an exact scan of ~85k rows is fast enough. Add
# `create index on legal_chunks using hnsw (embedding halfvec_cosine_ops)` if latency or row count grows.

SEARCH = f"""
with q as (
    select %(vec)s::halfvec({DIM}) as v,
           -- OR the terms: a full question as an AND query almost never matches anything
           replace(plainto_tsquery('french', %(text)s)::text, ' & ', ' | ')::tsquery as t
),
vec as (
    select id, row_number() over (order by embedding <=> q.v) as r
    from legal_chunks, q order by embedding <=> q.v limit 40
),
kw as (
    select id, row_number() over (order by ts_rank_cd(tsv, q.t) desc) as r
    from legal_chunks, q where q.t <> ''::tsquery and tsv @@ q.t
    order by ts_rank_cd(tsv, q.t) desc limit 40
)
select c.kind, c.type, c.title, c.article, c.date, c.source_url, c.text
from (select id from vec union select id from kw) ids
join legal_chunks c using (id)
left join vec using (id) left join kw using (id)
order by coalesce(1.0 / (60 + vec.r), 0) + coalesce(1.0 / (60 + kw.r), 0) desc
limit %(k)s
"""


@lru_cache(maxsize=1)
def model():
    import torch
    from sentence_transformers import SentenceTransformer

    m = SentenceTransformer(MODEL, device="cuda" if torch.cuda.is_available() else "cpu")
    if m.device.type == "cuda":
        m.half()
    m.max_seq_length = 512
    return m


def to_pg(vec):
    return "[" + ",".join(f"{x:.5f}" for x in vec) + "]"


def search(query: str, k: int = 6) -> list[dict]:
    vec = model().encode(query, normalize_embeddings=True)
    conn = get_postgres_connection()  # ponytail: one connection per query; pool it if traffic grows
    try:
        with conn.cursor() as cur:
            cur.execute(SEARCH, {"vec": to_pg(vec), "text": query, "k": k})
            cols = [c.name for c in cur.description]
            return [dict(zip(cols, row)) for row in cur.fetchall()]
    finally:
        conn.close()


def format_results(rows: list[dict]) -> str:
    if not rows:
        return "No matching Tunisian legal text found."
    out = []
    for i, r in enumerate(rows, 1):
        where = f"{r['title']} — {r['article']}" if r["article"] else r["title"]
        if r["kind"] == "code":
            status = "consolidated code, current wording"
        else:
            status = f"{r['type']} as originally published" + (f" on {r['date']}" if r["date"] else "")
        out.append(f"[{i}] {where}\n({status}; source: {r['source_url']})\n{r['text']}")
    return "\n\n".join(out)
