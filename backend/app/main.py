"""FastAPI app: API + built frontend (frontend/dist) + in-process worker thread."""
import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import exports, insights, stats, taxonomy, worker
from .api import router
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
    stop = threading.Event()
    thread = None
    if settings.worker_enabled:
        thread = threading.Thread(target=worker.loop, args=(stop,), name='worker', daemon=True)
        thread.start()
    yield
    stop.set()
    if thread:
        thread.join(timeout=5)


app = FastAPI(title='Expense Tracker', lifespan=lifespan)
app.include_router(router)
app.include_router(stats.router)
app.include_router(exports.router)
app.include_router(insights.router)

dist = get_settings().frontend_dist
if (dist / 'index.html').exists():
    app.mount('/assets', StaticFiles(directory=dist / 'assets'), name='assets')

    @app.get('/{path:path}', include_in_schema=False)
    def spa(path: str):
        f = (dist / path).resolve()
        if path and f.is_file() and dist.resolve() in f.parents:
            return FileResponse(f)
        return FileResponse(dist / 'index.html')
