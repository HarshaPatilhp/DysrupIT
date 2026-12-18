from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import (
    audit,
    auth,
    custody,
    dashboard,
    evaluation,
    evidence,
    forensiclens,
    forensics,
    intelligence,
    investigations,
    osint,
    reports,
    users,
)
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.resolved_storage_root.mkdir(parents=True, exist_ok=True)
    # Ensure schema exists if launched directly; migrations are managed via Alembic
    Base.metadata.create_all(bind=engine)
    if settings.SEED_DEMO_DATA:
        db = SessionLocal()
        try:
            seed_database(db)
        finally:
            db.close()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.APP_NAME,
        description=(
            "Central Investigation Engine integrating Digital Forensics (SHA-256 integrity, "
            "safe metadata extraction, append-only Chain of Custody) and Open Source Intelligence "
            "(provider-based public discovery and source traceability)."
        ),
        version="1.0.0",
        docs_url="/api/docs",
        redoc_url="/api/redoc",
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(auth.router)
    app.include_router(users.router)
    app.include_router(investigations.router)
    app.include_router(evidence.router)
    app.include_router(forensics.router)
    app.include_router(forensiclens.router)
    app.include_router(custody.router)
    app.include_router(osint.router)
    app.include_router(intelligence.router)
    app.include_router(evaluation.router)
    app.include_router(reports.router)
    app.include_router(dashboard.router)
    app.include_router(audit.router)

    @app.get("/api/health", tags=["Health"])
    def health_check():
        return {"status": "ok", "service": "toi-platform", "version": "1.0.0"}

    return app


app = create_app()
