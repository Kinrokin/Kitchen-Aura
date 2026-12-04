# Location: backend/main.py (FINAL PURIFIED VERSION)

# --- 1. IMMEDIATE IMPORTS (Required for Path Fix) ---
import sys
import os
import asyncio
import logging
import structlog
# --- CRITICAL FIX: Ensure the project root ('/app') is in the path ---
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
# ----------------------------------------------------------------------

# --- 2. STANDARD & THIRD-PARTY IMPORTS ---
import opentelemetry.trace
from typing import Callable, Any, Dict, List, Union, Optional
from fastapi.encoders import jsonable_encoder
from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from opentelemetry import trace, metrics
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.sdk.resources import Resource 
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded
from fastapi.middleware.cors import CORSMiddleware 

# Import our kitchen components
from backend.api.api.routes import auth, users, inventory
# DO NOT IMPORT pillar1_router here. It is lazy-loaded.

from backend.database import AsyncSessionLocal
from backend.repositories import RefreshTokenRepository
from backend.services.exceptions import ItemNotFoundError, InvalidStateError, ServiceError
from backend.config import settings

# --- FIX 1: Import limiter from isolated utility file ---
from backend.utils.limiter import limiter

# --- FIX 2: Import monitoring setup from its new, isolated service file ---
from backend.services.telemetry_service import configure_kitchen_monitoring

# --- 3. LOGGER INITIALIZATION ---
logger = structlog.get_logger(__name__)

# --- The Kitchen Journal Setup (Logging & Observability) ---

