import logging
import time
from contextlib import contextmanager

import psycopg
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from .config import get_settings

log = logging.getLogger('db')
OUTAGE_CHECKS = 10
OUTAGE_PAUSE_SECONDS = 60.0


class Base(DeclarativeBase):
    pass


_engine = None
_Session = None


def engine():
    global _engine, _Session
    if _engine is None:
        _engine = create_engine(get_settings().database_url, pool_pre_ping=True)
        _Session = sessionmaker(_engine, expire_on_commit=False)
    return _engine


def SessionLocal():
    engine()
    return _Session()


@contextmanager
def session_scope():
    s = SessionLocal()
    try:
        yield s
        s.commit()
    except Exception:
        s.rollback()
        raise
    finally:
        s.close()


def get_db():
    """FastAPI dependency."""
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


def is_outage(error: BaseException) -> bool:
    """The connection broke or the server is restarting, which a later try can survive."""
    if not isinstance(error, DBAPIError):
        return False
    orig = error.orig
    restarting = ('57P01', '57P02', '57P03')  # admin shutdown, crash shutdown, cannot connect now
    lost = isinstance(orig, psycopg.OperationalError) and (orig.sqlstate is None or orig.sqlstate in restarting or orig.sqlstate.startswith('08'))
    return error.connection_invalidated or lost


def wait_for_db(checks: int = OUTAGE_CHECKS, pause: float = OUTAGE_PAUSE_SECONDS) -> None:
    """Looks once a minute whether the database answers again. Raises the last error when it never does."""
    for check in range(1, checks + 1):
        try:
            with engine().connect() as connection:
                connection.execute(text('SELECT 1'))
            return
        except DBAPIError as e:
            log.warning('database not reachable, check %d of %d: %s', check, checks, str(e.orig).strip()[:200])
            if check == checks:
                raise
            time.sleep(pause)


def recover(db, checks: int = OUTAGE_CHECKS, pause: float = OUTAGE_PAUSE_SECONDS) -> None:
    """Drops the broken transaction of the session and waits until the database is back."""
    try:
        db.rollback()
    except DBAPIError:
        db.invalidate()
    wait_for_db(checks, pause)


def retry_on_outage(db, action, *, attempts: int = OUTAGE_CHECKS, pause: float = OUTAGE_PAUSE_SECONDS):
    """Runs `action` again after a database outage. It must start from scratch each time, as the rollback undoes what it did."""
    for attempt in range(1, attempts + 1):
        try:
            return action()
        except Exception as e:
            if not is_outage(e) or attempt == attempts:
                raise
            log.warning('database connection lost, waiting for it: %s', str(e.orig).strip()[:200])
            recover(db, attempts, pause)
