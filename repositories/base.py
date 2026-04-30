import sqlite3
from abc import ABC


class BaseRepository(ABC):
    """Owns the DB connection for one request/operation scope."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
