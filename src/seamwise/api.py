# SPDX-FileCopyrightText: 2026 Jorge R. Mendoza A.
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Optional stateless HTTP adapter (install with `pip install seamwise[api]`).

Stateless by design: no database, no session, no file writes. Any number of replicas can run
behind a load balancer or proxy; the canonical rule set is verified at start-up (fail closed).
TLS and rate limiting belong to the gateway in front of this service. Authentication also belongs there
by default; when SEAMWISE_OIDC_ISSUER is set, every /v1 request must carry a valid OIDC access token
(`security.oidc`). Each request is logged as one masked JSON line (request id, path, status, duration;
never the body)."""

from __future__ import annotations

import json
import re
import time
import uuid
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response

from . import FRAMEWORK_VERSION, __version__
from .errors import RuleViolation, ValidationError
from .ruleset import canonical
from .security.logs import get_logger
from .serialization import input_from_dict, result_to_dict
from .sizing import size

MAX_BODY = 1_000_000
REQUEST_ID = re.compile(r"[A-Za-z0-9._-]{1,64}")
SECURITY_HEADERS = {  # OWASP Secure Headers; HSTS is set by the TLS-terminating gateway
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "X-Frame-Options": "DENY",
    "Cross-Origin-Resource-Policy": "same-origin",
}
MAX_BATCH = 500


def create_app(validator: Any = None) -> FastAPI:
    """`validator`: a `security.oidc.TokenValidator`; when omitted, one is built from the environment
    if SEAMWISE_OIDC_ISSUER is set, otherwise authentication is left to the gateway."""
    rs = canonical()  # raises RulesetIntegrityError if the shipped file was altered
    if validator is None:
        from .security.oidc import OidcConfig, TokenValidator

        cfg = OidcConfig.from_env()
        validator = TokenValidator(cfg) if cfg else None
    log = get_logger("api")
    app = FastAPI(
        title="Seamwise — find the problems nobody owns",
        version=__version__,
        description="Reference implementation of When Problems Collide v" + FRAMEWORK_VERSION,
        docs_url="/docs",
        redoc_url=None,
    )

    @app.middleware("http")
    async def _guard(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        given = request.headers.get("x-request-id", "")
        rid = given if REQUEST_ID.fullmatch(given) else uuid.uuid4().hex  # no header or log injection
        started = time.perf_counter()
        subject = ""
        if validator is not None and request.url.path.startswith("/v1/"):
            from .security.oidc import AuthError

            try:
                subject = str(validator.validate(request.headers.get("authorization")).get("sub", ""))
            except AuthError as exc:
                log.warning("auth_rejected", extra={"request_id": rid, "path": request.url.path, "reason": str(exc)})
                return JSONResponse(
                    {"error": "unauthorized", "detail": str(exc)},
                    status_code=401,
                    headers={"WWW-Authenticate": "Bearer", "X-Request-ID": rid, **SECURITY_HEADERS},
                )
        response = await call_next(request)
        response.headers["X-Request-ID"] = rid
        for k, v in SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if not request.url.path.startswith(("/docs", "/openapi.json")):
            response.headers.setdefault("Content-Security-Policy", "default-src 'none'; frame-ancestors 'none'")
        log.info(
            "request",
            extra={
                "request_id": rid,
                "method": request.method,
                "path": request.url.path,
                "status": response.status_code,
                "duration_ms": round((time.perf_counter() - started) * 1000, 1),
                "authenticated": bool(subject),
            },
        )
        return response

    async def _body(request: Request) -> Any:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            raise HTTPException(413, "request body larger than 1 MB")
        try:
            return json.loads(raw)
        except ValueError as exc:
            # JSONDecodeError and UnicodeDecodeError both subclass ValueError, and so does the limit
            # CPython puts on integer-to-string conversion (CVE-2020-10735): a number with more than
            # 4300 digits raises a plain ValueError here, not a decode error. Every one of them means
            # the body is malformed, so they share an answer. The message is bounded before it is
            # echoed, so nothing the caller sent comes back at length.
            raise HTTPException(400, f"invalid JSON: {str(exc)[:200]}") from exc
        except RecursionError as exc:
            # Deeply nested JSON exhausts the parser's stack. How deep that has to be varies by
            # interpreter version, so a body that parses on one is a 500 on another unless caught here.
            raise HTTPException(400, "invalid JSON: nesting too deep") from exc

    @app.exception_handler(ValidationError)
    async def _invalid(_: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse({"error": "validation", "detail": str(exc)}, status_code=422)

    @app.exception_handler(RuleViolation)
    async def _forbidden(_: Request, exc: RuleViolation) -> JSONResponse:
        return JSONResponse({"error": "rule_violation", "detail": str(exc)}, status_code=409)

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/v1/ruleset")
    def ruleset() -> dict[str, Any]:
        return {
            "ruleset_id": rs.ruleset_id,
            "sha256": rs.sha256,
            "canonical": rs.canonical,
            "framework_version": FRAMEWORK_VERSION,
            "software_version": __version__,
        }

    @app.post("/v1/size")
    async def size_endpoint(request: Request) -> Any:
        data = await _body(request)
        if isinstance(data, list):
            if len(data) > MAX_BATCH:
                raise HTTPException(413, f"batch larger than {MAX_BATCH}")
            return [result_to_dict(size(input_from_dict(d), ruleset=rs)) for d in data]
        return result_to_dict(size(input_from_dict(data), ruleset=rs))

    return app
