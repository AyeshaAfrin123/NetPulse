import re
import time
import traceback
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import uuid4

import structlog
from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse
from starlette.middleware.base import RequestResponseEndpoint

from app.db import models
from app.config import CORS_ORIGINS
from app.db.database import Base, engine
from app.logging_config import configure_logging
from app.routes.alerts import router as alerts_router
from app.routes.analytics import router as analytics_router
from app.routes.auth import router as auth_router
from app.routes.devices import router as devices_router
from app.routes.health import router as health_router
from app.services.device_service import DeviceAlreadyExistsError, DeviceNotFoundError

_SAFE_REQUEST_ID = re.compile(r"[A-Za-z0-9_-]{1,64}")
logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    configure_logging()
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(title="NetPulse", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_methods=["GET", "POST", "PATCH", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID"],
)

_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
}


@app.middleware("http")
async def request_id_middleware(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    structlog.contextvars.clear_contextvars()
    started = time.perf_counter()
    supplied_request_id = request.headers.get("X-Request-ID")
    request_id = (
        supplied_request_id
        if supplied_request_id is not None
        and _SAFE_REQUEST_ID.fullmatch(supplied_request_id)
        else uuid4().hex
    )
    request.state.request_id = request_id

    status_code = 500
    try:
        structlog.contextvars.bind_contextvars(request_id=request_id)
        response = await call_next(request)
        status_code = response.status_code
        response.headers["X-Request-ID"] = request_id
        response.headers.update(_SECURITY_HEADERS)
        return response
    except Exception as error:
        # Exclude exception messages and source lines, which can contain secrets.
        stack = "".join(
            f'  File "{frame.f_code.co_filename}", line {line}, '
            f"in {frame.f_code.co_name}\n"
            for frame, line in traceback.walk_tb(error.__traceback__)
        )
        logger.exception(
            "request_failed",
            error_type=type(error).__name__,
            stack_trace=stack,
            exc_info=False,
        )
        raise
    finally:
        try:
            route = request.scope.get("route")
            logger.info(
                "request_completed",
                method=request.method,
                path=getattr(route, "path", request.url.path),
                status_code=status_code,
                duration_ms=(time.perf_counter() - started) * 1000,
            )
        finally:
            structlog.contextvars.clear_contextvars()


@app.exception_handler(Exception)
async def unexpected_error_handler(request: Request, error: Exception) -> Response:
    request_id = getattr(request.state, "request_id", None)
    headers = dict(_SECURITY_HEADERS)
    if request_id:
        headers["X-Request-ID"] = request_id
    return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_error_handler(request: Request, error: RequestValidationError) -> Response:
    if request.url.path == "/auth/login":
        return JSONResponse(status_code=422, content={"detail": "Invalid login request"})
    return await request_validation_exception_handler(request, error)


@app.exception_handler(DeviceAlreadyExistsError)
async def device_already_exists_handler(
    request: Request, error: DeviceAlreadyExistsError
) -> JSONResponse:
    logger.warning(
        "device_request_error",
        error_type=type(error).__name__,
        device_id=(
            error.device_id
            if _SAFE_REQUEST_ID.fullmatch(error.device_id)
            else "[invalid]"
        ),
    )
    return JSONResponse(status_code=409, content={"detail": str(error)})


@app.exception_handler(DeviceNotFoundError)
async def device_not_found_handler(
    request: Request, error: DeviceNotFoundError
) -> JSONResponse:
    logger.warning(
        "device_request_error",
        error_type=type(error).__name__,
        device_id=(
            error.device_id
            if _SAFE_REQUEST_ID.fullmatch(error.device_id)
            else "[invalid]"
        ),
    )
    return JSONResponse(status_code=404, content={"detail": str(error)})


app.include_router(devices_router)
app.include_router(alerts_router)
app.include_router(analytics_router)
app.include_router(health_router)
app.include_router(auth_router)
