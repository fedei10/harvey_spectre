"""Answer ratings, stored next to LangGraph checkpoints in the same pool.

The question and answer text are copied in so the table can feed an
annotation queue without joining checkpoint blobs.
"""
from psycopg_pool import AsyncConnectionPool

SETUP_SQL = """
CREATE TABLE IF NOT EXISTS chat_feedback (
    user_id text NOT NULL,
    conversation_id text NOT NULL,
    message_id text NOT NULL,
    rating smallint NOT NULL CHECK (rating IN (-1, 1)),
    comment text,
    question text,
    answer text,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, message_id)
)
"""

UPSERT_SQL = """
INSERT INTO chat_feedback
    (user_id, conversation_id, message_id, rating, comment, question, answer)
VALUES (%s, %s, %s, %s, %s, %s, %s)
ON CONFLICT (user_id, message_id) DO UPDATE SET
    rating = EXCLUDED.rating,
    comment = EXCLUDED.comment,
    created_at = now()
"""


class FeedbackStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(SETUP_SQL)

    async def save(
        self,
        *,
        user_id: str,
        conversation_id: str,
        message_id: str,
        rating: int,
        comment: str | None,
        question: str | None,
        answer: str | None,
    ) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(
                UPSERT_SQL,
                (user_id, conversation_id, message_id, rating, comment, question, answer),
            )

    async def export(self, since_days: int = 30) -> list[dict]:
        """Phase XII: rated turns for the annotation queue; no user ids leave."""
        async with self._pool.connection() as conn:
            cursor = await conn.execute(
                "SELECT rating, comment, question, answer, created_at FROM chat_feedback "
                "WHERE created_at > now() - make_interval(days => %s) ORDER BY created_at DESC",
                (since_days,),
            )
            columns = [c.name for c in cursor.description]
            return [dict(zip(columns, row)) for row in await cursor.fetchall()]