def configure_kitchen_journaling() -> None:
    """Sets up structured logging and OpenTelemetry tracing/metrics correlation."""

    def add_opentelemetry_data(
        logger: Any, method_name: str, event_dict: Dict[str, Any]
    ) -> Dict[str, Any]:
        span = opentelemetry.trace.get_current_span()
        if span != opentelemetry.trace.INVALID_SPAN:
            context = span.get_span_context()
            event_dict["trace_id"] = f"0x{context.trace_id:x}"
            event_dict["span_id"] = f"0x{context.span_id:x}"
        return event_dict

    structlog.configure(
        processors=[
            add_opentelemetry_data,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.stdlib.ProcessorFormatter.wrap_for_formatter,
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )

    formatter = structlog.stdlib.ProcessorFormatter(
        processor=structlog.processors.JSONRenderer(),
        foreign_pre_chain=[
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso"),
        ],
    )

    handler = logging.StreamHandler()
    handler.setFormatter(formatter)

    root_logger = logging.getLogger()
    if root_logger.hasHandlers():
        root_logger.handlers.clear()

    root_logger.addHandler(handler)
    root_logger.setLevel(logging.INFO)

    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("alembic").setLevel(logging.INFO)


# --- Background Janitor Task (Cleans up expired tokens) ---
async def run_janitor_duty() -> None:
    logger.info("🧹 Starting background janitor duty (token cleanup)...")
    while True:
        try:
            async with AsyncSessionLocal() as session: 
                token_pantry = RefreshTokenRepository(session=session)
                deleted_count = await token_pantry.cleanup_expired()
                await session.commit()
                if deleted_count > 0:
                    logger.info(
                        "🧹 Janitor duty complete.",
                        expired_tokens_cleaned=deleted_count
                    )
        except Exception as e:
            logger.error("🧹 Janitor duty encountered an issue.", exc_info=e)
        
        # Run daily
        await asyncio.sleep(60 * 60 * 24)

# --- The Main Kitchen App Factory ---

def create_kitchen_app() -> FastAPI:
    """Builds and configures the FastAPI application."""

    configure_kitchen_journaling()
    configure_kitchen_monitoring() 

    app = FastAPI(
        title="Kitchen Aura API",
        description="A cozy API for managing your digital pantry.",
        version="1.0.0",
        openapi_tags=[
            {"name": "Authentication", "description": "Login, logout, refresh kitchen passes."},
            {"name": "Chefs", "description": "Manage chef accounts."},
            {"name": "Pantry", "description": "Operations for managing pantry ingredients."},
            {"name": "Pillar 1 - Ingestion", "description": "Data ingestion and processing."},
            {"name": "Monitoring", "description": "Health checks."},
        ]
    )

    # --- CORS Middleware ---
    origins = [
        "http://localhost:8000", 
        "http://localhost",
        "http://127.0.0.1:8000",
    ]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.state.limiter = limiter 

    # --- Startup & Shutdown Events ---
    @app.on_event("startup")
    async def on_startup() -> None:
        logger.info("🔥 Kitchen is firing up...")
        asyncio.create_task(run_janitor_duty())

    # --- Exception Handling ---
    class ProblemDetail(BaseModel):
        type: str = Field(default="about:blank", description="A URI reference that identifies the problem type.")
        title: str = Field(..., description="A short, human-readable summary of the problem type.")
        status: int = Field(..., description="The HTTP status code.")
        detail: Union[str, List[Any], Dict[str, Any]] = Field(..., description="A human-readable explanation specific to this occurrence of the problem.")
        instance: str = Field(..., description="A URI reference that identifies the specific occurrence of the problem.")

    @app.exception_handler(RateLimitExceeded)
    async def handle_rate_limit_exceeded(
        request: Request, exc: RateLimitExceeded
    ) -> JSONResponse:
        logger.warning("guest.rate_limited", path=request.url.path, client=request.client.host if request.client else "unknown")
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Rate limit exceeded. Try again later."}
        )


    @app.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse:
        problem = ProblemDetail(
            title=str(exc.detail),
            status=exc.status_code,
            detail=exc.detail,
            instance=str(request.url)
        )
        return JSONResponse(
            status_code=exc.status_code,
            content=jsonable_encoder(problem)
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        problem = ProblemDetail(
            title="Validation Error",
            status=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=exc.errors(),
            instance=str(request.url)
        )
        logger.warning("request.validation.failed", errors=exc.errors(), path=str(request.url))
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content=jsonable_encoder(problem)
        )

    @app.exception_handler(ItemNotFoundError)
    async def item_not_found_handler(
        request: Request, exc: ItemNotFoundError
    ) -> JSONResponse:
        problem = ProblemDetail(
            title="Ingredient Not Found",
            status=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
            instance=str(request.url)
        )
        return JSONResponse(
            status_code=status.HTTP_404_NOT_FOUND,
            content=jsonable_encoder(problem)
        )

    @app.exception_handler(InvalidStateError)
    async def invalid_state_handler(
        request: Request, exc: InvalidStateError
    ) -> JSONResponse:
        problem = ProblemDetail(
            title="Ingredient Status Conflict",
            status=status.HTTP_409_CONFLICT,
            detail=str(exc),
            instance=str(request.url)
        )
        return JSONResponse(
            status_code=status.HTTP_409_CONFLICT,
            content=jsonable_encoder(problem)
        )

    @app.exception_handler(ServiceError)
    async def base_service_error_handler(
        request: Request, exc: ServiceError
    ) -> JSONResponse:
        logger.error("service.error.unhandled", detail=str(exc), path=str(request.url), exc_info=True)
        problem = ProblemDetail(
            title="Service Failed",
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="A required service operation failed internally.",
            instance=str(request.url)
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=jsonable_encoder(problem)
        )


    @app.exception_handler(Exception)
    async def global_exception_handler(
        request: Request, exc: Exception
    ) -> JSONResponse:
        logger.error(
            "🔥 unhandled_kitchen_mishap",
            exc_info=True,
            request_url=str(request.url),
            client=request.client.host if request.client else "unknown"
        )
        problem = ProblemDetail(
            title="Internal Server Error",
            status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected mishap occurred in the kitchen. We're cleaning it up!",
            instance=str(request.url)
        )
        return JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=jsonable_encoder(problem),
        )

    # --- Automatic Kitchen Monitoring (Tracing Middleware) ---
    FastAPIInstrumentor.instrument_app(app)

    # --- Setting Up the Service Counters (Routers) ---
    app.include_router(
        auth.router,
        prefix="/api/v1/tokens",
        tags=["Authentication"]
    )
    app.include_router(
        users.router,
        prefix="/api/v1/chefs",
        tags=["Chefs"]
    )
    app.include_router(
        inventory.router,
        prefix="/api/v1/pantry",
        tags=["Pantry"]
    )
    
    # --- PILLAR 1 ROUTER (LAZY LOADED) ---
    from backend.pillar1 import router as pillar1_router 
    app.include_router(
        pillar1_router.router,
        tags=["Pillar 1 - Ingestion"] 
    )
    # -----------------------------

    # --- Quick Health Check Endpoint ---
    @app.get("/health", tags=["Monitoring"], summary="Check if the kitchen is open")
    def health_check() -> Dict[str, str]:
        """A simple check to see if the API service is running."""
        logger.info("health_check.called", service="monitoring")
        return {"status": "ok"}

    return app

# Create the main app instance
app = create_kitchen_app()
