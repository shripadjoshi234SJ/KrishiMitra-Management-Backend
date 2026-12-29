"""Centralized error handling and request logging middleware."""
import logging
import time
import traceback

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

logger = logging.getLogger("krushimitra.app")


async def validation_exception_handler(_, exc: RequestValidationError):
    errors = []
    for item in exc.errors():
        loc = ".".join(str(p) for p in item.get("loc", []) if p not in ("body",))
        errors.append(f"{loc or 'field'}: {item.get('msg', 'invalid value')}")
    return JSONResponse(status_code=422, content={"detail": "; ".join(errors) or "Validation failed"})


async def generic_exception_handler(_, exc: Exception):
    logger.error("Unhandled error: %s\n%s", exc, traceback.format_exc())
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start = time.time()
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Request %s %s failed", request.method, request.url.path)
            raise
        duration_ms = int((time.time() - start) * 1000)
        logger.info("%s %s -> %s (%sms)", request.method, request.url.path, response.status_code, duration_ms)
        return response
