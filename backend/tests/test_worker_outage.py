import psycopg
import pytest
from sqlalchemy.exc import IntegrityError, OperationalError

from app import db as database
from app import services, worker
from app.models import Job


def outage():
    return OperationalError('SELECT 1', {}, psycopg.OperationalError('consuming input failed: server closed the connection unexpectedly'))


class Session:
    def __init__(self):
        self.rollbacks = 0

    def rollback(self):
        self.rollbacks += 1


@pytest.fixture
def waited(monkeypatch):
    """Counts the waits for the database instead of making them."""
    calls = []
    monkeypatch.setattr(database, 'wait_for_db', lambda checks=10, pause=60.0: calls.append((checks, pause)))
    monkeypatch.setattr(worker, 'wait_for_db', lambda: calls.append('worker'))
    return calls


def test_only_a_lost_connection_or_a_restarting_server_counts_as_an_outage():
    assert database.is_outage(outage())
    assert not database.is_outage(OperationalError('x', {}, psycopg.errors.DeadlockDetected('deadlock')))
    assert not database.is_outage(IntegrityError('x', {}, psycopg.errors.UniqueViolation('duplicate')))
    assert not database.is_outage(ValueError('no database involved'))


def test_an_action_is_done_again_once_the_database_is_back(waited):
    db, calls = Session(), []

    def action():
        calls.append(1)
        if len(calls) < 3:
            raise outage()
        return 'done'

    assert database.retry_on_outage(db, action) == 'done'
    assert len(calls) == 3 and db.rollbacks == 2 and len(waited) == 2


def test_an_action_that_keeps_failing_ends_with_the_error(waited):
    with pytest.raises(OperationalError):
        database.retry_on_outage(Session(), lambda: (_ for _ in ()).throw(outage()), attempts=3)
    assert len(waited) == 2


def test_other_errors_are_not_retried(waited):
    with pytest.raises(ValueError):
        database.retry_on_outage(Session(), lambda: (_ for _ in ()).throw(ValueError('bug')))
    assert waited == []


def test_waiting_for_the_database_checks_once_a_minute_up_to_ten_times(monkeypatch):
    sleeps, tries = [], []
    monkeypatch.setattr(database.time, 'sleep', sleeps.append)

    def connect():
        tries.append(1)
        raise outage()

    monkeypatch.setattr(database, 'engine', lambda: type('E', (), {'connect': staticmethod(connect)}))
    with pytest.raises(OperationalError):
        database.wait_for_db()
    assert len(tries) == 10 and sleeps == [60.0] * 9


def test_a_job_goes_back_to_the_queue_when_the_database_fails_under_it(db, monkeypatch, waited):
    db.add(Job(kind='match', payload={'receipt_id': 1}, status='queued', attempts=0))
    db.commit()

    def lost(*args):
        raise outage()

    monkeypatch.setattr(services, 'run_matching', lost)
    assert worker.run_one() is True
    db.expire_all()
    job = db.query(Job).one()
    assert (job.status, job.attempts, job.error) == ('queued', 0, None)
    assert 'worker' in waited
