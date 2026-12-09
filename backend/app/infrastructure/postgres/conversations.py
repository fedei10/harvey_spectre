"""Per-user conversation index, stored next to LangGraph checkpoints.

Checkpoints hold the messages; this table only lists a user's threads with
a title, so the history sidebar follows the user across devices without
scanning checkpoint blobs.
"""
from psycopg_pool import AsyncConnectionPool

TITLE_LENGTH = 80

SETUP_SQL = (
    """
CREATE TABLE IF NOT EXISTS chat_conversations (
    user_id text NOT NULL,
    conversation_id text NOT NULL,
    title text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, conversation_id)
);
""",
    """
CREATE INDEX IF NOT EXISTS chat_conversations_recent
    ON chat_conversations (user_id, updated_at DESC)
""",
)

# The first question names the conversation; later turns only bump it.
TOUCH_SQL = """
INSERT INTO chat_conversations (user_id, conversation_id, title)
VALUES (%s, %s, %s)
ON CONFLICT (user_id, conversation_id) DO UPDATE SET updated_at = now()
"""

LIST_SQL = """
SELECT conversation_id, title, updated_at FROM chat_conversations
WHERE user_id = %s ORDER BY updated_at DESC LIMIT %s
"""

RENAME_SQL = """
UPDATE chat_conversations SET title = %s
WHERE user_id = %s AND conversation_id = %s
"""

REMOVE_SQL = """
DELETE FROM chat_conversations WHERE user_id = %s AND conversation_id = %s
"""


def title_from(message: str) -> str:
    return " ".join(message.split())[:TITLE_LENGTH]


class ConversationStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            for statement in SETUP_SQL:
                await conn.execute(statement)

    async def touch(self, *, user_id: str, conversation_id: str, message: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(TOUCH_SQL, (user_id, conversation_id, title_from(message)))

    async def list(self, *, user_id: str, limit: int = 100) -> list[dict]:
        async with self._pool.connection() as conn:
            cursor = await conn.execute(LIST_SQL, (user_id, limit))
            rows = await cursor.fetchall()
        return [
            {"conversation_id": cid, "title": title, "updated_at": updated}
            for cid, title, updated in rows
        ]

    async def rename(self, *, user_id: str, conversation_id: str, title: str) -> bool:
        async with self._pool.connection() as conn:
            cursor = await conn.execute(
                RENAME_SQL, (title_from(title), user_id, conversation_id)
            )
            return cursor.rowcount > 0

    async def remove(self, *, user_id: str, conversation_id: str) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(REMOVE_SQL, (user_id, conversation_id))
