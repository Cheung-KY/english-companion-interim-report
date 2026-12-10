"""FastAPI application factory.  Run from the backend/ folder:

    uvicorn app.api.main:create_app --factory --reload
"""
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Query, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.api.routes import build_router
from app.content.search import search_tasks
from app.core.config import Settings, load_settings
from app.core.errors import AppError, NotFound
from app.services.companion import VERSION, Companion


class Site(StaticFiles):
    """The frontend files. An unknown page gets the styled web/404.html with a real 404 status."""

    async def get_response(self, path: str, scope):
        try:
            return await super().get_response(path, scope)
        except StarletteHTTPException as exc:
            page = Path(self.directory) / "404.html"
            if exc.status_code == 404 and page.is_file():
                return FileResponse(page, status_code=404)
            raise


def create_app(settings: Settings | None = None, companion: Companion | None = None) -> FastAPI:
    settings = settings or load_settings()
    comp = companion or Companion(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        comp.bootstrap()  # import the curated corpus and build the first index if needed
        yield

    app = FastAPI(title="English Learning Companion", version=VERSION, lifespan=lifespan)
    app.state.companion = comp

    @app.exception_handler(AppError)
    async def app_error(_: Request, exc: AppError):
        return JSONResponse(status_code=exc.status,
                            content={"error": {"code": exc.code, "message": exc.message, "details": exc.details}})

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError):
        msg = "; ".join(f"{'.'.join(str(p) for p in e['loc'][1:])}: {e['msg']}" for e in exc.errors())
        return JSONResponse(status_code=422, content={"error": {"code": "validation_error", "message": msg, "details": None}})

    @app.get("/.well-known/appspecific/com.chrome.devtools.json", include_in_schema=False)
    def chrome_devtools_probe():
        # Chrome DevTools asks for this file whenever DevTools is open. Answer quietly instead of logging a 404.
        return Response(status_code=204)

    # Keyword search over the learning tasks (title, purpose, words and text; never the answers).
    # Registered BEFORE the router so that "search" is not read as a task id by GET /api/v1/tasks/{item_id}.
    # Available as /api/v1/tasks/search (like every other API route) and as /api/tasks/search.
    @app.get("/api/v1/tasks/search", include_in_schema=False)
    @app.get("/api/tasks/search")
    def search_task_content(q: str = Query("", description="Words to search for"),
                            limit: int = Query(20, ge=1, le=50),
                            include_unapproved: bool = False):
        # Learners only ever see approved tasks, so the default is approved only. The Library page asks for all
        # of them so that a teacher can find a task before approving it.
        rows = comp.db.list_content_items(approved=None if include_unapproved else True, with_payload=True)
        return search_tasks(rows, q, limit)

    app.include_router(build_router(comp), prefix="/api/v1")

    # Any other /api/... URL is a mistake in an API call. Answer with JSON, so it never falls through to the
    # frontend (which would answer with the HTML 404 page). Real API routes above match first.
    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def unknown_api_route(path: str):
        raise NotFound(f"There is no API route called /api/{path}.")
    app.mount("/", Site(directory=settings.web_dir, html=True), name="web")  # frontend, after API routes
    return app
