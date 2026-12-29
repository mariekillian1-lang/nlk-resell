"""Mots de passe, sessions et chiffrement des secrets."""
import base64
import hashlib
import secrets as pysecrets
from datetime import UTC, datetime, timedelta

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from .config import config
from .db import pool

_ph = PasswordHasher()
_DUMMY = _ph.hash("nlk-dummy")
COOKIE = "nlk_session"


def hash_password(p: str) -> str:
    if len(p) < 12:
        raise ValueError("Le mot de passe doit contenir au moins 12 caractères")
    return _ph.hash(p)


def verify_password(h: str | None, p: str) -> bool:
    """Même durée que l'utilisateur existe ou non, pour ne rien révéler."""
    try:
        return _ph.verify(h or _DUMMY, p) and h is not None
    except (VerificationError, InvalidHashError):
        return False


def digest(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


async def open_session(user_id: int, agent: str) -> str:
    token = pysecrets.token_urlsafe(32)
    await pool().execute("insert into nlk.sessions (token_hash, user_id, user_agent, expires_at) values ($1,$2,$3,$4)",
                         digest(token), user_id, agent[:200],
                         datetime.now(UTC) + timedelta(days=config().session_days))
    return token


async def session_user(token: str | None):
    if not token:
        return None
    return await pool().fetchrow(
        """update nlk.sessions s set last_seen = now() from nlk.users u
           where s.token_hash = $1 and s.expires_at > now() and u.id = s.user_id
           returning u.id, u.email, u.role""", digest(token))


async def throttled(buckets: list[str], limit: int = 8, minutes: int = 15) -> bool:
    n = await pool().fetchval("""select coalesce(max(n), 0) from (select count(*) n from nlk.login_attempts
        where bucket = any($1) and at > now() - make_interval(mins => $2) group by bucket) x""", buckets, minutes)
    return n >= limit


async def record_failure(buckets: list[str]) -> None:
    await pool().executemany("insert into nlk.login_attempts (bucket) values ($1)", [(b,) for b in buckets])


def fernet() -> Fernet:
    if not config().master_key:
        raise RuntimeError("MASTER_KEY absente : impossible de chiffrer les clés (python -m nlk.cli generate-key)")
    key = config().master_key
    try:
        return Fernet(key.encode())
    except ValueError:
        # Secret aléatoire produit par l'hébergeur : pas au format Fernet, on en dérive une clé.
        if len(key) < 32:
            raise RuntimeError("MASTER_KEY trop courte : 32 caractères aléatoires au minimum") from None
        return Fernet(base64.urlsafe_b64encode(hashlib.sha256(key.encode()).digest()))


async def set_secret(name: str, value: str | None) -> None:
    if not value:
        await pool().execute("delete from nlk.secrets where name = $1", name)
        return
    await pool().execute("""insert into nlk.secrets (name, ciphertext) values ($1,$2)
        on conflict (name) do update set ciphertext = excluded.ciphertext, updated_at = now()""",
                         name, fernet().encrypt(value.encode()))


async def get_secrets(*names: str) -> dict[str, str]:
    rows = await pool().fetch("select name, ciphertext from nlk.secrets where name = any($1)", list(names))
    out = {}
    for r in rows:
        try:
            out[r["name"]] = fernet().decrypt(r["ciphertext"]).decode()
        except (InvalidToken, RuntimeError):
            pass  # MASTER_KEY changée : le secret est à ressaisir, il s'affiche comme absent
    return out


async def audit(user_id: int | None, action: str, target: str | None = None, conn=None, **detail) -> None:
    await (conn or pool()).execute("insert into nlk.audit (user_id, action, target, detail) values ($1,$2,$3,$4)",
                                   user_id, action, target, detail)
