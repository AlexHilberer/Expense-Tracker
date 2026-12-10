"""FastAPI app: API + built frontend (frontend/dist) + in-process worker thread."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from starlette.middleware.sessions import SessionMiddleware

from . import assistant, auth, exports, insights, markets, stats, taxonomy, worker
from .api import public, router
from .config import get_settings
from .db import SessionLocal

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
log = logging.getLogger('app')


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.resolved_storage().mkdir(parents=True, exist_ok=True)
    with SessionLocal() as db:
        log.info('taxonomy sync: %s', taxonomy.sync(db, settings.taxonomy_file))
        log.info('stores filed under markets: %s', markets.backfill(db))
    stop = threading.Event()
    thread = None
    if settings.worker_enabled:
        thread = threading.Thread(target=worker.loop, args=(stop,), name='worker', daemon=True)
        thread.start()
    yield
    stop.set()
    if thread:
        thread.join(timeout=5)


app = FastAPI(title='Expense Tracker', lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
settings = get_settings()
if settings.auth_enabled and len(settings.session_secret) < 32:
    raise RuntimeError('SESSION_SECRET (>= 32 chars) is required when OIDC_ISSUER is set')
app.add_middleware(SessionMiddleware, secret_key=settings.session_secret or 'dev-only-not-secret', max_age=14 * 86400,
                   same_site='lax', https_only=settings.oidc_redirect_uri.startswith('https://'))
app.include_router(auth.router)
app.include_router(public)
app.include_router(router)
app.include_router(stats.router)
app.include_router(exports.router)
app.include_router(insights.router)
app.include_router(assistant.router)
app.include_router(markets.router)

dist = get_settings().frontend_dist
if (dist / 'index.html').exists():
    app.mount('/assets', StaticFiles(directory=dist / 'assets'), name='assets')

    @app.get('/{path:path}', include_in_schema=False)
    def spa(path: str):
        f = (dist / path).resolve()
        if path and f.is_file() and dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(dist / 'index.html')
