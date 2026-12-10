"""Integration tests run against a separate database (DATABASE_URL with '_test' suffix, or TEST_DATABASE_URL).
External services (DocInt, LLM) are replaced by fakes: tests are free and deterministic."""
import os
import re

import pytest

from app.config import REPO_ROOT, Settings


def _test_url():
    if os.environ.get('TEST_DATABASE_URL'):
        return os.environ['TEST_DATABASE_URL']
    base = Settings().database_url
    return re.sub(r'/([^/?]+)(\?|$)', lambda m: f'/{m.group(1)}_test{m.group(2)}', base, count=1)


os.environ['DATABASE_URL'] = _test_url()
os.environ['WORKER_ENABLED'] = 'false'
for key in ('OIDC_ISSUER', 'OIDC_CLIENT_ID', 'OIDC_CLIENT_SECRET', 'OIDC_REDIRECT_URI', 'SESSION_SECRET'):
    os.environ[key] = ''  # the real .env must not turn login on


@pytest.fixture(scope='session')
def migrated(tmp_path_factory):
    os.environ['STORAGE_PATH'] = str(tmp_path_factory.mktemp('storage'))
    from app.config import get_settings
    get_settings.cache_clear()
    from alembic import command
    from alembic.config import Config
    cfg = Config(str(REPO_ROOT / 'backend' / 'alembic.ini'))
    cfg.set_main_option('script_location', str(REPO_ROOT / 'backend' / 'alembic'))
    command.downgrade(cfg, 'base')
    command.upgrade(cfg, 'head')
    yield


@pytest.fixture
def db(migrated):
    from sqlalchemy import text
    from app import taxonomy
    from app.config import get_settings
    from app.db import SessionLocal, engine
    with engine().begin() as c:
        c.execute(text('TRUNCATE uploads, documents, receipts, receipt_items, item_discounts, receipt_adjustments, '
                       'extraction_runs, product_aliases, products, stores, markets, jobs, ocr_cache, categories CASCADE'))
    s = SessionLocal()
    taxonomy.sync(s, get_settings().taxonomy_file)
    yield s
    s.close()


@pytest.fixture
def client(db):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture
def fakes(monkeypatch):
    """Fake extraction pipeline and LLM; tests tweak `fakes.receipt` and `fakes.chain` before uploading."""
    from app.extraction import llm, pipeline
    from tests.fakes import FakePipeline, explorer, fake_llm
    fp = FakePipeline()
    monkeypatch.setattr(pipeline, 'run', fp)
    monkeypatch.setattr(llm, 'structured', fake_llm)
    monkeypatch.setattr(llm, 'respond', explorer())
    return fp
