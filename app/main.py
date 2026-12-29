"""KrushiMitra API entrypoint: FastAPI app with routers, CORS, error handling
and production serving of the built React frontend (frontend/dist)."""
import logging
from pathlib import Path

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import config
from .database.connection import db, init_indexes, ping
from .middleware.error_handlers import RequestContextMiddleware, generic_exception_handler, validation_exception_handler
from .routers import (
    assistant,
    audit,
    auth as auth_router,
    customers,
    dashboard,
    expenses,
    inventory,
    products,
    purchases,
    reports,
    sales,
    suppliers,
    users,
)

logging.basicConfig(
    level=getattr(logging, config.LOG_LEVEL.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("krushimitra")

app = FastAPI(
    title="KrushiMitra API",
    description="Krushi Kendra Management System backend - inventory, purchases, sales, expenses and profit analytics.",
    version="1.0.0",
)

origins = config.CORS_ORIGINS
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if origins != ["*"] else ["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(RequestContextMiddleware)

app.add_exception_handler(RequestValidationError, validation_exception_handler)
app.add_exception_handler(Exception, generic_exception_handler)


@app.on_event("startup")
async def startup():
    reachable = await ping()
    if reachable:
        await init_indexes()
        logger.info("KrushiMitra API started - MongoDB connected (%s)", config.MONGODB_DB)
    else:
        logger.warning("KrushiMitra API started, but MongoDB is unreachable. Set MONGODB_URI.")


@app.get("/", include_in_schema=False)
async def root():
    # Single-URL production mode: the built SPA opens at http://localhost:8000.
    # When frontend/dist is absent (API-only deployment) keep the JSON banner.
    index_html = FRONTEND_DIST / "index.html"
    if index_html.is_file():
        return FileResponse(str(index_html), media_type="text/html")
    return {"app": "KrushiMitra API", "status": "running", "docs": "/docs"}


@app.get("/api/health", tags=["health"])
async def health():
    return {"status": "ok", "database": "connected" if await ping() else "unreachable"}


for module in (
    auth_router,
    users,
    products,
    inventory,
    purchases,
    sales,
    expenses,
    suppliers,
    customers,
    dashboard,
    reports,
    assistant,
    audit,
):
    app.include_router(module.router, prefix="/api")


# ---------------------------------------------------------------------------
# Production frontend serving (single URL: http://localhost:8000)
# ---------------------------------------------------------------------------
# frontend/dist is produced by `npm run build` in the frontend/ workspace.
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

if FRONTEND_DIST.is_dir():
    # Hashed Vite build assets are immutable - safe to cache and serve directly.
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        """Serve built SPA files and provide the React Router fallback.

        - /api/* paths are API territory: unknown ones must return JSON 404,
          never the SPA HTML, so client-side error handling keeps working.
        - Existing API routes and /docs, /openapi.json, /redoc are registered
          BEFORE this catch-all and therefore keep matching first.
        - Any other GET falls back to index.html so refreshing deep links such
          as /login, /products or /farmer/products/<id> works correctly.
        """
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        candidate = (FRONTEND_DIST / full_path).resolve()
        if (
            full_path
            and str(candidate).startswith(str(FRONTEND_DIST.resolve()))
            and candidate.is_file()
        ):
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"), media_type="text/html")
else:
    logger.warning(
        "frontend/dist not found at %s - serving API only. Run `npm run build` inside frontend/ "
        "to enable the single-URL production mode.",
        FRONTEND_DIST,
    )
