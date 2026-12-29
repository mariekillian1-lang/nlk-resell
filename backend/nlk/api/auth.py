import hmac

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field

from ..config import config
from ..db import pool
from ..security import (COOKIE, audit, digest, hash_password, open_session, record_failure, throttled,
                        verify_password)
from .deps import User, client_ip

r = APIRouter(prefix="/api/auth", tags=["auth"])


class Login(BaseModel):
    email: EmailStr
    password: str = Field(max_length=200)


class Setup(Login):
    token: str = Field(max_length=200)


def _cookie(res: Response, token: str) -> None:
    res.set_cookie(COOKIE, token, max_age=config().session_days * 86400, httponly=True, samesite="strict",
                   secure=config().secure_cookies, path="/")


@r.get("/state")
async def state():
    return {"setup": not await pool().fetchval("select exists(select 1 from nlk.users)")}


@r.post("/setup")
async def setup(b: Setup, req: Request, res: Response):
    """Création du premier compte, une seule fois, avec le SETUP_TOKEN de l'hébergement."""
    buckets = [f"setup:{client_ip(req)}"]
    if await throttled(buckets):
        raise HTTPException(429, "Trop d'essais, réessayez dans 15 minutes")
    if not config().setup_token or not hmac.compare_digest(b.token.encode(), config().setup_token.encode()):
        await record_failure(buckets)
        raise HTTPException(403, "Jeton d'installation incorrect")
    try:
        h = hash_password(b.password)
    except ValueError as e:
        raise HTTPException(422, str(e)) from e
    async with pool().acquire() as c, c.transaction():
        await c.execute("select 1 from nlk.settings for update")
        if await c.fetchval("select exists(select 1 from nlk.users)"):
            raise HTTPException(409, "Un compte existe déjà")
        uid = await c.fetchval("insert into nlk.users (email, password_hash, role) values ($1,$2,'admin') returning id",
                               b.email.lower(), h)
        await audit(uid, "compte_cree", conn=c)
    _cookie(res, await open_session(uid, req.headers.get("user-agent", "")))
    return {"ok": True}


@r.post("/login")
async def login(b: Login, req: Request, res: Response):
    buckets = [f"mail:{b.email.lower()}", f"ip:{client_ip(req)}"]
    if await throttled(buckets):
        raise HTTPException(429, "Trop d'essais, réessayez dans 15 minutes")
    u = await pool().fetchrow("select * from nlk.users where email = $1", b.email.lower())
    if not verify_password(u["password_hash"] if u else None, b.password):
        await record_failure(buckets)
        raise HTTPException(401, "E-mail ou mot de passe incorrect")
    _cookie(res, await open_session(u["id"], req.headers.get("user-agent", "")))
    await audit(u["id"], "connexion")
    return {"ok": True}


@r.post("/logout")
async def logout(u: User, req: Request, res: Response):
    await pool().execute("delete from nlk.sessions where token_hash = $1", digest(req.cookies[COOKIE]))
    res.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@r.post("/logout-all")
async def logout_all(u: User, res: Response):
    await pool().execute("delete from nlk.sessions where user_id = $1", u["id"])
    res.delete_cookie(COOKIE, path="/")
    return {"ok": True}


@r.get("/me")
async def me(u: User):
    return {"email": u["email"], "role": u["role"]}
