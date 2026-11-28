"""FastAPI application factory and Phase 1 entrypoint."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.config import Settings, get_default_settings
from app.db.database import init_db
from app.db.repository import DatasetRepository
from app.routers.analytics import router as analytics_router
from app.routers.cleaning import router as cleaning_router
from app.routers.customers import router as customers_router
from app.routers.datasets import router as datasets_router
from app.routers.ml import router as ml_router
from app.routers.reports import router as reports_router
from app.routers.validation import router as validation_router
from app.schemas.dataset import HealthResponse
from app.services.dataset_loader import DatasetError, DatasetLoaderService


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application instance."""
    resolved_settings = settings or get_default_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        resolved_settings.ensure_directories()
        init_db(resolved_settings.db_path)
        repo = DatasetRepository(resolved_settings.db_path)
        loader = DatasetLoaderService(resolved_settings, repo)
        # Auto-register raw dataset if the user already placed it in data/raw/
        try:
            loader.scan_and_register_raw(activate_if_none=True)
        except DatasetError:
            # Keep startup resilient if a malformed file sits in data/raw/
            pass
        yield

    app = FastAPI(
        title=resolved_settings.app_name,
        version=resolved_settings.app_version,
        description="Enterprise Telecom Customer Intelligence & Churn Analytics API",
        lifespan=lifespan,
    )
    app.state.settings = resolved_settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(DatasetError)
    async def dataset_error_handler(_: Request, exc: DatasetError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.message, "error_code": exc.error_code},
        )

    @app.get("/api/health", response_model=HealthResponse, tags=["Health"])
    def health_check(request: Request) -> HealthResponse:
        current_settings: Settings = request.app.state.settings
        repo = DatasetRepository(current_settings.db_path)
        tables = repo.list_table_names()
        active = repo.get_active()
        raw_default = repo.get_default_raw()
        return HealthResponse(
            status="ok",
            app_name=current_settings.app_name,
            version=current_settings.app_version,
            database_connected=len(tables) > 0,
            tables=tables,
            dataset_count=repo.count_datasets(),
            active_dataset_id=active["id"] if active else None,
            raw_dataset_available=raw_default is not None,
        )

    app.include_router(datasets_router)
    app.include_router(validation_router)
    app.include_router(cleaning_router)
    app.include_router(analytics_router)
    app.include_router(ml_router)
    app.include_router(customers_router)
    app.include_router(reports_router)
    return app


app = create_app()
