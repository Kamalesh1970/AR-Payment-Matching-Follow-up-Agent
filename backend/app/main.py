import logging
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api import (
    admin,
    audit,
    auth,
    erp,
    feeds,
    followups,
    fx,
    imports,
    invoices,
    ml,
    suggestions,
    transactions,
)
from app.config import Settings, get_settings, validate_production_settings
from app.db import SessionLocal, engine, get_db
from app.exceptions import register_exception_handlers
from app.seed.data import seed_demo_if_empty

logger = logging.getLogger("remit.startup")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = getattr(app.state, "settings", None) or get_settings()
    if settings.environment != "production":
        import app.models  # noqa: F401
        from app.db import Base

        Base.metadata.create_all(bind=engine)

    if settings.seed_demo_data:
        with SessionLocal() as db:
            counts = seed_demo_if_empty(db)
            if counts is not None:
                logger.info("Seeded demo data on startup: %s", counts)
            else:
                logger.info("Skipped startup demo seed: database already populated")
    yield


def create_app(override_settings: Settings | None = None) -> FastAPI:
    settings = override_settings or get_settings()
    validate_production_settings(settings)
    app = FastAPI(
        title="Remit AR Agent API",
        version="1.0.0",
        description="Deterministic Accounts Receivable payment matching and follow-up agent.",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    register_exception_handlers(app)

    @app.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/health/ready", tags=["system"], response_model=None)
    def health_ready(db: Session = Depends(get_db)) -> dict[str, str] | JSONResponse:
        try:
            db.execute(text("SELECT 1"))
            return {"status": "ready"}
        except Exception as exc:
            return JSONResponse(
                status_code=503,
                content={
                    "code": "DB_UNAVAILABLE",
                    "message": "Database is unreachable",
                    "details": {"error": str(exc)},
                },
            )

    prefix = "/api/v1"
    app.include_router(auth.router, prefix=prefix)
    app.include_router(transactions.router, prefix=prefix)
    app.include_router(suggestions.router, prefix=prefix)
    app.include_router(invoices.router, prefix=prefix)
    app.include_router(followups.router, prefix=prefix)
    app.include_router(imports.router, prefix=prefix)
    app.include_router(audit.router, prefix=prefix)
    app.include_router(fx.router, prefix=prefix)
    app.include_router(feeds.router, prefix=prefix)
    app.include_router(erp.router, prefix=prefix)
    app.include_router(ml.router, prefix=prefix)
    app.include_router(admin.router, prefix=prefix)

    return app


app = create_app()
