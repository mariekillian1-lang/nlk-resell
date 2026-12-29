"""Sécurité commune des routes : session obligatoire, rôle administrateur, protection CSRF."""
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from ..config import config
from ..security import COOKIE, session_user


def client_ip(req: Request) -> str:
    if config().trust_proxy and (fwd := req.headers.get("x-forwarded-for")):
        return fwd.split(",")[0].strip()
    return req.client.host if req.client else "?"


async def user(req: Request):
    u = await session_user(req.cookies.get(COOKIE))
    if not u:
        raise HTTPException(401, "Connexion requise")
    if req.method not in ("GET", "HEAD") and req.headers.get("x-nlk") != "1":
        raise HTTPException(403, "Requête refusée")  # en-tête impossible à poser depuis un autre site
    return u


async def admin(u=Depends(user)):
    if u["role"] != "admin":
        raise HTTPException(403, "Réservé à l'administrateur")
    return u


User = Annotated[dict, Depends(user)]
Admin = Annotated[dict, Depends(admin)]
