"""ORM metadata. Existing session imports are resolved only on demand."""
from sqlalchemy.orm import DeclarativeBase

from app.db.session import get_db, get_engine, get_session_factory


class Base(DeclarativeBase):
    pass


def __getattr__(name):
    if name == "SessionLocal":
        return get_session_factory()
    if name == "engine":
        return get_engine()
    raise AttributeError(name)
