"""Onboarding answers, one row per Clerk user, in the checkpoint pool.

Name and e-mail stay in Clerk; only the Clerk user ID links the two.
"""
from psycopg_pool import AsyncConnectionPool

SETUP_SQL = """
CREATE TABLE IF NOT EXISTS user_profiles (
    user_id text PRIMARY KEY,
    profile text NOT NULL,
    study_level text,
    goals text[] NOT NULL DEFAULT '{}',
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now()
)
"""

UPSERT_SQL = """
INSERT INTO user_profiles (user_id, profile, study_level, goals)
VALUES (%s, %s, %s, %s)
ON CONFLICT (user_id) DO UPDATE SET
    profile = EXCLUDED.profile,
    study_level = EXCLUDED.study_level,
    goals = EXCLUDED.goals,
    updated_at = now()
"""


class ProfileStore:
    def __init__(self, pool: AsyncConnectionPool) -> None:
        self._pool = pool

    async def setup(self) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(SETUP_SQL)

    async def save(self, *, user_id: str, profile: str, study_level: str | None, goals: list[str]) -> None:
        async with self._pool.connection() as conn:
            await conn.execute(UPSERT_SQL, (user_id, profile, study_level, goals))
