from functools import lru_cache

from pydantic import SecretStr
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.data_config import FileSettings


class DatabaseSettings(FileSettings):
    DATABASE_URL: SecretStr


@lru_cache(maxsize=1)
def get_engine():
    url = DatabaseSettings().DATABASE_URL.get_secret_value()
    return create_engine(url, pool_pre_ping=True)


@lru_cache(maxsize=1)
def get_session_factory():
    return sessionmaker(autocommit=False, autoflush=False, bind=get_engine())


def get_db():
    factory = get_session_factory()
    with factory() as session:
        yield session
