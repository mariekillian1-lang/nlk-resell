"""Plateformes, notifications, paramètres, administration et état du système."""
import hashlib
import hmac
from decimal import Decimal
from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from .. import notify, worker
from ..config import config
from ..connectors.registry import CONNECTORS, FIELDS, PLATFORMS
from ..connectors.shopify import PROFILE
from ..db import pool
from ..engine import reanalyse
from ..security import audit, set_secret
from .deps import Admin, User

r = APIRouter(tags=["système"])
NOTIFY_FIELDS = {
    "telegram": [("telegram_token", "Jeton du bot"), ("telegram_chat_id", "Identifiant de conversation (chat id)")],
    "smtp": [("smtp_host", "Serveur SMTP"), ("smtp_port", "Port (465 ou 587)"), ("smtp_user", "Adresse d'envoi"),
             ("smtp_password", "Mot de passe d'application"), ("mail_to", "Adresse de réception")],
    "claude": [("anthropic_api_key", "Clé API Anthropic")],
}
SECRET_NAMES = {n for g in (*FIELDS.values(), *NOTIFY_FIELDS.values()) for n, _ in g}


async def _have() -> set[str]:
    return {x["name"] for x in await pool().fetch("select name from nlk.secrets")}


def _fields(fields, have):
    return [{"name": n, "label": lab, "set": n in have} for n, lab in fields]


@r.get("/api/platforms")
async def platforms(u: User):
    have = await _have()
    db = {c["key"]: c for c in await pool().fetch("""select c.*, coalesce(q.used, 0) used from nlk.connectors c
        left join nlk.quota_usage q on q.connector = c.key and q.day = (now() at time zone 'utc')::date""")}
    out = []
    for p in PLATFORMS:
        c = db.get(p["key"])
        if p.get("manual") or not c:
            st, why = "manuel", "Aucun accès automatisé autorisé. Utilisation manuelle possible."
        elif not have.issuperset(CONNECTORS[p["key"]].secret_names):
            st, why = "a_configurer", "Identifiants à renseigner ci-dessous."
        elif not c["enabled"]:
            st, why = "a_configurer", "Source désactivée."
        elif c["fail_streak"]:
            st, why = "a_configurer", f"Dernière erreur : {c['last_error']}"
        elif not c["last_ok"]:
            st, why = "a_configurer", "Jamais testée : lancez une surveillance sur cette source."
        else:
            st, why = "connecte", "Dernière requête réussie."
        out.append({**p, "status": st, "why": why, "fields": _fields(FIELDS.get(p["key"], []), have),
                    "state": {k: c[k] for k in ("enabled", "daily_quota", "used", "min_interval_s", "last_ok",
                                                "last_error", "last_error_at", "fail_streak")} if c else None})
    return out


class ConnectorEdit(BaseModel):
    enabled: bool
    daily_quota: int = Field(ge=1, le=100000)
    min_interval_s: int = Field(ge=60, le=86400)


@r.put("/api/platforms/{key}")
async def edit_platform(key: str, b: ConnectorEdit, u: Admin):
    await pool().execute("update nlk.connectors set enabled=$2, daily_quota=$3, min_interval_s=$4 where key=$1", key,
                         b.enabled, b.daily_quota, b.min_interval_s)
    await audit(u["id"], "source_modifiee", key, **b.model_dump())
    return {"ok": True}


class Secrets(BaseModel):
    values: dict[str, str]


@r.put("/api/secrets")
async def put_secrets(b: Secrets, u: Admin):
    """Écriture seule : une clé enregistrée n'est jamais renvoyée au navigateur."""
    if not set(b.values) <= SECRET_NAMES:
        raise HTTPException(422, "Champ inconnu")
    try:
        for k, v in b.values.items():
            await set_secret(k, v.strip()[:1000])
    except (RuntimeError, ValueError) as e:
        raise HTTPException(500, "MASTER_KEY absente ou invalide sur le serveur") from e
    await audit(u["id"], "secrets_modifies", ", ".join(sorted(b.values)))
    return {"ok": True}


@r.get("/api/notifications")
async def notifications(u: User):
    have = await _have()
    return {"unread": await pool().fetchval("select count(*) from nlk.notifications where read_at is null"),
            "channels": {k: _fields(v, have) for k, v in NOTIFY_FIELDS.items()},
            "items": await pool().fetch("""select n.*, coalesce((select jsonb_agg(jsonb_build_object('channel', channel,
                'status', status, 'error', error)) from nlk.deliveries d where d.notification_id = n.id), '[]') deliveries
                from nlk.notifications n order by id desc limit 100""")}


@r.get("/api/notifications/unread")
async def unread(u: User):
    return {"unread": await pool().fetchval("select count(*) from nlk.notifications where read_at is null")}


@r.post("/api/notifications/read")
async def read_all(u: User):
    await pool().execute("update nlk.notifications set read_at = now() where read_at is null")
    return {"ok": True}


@r.post("/api/notifications/test/{channel}")
async def test_channel(channel: Literal["telegram", "email"], u: Admin):
    try:
        await notify.send(channel, "Test", "Ce message confirme que le canal fonctionne.", notify.link("/"))
    except Exception as e:
        raise HTTPException(502, f"Échec de l'envoi : {notify._clean(e)}") from e
    return {"ok": True}


