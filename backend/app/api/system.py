from app.api.auth import require_admin
from fastapi import Depends, APIRouter

from app.api.v1 import health
from app.infrastructure.postgres.connection import test_postgres_connection
from app.infrastructure.redis.client import test_redis_connection

router = APIRouter()


@router.get("/test", dependencies=[Depends(require_admin)])
def test_connections():
    return {
        "groq_chat": health.check_groq_connection()["status"],
        "redis": test_redis_connection(),
        "postgres": test_postgres_connection(),
    }


@router.get("/")
async def read_root():
    return {"message": "Welcome to My FastAPI Application!"}
