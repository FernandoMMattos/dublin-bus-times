from pathlib import Path

from fastapi import APIRouter, Depends, Request, Response

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; frame-ancestors 'none'"
    ),
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
}


def set_headers(request: Request, response: Response) -> None:
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/assets/"):
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:
        response.headers["Cache-Control"] = "no-cache"


def frontend_router(directory: str | Path) -> APIRouter:
    router = APIRouter(dependencies=[Depends(set_headers)])
    router.frontend("/", directory=directory, fallback=None)
    return router
