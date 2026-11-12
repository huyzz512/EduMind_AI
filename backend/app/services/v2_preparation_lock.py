"""Serialize paid preparation per identity, without locking queue rows during AI calls."""
from contextlib import contextmanager
from hashlib import sha256

from sqlalchemy import text
from sqlalchemy.orm import Session


class PreparationBusy(Exception):
    """Another worker is preparing this identity; defer without spending an attempt."""


@contextmanager
def preparation_lock(db: Session, cache_key: str):
    # SQLite is used only by offline tests. PostgreSQL owns production locks.
    if db.get_bind().dialect.name != "postgresql":
        yield
        return
    key = int.from_bytes(sha256(f"edumind:prepare:{cache_key}".encode()).digest()[:8],
                         byteorder="big", signed=True)
    # A separate connection keeps this session lock through repository commits.
    # PostgreSQL releases it if the worker process/connection dies.
    with db.get_bind().connect() as connection:
        try:
            acquired = connection.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
            connection.commit()
        except Exception:
            connection.invalidate()
            raise
        if not acquired:
            raise PreparationBusy()
        try:
            yield
        finally:
            try:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                connection.commit()
            except Exception:
                # Never return a still-locked connection to the pool.
                connection.invalidate()
                raise
