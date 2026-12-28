"""FastAPI entry point."""
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from app.api.workflow import Workspace, cases, router as workflow
from app.api.status import router
from app.config import ROOT, Settings
from fastapi.staticfiles import StaticFiles
from app.database import initialize


def create_app(settings: Settings | None = None) -> FastAPI:
    """Allow tests to use a temporary database."""
    @asynccontextmanager
    async def lifespan(server: FastAPI) -> AsyncIterator[None]:
        config = settings or Settings()
        server.state.db = initialize(config)
        try:
            server.state.work = Workspace(server.state.db, config)
            yield
        finally:
            server.state.db.engine.dispose()

    server = FastAPI(title="MosaicGuard", lifespan=lifespan)
    server.include_router(router)
    server.include_router(workflow)
    server.include_router(cases, include_in_schema=False)

    @server.exception_handler(ValueError)
    async def invalid(request: Request, error: ValueError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(error).splitlines()[0]})

    @server.middleware("http")
    async def private(request: Request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    build = ROOT.parent / "frontend" / "dist"
    if build.is_dir():
        server.mount("/", StaticFiles(directory=build, html=True), name="workspace")
    return server


app = create_app()
