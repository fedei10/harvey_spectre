"""Legal knowledge graph in Postgres (roadmap J13): instruments and typed
relations with the chunk each relation was read from. Postgres first: two
tables and a recursive query cover amendment chains without a graph DB."""
from datetime import date

from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

from app.ai_engineering.legal_rag.legal_graph import Instrument, LegalGraph, Relation

SETUP_SQL = (
    """
CREATE TABLE IF NOT EXISTS legal_instruments (
    id text PRIMARY KEY,
    type text NOT NULL,
    number text,
    signed date,
    title text NOT NULL,
    year integer NOT NULL,
    issue text NOT NULL,
    corpus text NOT NULL,
    first_chunk text NOT NULL
);
""",
    """
CREATE TABLE IF NOT EXISTS legal_relations (
    source text NOT NULL,
    target text NOT NULL,
    kind text NOT NULL,
    article text NOT NULL DEFAULT '',
    text text,
    effective date,
    evidence text NOT NULL,
    PRIMARY KEY (source, target, kind, article, evidence)
);
""",
    """
CREATE INDEX IF NOT EXISTS legal_relations_target ON legal_relations (target, kind)
""",
)

UPSERT_INSTRUMENT = """
INSERT INTO legal_instruments VALUES (%(id)s, %(type)s, %(number)s, %(signed)s, %(title)s, %(year)s, %(issue)s, %(corpus)s, %(first_chunk)s)
ON CONFLICT (id) DO UPDATE SET title = EXCLUDED.title, signed = EXCLUDED.signed
"""
UPSERT_RELATION = """
INSERT INTO legal_relations VALUES (%(source)s, %(target)s, %(kind)s, %(article)s, %(text)s, %(effective)s, %(evidence)s)
ON CONFLICT DO NOTHING
"""
# Everything that changed `target`, directly or through amended amendments.
HISTORY_SQL = """
WITH RECURSIVE chain(source, target, kind, depth) AS (
    SELECT source, target, kind, 1 FROM legal_relations WHERE target = %s AND kind <> 'cites'
    UNION
    SELECT r.source, r.target, r.kind, c.depth + 1 FROM legal_relations r
    JOIN chain c ON r.target = c.source WHERE r.kind <> 'cites' AND c.depth < 5
)
SELECT c.source, c.target, c.kind, c.depth, i.signed, i.title FROM chain c
LEFT JOIN legal_instruments i ON i.id = c.source ORDER BY i.signed NULLS LAST
"""


class LegalGraphStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            for statement in SETUP_SQL:
                await conn.execute(statement)

    async def save(self, graph: LegalGraph) -> None:
        async with self._pool.connection() as conn, conn.cursor() as cursor:
            await cursor.executemany(UPSERT_INSTRUMENT, [i.__dict__ for i in graph.instruments.values()])
            await cursor.executemany(UPSERT_RELATION, [{**r.__dict__, "article": r.article or ""} for r in graph.relations])

    async def load(self, ids: list[str]) -> LegalGraph:
        """The instruments asked about, plus every relation that targets them."""
        async with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
            await cursor.execute("SELECT * FROM legal_relations WHERE target = ANY(%s)", (ids,))
            relations = [Relation(**{**r, "article": r["article"] or None}) for r in await cursor.fetchall()]
            wanted = list({*ids, *(r.source for r in relations)})
            await cursor.execute("SELECT * FROM legal_instruments WHERE id = ANY(%s)", (wanted,))
            instruments = {r["id"]: Instrument(**r) for r in await cursor.fetchall()}
        return LegalGraph(instruments, relations)

    async def history(self, instrument: str) -> list[dict]:
        async with self._pool.connection() as conn, conn.cursor(row_factory=dict_row) as cursor:
            await cursor.execute(HISTORY_SQL, (instrument,))
            return [{**row, "signed": row["signed"].isoformat() if isinstance(row["signed"], date) else None}
                    for row in await cursor.fetchall()]
