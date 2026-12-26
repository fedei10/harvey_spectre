"""Knowledge-gap signals from live chats. No user or conversation id is stored."""
from psycopg_pool import AsyncConnectionPool

SETUP_SQL = """
CREATE TABLE IF NOT EXISTS chat_gap_signals (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    signal text NOT NULL,
    law text NOT NULL DEFAULT '',
    question text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now()
)
"""


class SignalStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(SETUP_SQL)

    async def save(self, question: str, signals: list[tuple[str, str]]) -> None:
        async with self._pool.connection() as conn:
            for signal, law in signals:
                await conn.execute("INSERT INTO chat_gap_signals (signal, law, question) VALUES (%s, %s, %s)",
                                   (signal, law, question[:500]))

    async def after(self, last_id: int) -> list[tuple[int, str, str, str]]:
        async with self._pool.connection() as conn:
            cursor = await conn.execute("SELECT id, signal, law, question FROM chat_gap_signals "
                                        "WHERE id > %s ORDER BY id", (last_id,))
            return await cursor.fetchall()
