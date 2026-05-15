"""PatentBridge FastAPI application entry point."""

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import entities, patents, matches, deals
from app.config import get_settings

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan: startup / shutdown hooks."""
    # On startup: nothing to do (DB migrations are handled by Alembic separately)
    yield
    # On shutdown: dispose connection pools
    from app.database import engine
    await engine.dispose()


app = FastAPI(
    title="PatentBridge",
    description=(
        "Patent IP Marketplace Platform — connect patent holders with buyers, "
        "licensees, and collaborators using AI-powered matching."
    ),
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler for unhandled errors
@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected internal error occurred."},
    )


# Register routers
API_PREFIX = "/api/v1"

app.include_router(entities.router, prefix=API_PREFIX)
app.include_router(patents.router, prefix=API_PREFIX)
app.include_router(matches.router, prefix=API_PREFIX)
app.include_router(deals.router, prefix=API_PREFIX)


@app.get("/health", tags=["Health"])
async def health_check():
    """Liveness probe."""
    return {"status": "ok", "version": "1.0.0"}
