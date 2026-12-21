import os

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.base import RequestResponseEndpoint

from . import (
    workforce_admin,
    workforce_auth,
    workforce_files,
    workforce_leave,
    workforce_people,
    workforce_people_modules,
    workforce_projects,
    workforce_reports,
    workforce_teams,
)
from .config import CORS_ORIGINS, session_cookie_secure
from .rate_limit import limiter


session_cookie_secure()

app = FastAPI(
    title="DeepVision CRM API",
    description="Database-backed workforce CRM authentication and operations API.",
    version="0.1.0",
)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.middleware("http")
async def apply_security_policy(
    request: Request, call_next: RequestResponseEndpoint
) -> Response:
    blocked = False
    if request.method not in {"GET", "HEAD", "OPTIONS"}:
        origin = request.headers.get("origin")
        fetch_site = request.headers.get("sec-fetch-site", "").lower()
        blocked = fetch_site == "cross-site" or (
            origin is not None and origin not in CORS_ORIGINS
        )

    if blocked:
        response = JSONResponse(
            status_code=403,
            content={"detail": "Request origin is not allowed."},
        )
    else:
        response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), geolocation=(), microphone=()"
    )
    if request.url.path.startswith("/api/"):
        response.headers.setdefault(
            "Content-Security-Policy",
            "default-src 'none'; base-uri 'none'; frame-ancestors 'none'",
        )
    if request.url.scheme == "https":
        response.headers.setdefault(
            "Strict-Transport-Security", "max-age=31536000"
        )
    return response


app.include_router(workforce_auth.router)
app.include_router(workforce_files.router)
app.include_router(workforce_people.router)
app.include_router(workforce_leave.router)
app.include_router(workforce_projects.router)
app.include_router(workforce_admin.router)
app.include_router(workforce_people_modules.router)
app.include_router(workforce_reports.router)
app.include_router(workforce_teams.router)

if os.getenv("ENABLE_LEGACY_DEMO_API", "").strip().lower() == "true":
    from . import auth, crud, reports, settings, users

    app.include_router(auth.router)
    for resource in crud.RESOURCE_MODELS:
        app.include_router(crud.make_crud_router(resource))
    app.include_router(users.router)
    app.include_router(reports.router)
    app.include_router(settings.router)


@app.get("/api/health", tags=["Health"])
def health() -> dict[str, str]:
    return {"status": "ok"}
