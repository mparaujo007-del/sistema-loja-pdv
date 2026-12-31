"""SQLite engine, model metadata and one session per request."""

import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path

from sqlalchemy import URL, MetaData, create_engine, event
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

BACKEND_DIR = Path(__file__).resolve().parents[1]
PROJECT_DIR = BACKEND_DIR.parent
DATABASE_PATH = BACKEND_DIR / os.getenv("STORE_DB_PATH", "data/store.sqlite3")


class Base(DeclarativeBase):
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_name)s",
            "uq": "uq_%(table_name)s_%(column_0_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


def build_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    db_engine = create_engine(
        URL.create("sqlite+pysqlite", database=str(path)),
        connect_args={"check_same_thread": False, "timeout": 10.0},
    )

    @event.listens_for(db_engine, "connect")
    def configure_connection(connection: sqlite3.Connection, record: object) -> None:
        # Explicit transaction control also covers SELECT and DDL on Python 3.11.
        connection.isolation_level = None
        connection.execute("PRAGMA foreign_keys = ON")

    @event.listens_for(db_engine, "begin")
    def start_transaction(connection: Connection) -> None:
        connection.exec_driver_sql("BEGIN")

    return db_engine


engine = build_engine(DATABASE_PATH)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=True)


def get_db() -> Iterator[Session]:
    """Services choose the commit boundary. Closing rolls back unfinished work."""
    with SessionLocal() as session:
        yield session
