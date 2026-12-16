"""Structured stdout events. Only callers' explicit fields and safe traceback frames."""
import json
import logging
import sys
import traceback
from contextvars import ContextVar
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi.responses import JSONResponse

request_id = ContextVar("request_id", default=None)
logger = logging.getLogger("corgi")
logger.setLevel(logging.INFO)
logger.propagate = False
if not logger.handlers:
    logger.addHandler(logging.StreamHandler(sys.stdout))


def event(name, *, level=logging.INFO, error=None, **fields):
    record = dict(level=logging.getLevelName(level), event=name, request_id=request_id.get(), **fields)
    if error:
        # Exception messages, source text and locals can include SQL arguments and OAuth grants.
        record["error"] = type(error).__name__
        record["stack"] = [f"{Path(f.filename).name}:{f.lineno} {f.name}"
                           for f in traceback.extract_tb(error.__traceback__)]
    logger.log(level, json.dumps(record, default=str, separators=(",", ":")))


async def request_log(request, call_next):
    started = perf_counter()
    token = request_id.set(uuid4().hex)
    status = 500
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            event("request.exception", level=logging.ERROR, error=exc)
            response = JSONResponse({"detail": "Unexpected server error."}, status_code=500)
        status = response.status_code
        response.headers["X-Request-ID"] = request_id.get()
        return response
    finally:
        level = logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        # Route templates exclude query strings, arbitrary user-controlled paths and auth codes.
        route = request.scope.get("route")
        event("request", level=level, method=request.method, path=getattr(route, "path", "/static-or-unknown"),
              status=status, duration_ms=round((perf_counter() - started) * 1000, 1))
        request_id.reset(token)
