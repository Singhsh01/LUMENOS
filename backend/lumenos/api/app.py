import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .. import __version__
from ..config import get_settings
from ..db import get_engine
from ..errors import LumenosError
from ..worker import Worker
from .routes import router

log = logging.getLogger("lumenos.api")


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker = Worker() if get_settings().embedded_worker else None
    thread = worker.start() if worker else None
    yield
    if worker:
        worker.stop.set()
        thread.join(timeout=5)


def create_app() -> FastAPI:
    app = FastAPI(title="LUMENOS", version=__version__, lifespan=lifespan,
                  description="Creative Intelligence Operating System: context, memory, routing and provenance.")

    @app.exception_handler(LumenosError)
    def known(request: Request, exc: LumenosError):
        return JSONResponse({"error": {"code": exc.code, "message": exc.message, "details": exc.details}}, exc.status)

    @app.exception_handler(Exception)
    def unknown(request: Request, exc: Exception):
        log.exception("unhandled error on %s %s", request.method, request.url.path)
        return JSONResponse({"error": {"code": "internal", "message": "Something went wrong on the server. The log has the details."}}, 500)

    @app.get("/api/health", tags=["system"])
    def health():
        with get_engine().connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "ok", "version": __version__, "database": get_engine().dialect.name}

    app.include_router(router)
    return app


app = create_app()
