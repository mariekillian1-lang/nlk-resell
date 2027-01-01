"""Application FastAPI : API REST, interface statique et worker intégré (facultatif)."""
import asyncio
import contextlib
import logging
from pathlib import Path

import asyncpg
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from . import worker
from .api import auth, items, market, system
from .approvals import Refusal
from .config import config
from .db import close, connect, migrate

log = logging.getLogger("nlk")


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    await connect()
    done = await migrate()
    log.info("migrations appliquées : %s", done or "aucune")
    task = asyncio.create_task(worker.loop()) if config().embedded_worker else None
    yield
    if task:
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
    await close()


app = FastAPI(title="NLK Resell AI", version="1.0.0", lifespan=lifespan, docs_url=None, redoc_url=None,
              openapi_url=None)

CSP = ("default-src 'self'; img-src 'self' https: data: blob:; script-src 'self' 'unsafe-inline'; "
       "style-src 'self' 'unsafe-inline'; connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


@app.middleware("http")
async def headers(req: Request, call_next):
    res = await call_next(req)
    res.headers.update({"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
                        "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY",
                        "Permissions-Policy": "camera=(self), microphone=(), geolocation=()"})
    if config().secure_cookies:
        res.headers["Strict-Transport-Security"] = "max-age=31536000"
    if req.url.path.startswith("/api/"):
        res.headers.setdefault("Cache-Control", "no-store")
        if req.url.path in ("/api/auth/me", "/api/auth/state") and req.headers.get("x-nlk") and not req.headers.get("x-nlk-ui"):
            res.headers["Clear-Site-Data"] = '"cache"'  # interface d'avant le 30/12/2026, restée dans le navigateur
    elif req.url.path.startswith("/_next/static/") and res.status_code == 200:  # noms de fichiers uniques à chaque version
        res.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    else:  # pages : le navigateur vérifie à chaque visite, sinon il ressort l'ancienne version après une mise à jour
        res.headers.setdefault("Cache-Control", "no-cache")
    return res


@app.exception_handler(Refusal)
async def on_refusal(_: Request, e: Refusal):
    return JSONResponse({"detail": str(e), "code": e.code}, 404 if e.code == "introuvable" else 409)


@app.exception_handler(RequestValidationError)
async def on_invalid(_: Request, e: RequestValidationError):
    first = e.errors()[0]
    field = ".".join(str(x) for x in first["loc"][1:])
    return JSONResponse({"detail": f"Valeur invalide pour « {field} » : {first['msg'].removeprefix('Value error, ')}"}, 422)


@app.exception_handler(asyncpg.PostgresError)
async def on_db(_: Request, e: asyncpg.PostgresError):
    log.error("base de données : %s", type(e).__name__, exc_info=e)
    if isinstance(e, asyncpg.IntegrityConstraintViolationError):
        return JSONResponse({"detail": "Valeur refusée par la base de données"}, 422)
    return JSONResponse({"detail": "Erreur de base de données"}, 500)


for module in (auth, market, items, system):
    app.include_router(module.r)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
async def unknown(path: str):
    return JSONResponse({"detail": "Route inconnue"}, 404)


class Ui(StaticFiles):
    """Next.js construit sous Windows range ces fichiers dans un sous-dossier que le navigateur demande à plat."""

    def lookup_path(self, path: str):
        full, stat = super().lookup_path(path)
        if stat is None and path.endswith(".__PAGE__.txt"):
            return super().lookup_path(path.removesuffix(".__PAGE__.txt") + "/__PAGE__.txt")
        return full, stat


if Path(config().static_dir).is_dir():
    app.mount("/", Ui(directory=config().static_dir, html=True), name="ui")
