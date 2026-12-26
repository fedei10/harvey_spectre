"""Figures for the admin area. Conversation texts and titles are never read here."""
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool

SETUP_SQL = (
    """
CREATE TABLE IF NOT EXISTS chat_turns (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    created_at timestamptz NOT NULL DEFAULT now(),
    outcome text NOT NULL,
    mode text NOT NULL,
    document boolean NOT NULL,
    duration_ms integer NOT NULL,
    first_token_ms integer,
    tools integer NOT NULL,
    tool_errors integer NOT NULL,
    claims_checked integer,
    claims_flagged integer
)
""",
    "CREATE INDEX IF NOT EXISTS chat_turns_recent ON chat_turns (created_at)",
)

SAVE_SQL = """
INSERT INTO chat_turns (outcome, mode, document, duration_ms, first_token_ms, tools, tool_errors,
                        claims_checked, claims_flagged)
VALUES (%(outcome)s, %(mode)s, %(document)s, %(duration_ms)s, %(first_token_ms)s, %(tools)s, %(tool_errors)s,
        %(claims_checked)s, %(claims_flagged)s)
"""

# Whole days in Tunis, today included.
SINCE = "date_trunc('day', now(), 'Africa/Tunis') - make_interval(days => %(days)s - 1)"

SERIES_SQL = f"""
SELECT to_char(day, 'YYYY-MM-DD') AS day,
       (SELECT count(*) FROM chat_conversations c
        WHERE (c.created_at AT TIME ZONE 'Africa/Tunis')::date = day) AS conversations,
       (SELECT count(*) FROM chat_turns t
        WHERE (t.created_at AT TIME ZONE 'Africa/Tunis')::date = day) AS answers
FROM (SELECT ((now() AT TIME ZONE 'Africa/Tunis')::date - offs) AS day
      FROM generate_series(0, %(days)s - 1) AS offs) days
ORDER BY day
"""

USAGE_SQL = f"""
SELECT count(*) FILTER (WHERE created_at >= {SINCE}) AS conversations,
       count(*) FILTER (WHERE created_at < {SINCE}
                          AND created_at >= {SINCE} - make_interval(days => %(days)s)) AS previous,
       count(DISTINCT user_id) FILTER (WHERE updated_at >= {SINCE}) AS users
FROM chat_conversations
"""

TURNS_SQL = f"""
SELECT count(*) AS total,
       count(*) FILTER (WHERE outcome = 'error') AS errors,
       count(*) FILTER (WHERE outcome = 'interrupted') AS interrupted,
       count(*) FILTER (WHERE mode = 'research') AS research,
       count(*) FILTER (WHERE document) AS documents,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY duration_ms) FILTER (WHERE outcome = 'ok'))::int AS median_ms,
       (percentile_cont(0.95) WITHIN GROUP (ORDER BY duration_ms) FILTER (WHERE outcome = 'ok'))::int AS p95_ms,
       (percentile_cont(0.5) WITHIN GROUP (ORDER BY first_token_ms))::int AS first_token_ms,
       coalesce(sum(claims_checked), 0)::int AS claims_checked,
       coalesce(sum(claims_flagged), 0)::int AS claims_flagged,
       count(*) FILTER (WHERE claims_checked > 0) AS checks,
       count(*) FILTER (WHERE claims_checked = 0) AS checks_unavailable,
       (SELECT min(created_at) FROM chat_turns) AS since
FROM chat_turns WHERE created_at >= {SINCE}
"""

RATINGS_SQL = f"""
SELECT count(*) FILTER (WHERE rating = 1) AS up, count(*) FILTER (WHERE rating = -1) AS down
FROM chat_feedback WHERE created_at >= {SINCE}
"""

FEEDBACK_SQL = """
SELECT rating, comment, question, answer, created_at, count(*) OVER () AS total
FROM chat_feedback WHERE (%(rating)s::int IS NULL OR rating = %(rating)s)
ORDER BY created_at DESC LIMIT %(limit)s OFFSET %(offset)s
"""

# Every question about one missing law is the same gap.
GAPS_SQL = f"""
SELECT signal, law, count(*) AS count, max(created_at) AS last_seen,
       (array_agg(question ORDER BY created_at DESC))[1] AS question
FROM chat_gap_signals WHERE created_at >= {SINCE}
GROUP BY signal, law, CASE WHEN law = '' THEN lower(btrim(question)) ELSE '' END
ORDER BY count DESC, last_seen DESC LIMIT %(limit)s
"""

ACTIVITY_SQL = """
SELECT user_id, count(*) AS conversations, max(updated_at) AS last_seen
FROM chat_conversations WHERE user_id = ANY(%(users)s) GROUP BY user_id
"""


class AdminStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            for statement in SETUP_SQL:
                await conn.execute(statement)

    async def save(self, turn: dict) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(SAVE_SQL, turn)

    async def _rows(self, sql: str, **params) -> list[dict]:
        async with self._pool.connection() as conn:
            cursor = await conn.cursor(row_factory=dict_row).execute(sql, params)
            return await cursor.fetchall()

    async def overview(self, days: int) -> dict:
        usage, turns, ratings = [(await self._rows(sql, days=days))[0] for sql in (USAGE_SQL, TURNS_SQL, RATINGS_SQL)]
        return {"usage": usage, "turns": turns, "ratings": ratings,
                "series": await self._rows(SERIES_SQL, days=days)}

    async def feedback(self, rating: int | None, limit: int, offset: int) -> dict:
        rows = await self._rows(FEEDBACK_SQL, rating=rating, limit=limit, offset=offset)
        total = rows[0]["total"] if rows else 0
        return {"total": total, "items": [{k: v for k, v in row.items() if k != "total"} for row in rows]}

    async def gaps(self, days: int, limit: int) -> list[dict]:
        return await self._rows(GAPS_SQL, days=days, limit=limit)

    async def activity(self, users: list[str]) -> list[dict]:
        return await self._rows(ACTIVITY_SQL, users=users)

    async def ping(self) -> None:
        await self._rows("SELECT 1 AS ok")