class SettingsIn(BaseModel):
    safety_reserve: Decimal = Field(ge=0, le=100000)
    min_profit: Decimal = Field(ge=0, le=10000)
    target_profit_min: Decimal = Field(ge=0, le=10000)
    target_profit_max: Decimal = Field(ge=0, le=10000)
    min_score: int = Field(ge=0, le=100)
    min_confidence: Literal["a_verifier", "fiable", "tres_fiable"]
    social_rate_pct: Decimal = Field(ge=0, le=60)
    fee_vat_pct: Decimal = Field(ge=0, le=30)
    packaging_cost: Decimal = Field(ge=0, le=1000)
    ship_out_cost: Decimal = Field(ge=0, le=1000)
    ship_out_charged: Decimal = Field(ge=0, le=1000)
    unknown_ship_in: Decimal = Field(ge=0, le=1000)
    max_alerts_per_hour: int = Field(ge=1, le=100)
    notify_telegram: bool
    notify_email: bool
    vinted_pro: bool


@r.get("/api/settings")
async def get_settings(u: User):
    return {"settings": await pool().fetchrow("select * from nlk.settings"),
            "categories": await pool().fetch("select * from nlk.categories order by label")}


@r.put("/api/settings")
async def put_settings(b: SettingsIn, u: Admin):
    if b.target_profit_max < b.target_profit_min:
        raise HTTPException(422, "L'objectif maximum doit dépasser l'objectif minimum")
    v = b.model_dump()
    sets = ", ".join(f"{k} = ${n}" for n, k in enumerate(v, 1))  # noms issus du modèle, jamais de l'utilisateur
    await pool().execute(f"update nlk.settings set {sets}, updated_at = now()", *v.values())
    await audit(u["id"], "parametres_modifies", None, **v)
    await reanalyse()
    return {"ok": True}


class Category(BaseModel):
    slug: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    label: str = Field(min_length=2, max_length=60)
    ebay_fee_pct: Decimal = Field(ge=0, le=50)
    counterfeit_risk: bool = False
    enabled: bool = True


@r.put("/api/categories")
async def put_category(b: Category, u: Admin):
    await pool().execute("""insert into nlk.categories (slug, label, ebay_fee_pct, counterfeit_risk, enabled)
        values ($1,$2,$3,$4,$5) on conflict (slug) do update set label=$2, ebay_fee_pct=$3, counterfeit_risk=$4,
        enabled=$5""", b.slug, b.label, b.ebay_fee_pct, b.counterfeit_risk, b.enabled)
    await audit(u["id"], "categorie_modifiee", b.slug)
    await reanalyse()
    return {"ok": True}


async def _state() -> dict:
    """État réel, mesuré : jamais « en ligne » par défaut."""
    h = await pool().fetchrow("select at, detail, extract(epoch from now() - at)::int age from nlk.heartbeats "
                              "where service = 'worker'")
    return {"worker": "arrete" if not h or h["age"] > 900 else "ralenti" if h["age"] > 180 else "actif",
            "last_tick": h["at"] if h else None, "detail": h["detail"] if h else None}


@r.get("/api/state")
async def state(u: User):
    return await _state()


@r.get("/api/admin")
async def admin_view(u: Admin):
    db = pool()
    return {"state": await _state(),
            "db_mb": await db.fetchval("select round(pg_database_size(current_database()) / 1048576.0, 1)"),
            "watches": await db.fetchval("select count(*) from nlk.watches where enabled"),
            "runs": await db.fetch("""select r.*, w.label, w.connector from nlk.runs r
                left join nlk.watches w on w.id = r.watch_id order by r.id desc limit 60"""),
            "audit": await db.fetch("""select a.id, a.at, a.action, a.target, a.detail, u.email from nlk.audit a
                left join nlk.users u on u.id = a.user_id order by a.id desc limit 60"""),
            "deliveries": await db.fetchrow("""select count(*) filter (where status = 'a_envoyer') waiting,
                count(*) filter (where status = 'echec') failed from nlk.deliveries""")}


@r.get("/api/live")
async def live():
    """Pour l'hébergeur : le processus répond. L'état réel du worker est dans /api/health."""
    return {"ok": True}


@r.get("/api/health")
async def health():
    """Public et minimal, pour une surveillance externe. 503 si le worker ne travaille plus."""
    st = (await _state())["worker"]
    if st == "arrete":
        raise HTTPException(503, "worker arrêté")
    return {"status": st}


@r.post("/api/tick")
async def tick(req: Request):
    """Réveil externe (pg_cron) : garantit un cycle même si l'hébergeur gratuit a endormi le service."""
    tok = config().tick_token
    if not tok or not hmac.compare_digest(req.headers.get("authorization", "").encode(), f"Bearer {tok}".encode()):
        raise HTTPException(403, "Jeton invalide")
    return await worker.tick()


@r.get("/ucp-agent.json")
async def ucp_profile():
    # Shopify refuse une fiche qui n'autorise pas sa mise en cache.
    return JSONResponse(PROFILE, headers={"Cache-Control": "public, max-age=3600"})


# --- Obligation eBay : effacement des données d'un compte supprimé -----------

def _endpoint() -> str:
    return config().public_url.rstrip("/") + "/api/ebay/account-deletion"


@r.get("/api/ebay/account-deletion")
async def ebay_challenge(challenge_code: str):
    tok = config().ebay_verification_token
    if not tok:
        raise HTTPException(404, "Non configuré")
    return {"challengeResponse": hashlib.sha256((challenge_code + tok + _endpoint()).encode()).hexdigest()}


@r.post("/api/ebay/account-deletion")
async def ebay_deletion(req: Request):
    """Efface le nom du vendeur. Sans danger même si l'appel est falsifié : rien d'autre n'est modifié."""
    body = await req.body()
    if len(body) > 20000:
        raise HTTPException(413, "Trop volumineux")
    try:
        name = (await req.json())["notification"]["data"]["username"]
    except (ValueError, KeyError, TypeError) as e:
        raise HTTPException(400, "Format inattendu") from e
    await pool().execute("update nlk.listings set seller = null where connector = 'ebay' and seller = $1", str(name))
    return {"ok": True}
