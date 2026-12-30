"""Moteur de recherche : exécute une surveillance, enregistre les annonces, analyse et qualifie."""
import json
import logging
from dataclasses import asdict
from datetime import UTC, date, datetime
from decimal import Decimal

from . import matching, scoring
from .budget import available
from .connectors.base import Check, ConnectorError, Found
from .connectors.registry import CONNECTORS, build, http_client
from .db import pool

log = logging.getLogger("nlk.engine")


class QuotaExceeded(ConnectorError):
    pass


async def consume(connector: str, n: int = 1) -> None:
    """Décompte atomique : deux workers ne peuvent pas dépasser le quota ensemble."""
    ok = await pool().fetchval("""
        insert into nlk.quota_usage as q (connector, day, used)
        select key, (now() at time zone 'utc')::date, $2 from nlk.connectors where key = $1 and daily_quota >= $2
        on conflict (connector, day) do update set used = q.used + $2
          where q.used + $2 <= (select daily_quota from nlk.connectors where key = $1)
        returning used""", connector, n)
    if ok is None:
        raise QuotaExceeded(f"Quota quotidien atteint pour {connector}")


async def load_context(conn) -> dict:
    refs = await conn.fetch("select * from nlk.refs where not archived")
    prices: dict[int, list] = {}
    for p in await conn.fetch("select ref_id, kind, price, observed_on, days_to_sell from nlk.ref_prices "
                              "where observed_on > current_date - 200"):
        prices.setdefault(p["ref_id"], []).append(p)
    return {"refs": refs, "prices": prices, "available": await available(conn),
            "settings": dict(await conn.fetchrow("select * from nlk.settings")),
            "cats": {c["slug"]: c for c in await conn.fetch("select * from nlk.categories")}}


async def upsert_listing(conn, connector: str, f: Found, watch_id: int | None, competitors: int | None):
    """Insère ou actualise ; conserve l'historique quand le prix change. Renvoie (ligne, est_nouvelle)."""
    old = await conn.fetchrow("select id, price, shipping from nlk.listings where connector=$1 and external_id=$2",
                              connector, f.external_id)
    row = await conn.fetchrow("""
        insert into nlk.listings (connector, external_id, watch_id, title, url, image, price, shipping, currency,
            condition, condition_label, brand, marketplace, seller, seller_score, seller_reviews, competitors,
            list_price, active, ends_at)
        values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18,$19,$20)
        on conflict (connector, external_id) do update set
            watch_id = coalesce(excluded.watch_id, listings.watch_id), title = excluded.title, url = excluded.url,
            image = coalesce(excluded.image, listings.image), price = excluded.price,
            shipping = coalesce(excluded.shipping, listings.shipping), currency = excluded.currency,
            condition = excluded.condition, condition_label = excluded.condition_label,
            brand = coalesce(excluded.brand, listings.brand), seller = coalesce(excluded.seller, listings.seller),
            seller_score = coalesce(excluded.seller_score, listings.seller_score),
            seller_reviews = coalesce(excluded.seller_reviews, listings.seller_reviews),
            competitors = coalesce(excluded.competitors, listings.competitors),
            list_price = excluded.list_price, active = excluded.active, ends_at = excluded.ends_at,
            last_seen = now(), verified_at = now()
        returning *""", connector, f.external_id, watch_id, f.title[:500], f.url, f.image, f.price, f.shipping,
        f.currency, f.condition, f.condition_label, f.brand, f.marketplace, f.seller, f.seller_score,
        f.seller_reviews, competitors, f.list_price, f.active, f.ends_at)
    if old is None or old["price"] != row["price"] or old["shipping"] != row["shipping"]:
        await conn.execute("insert into nlk.listing_prices (listing_id, at, price, shipping) "
                           "values ($1, clock_timestamp(), $2, $3)", row["id"], row["price"], row["shipping"])
    return row, old is None


def analyse_row(listing, ref, ctx) -> scoring.Analysis:
    cls = CONNECTORS.get(listing["connector"])
    return scoring.analyse(dict(listing), ctx["cats"][ref["category"]], ctx["prices"].get(ref["id"], []),
                           ctx["settings"], ctx["available"], date.today(),
                           structured=cls.structured if cls else True, shop=bool(cls and cls.shop),
                           by_hand=listing["connector"] == "manuel")


async def evaluate(conn, listing, ctx) -> dict | None:
    """Analyse une annonce. Sans cote correspondante, elle reste visible dans le Radar, sans estimation inventée."""
    refs = [r for r in ctx["refs"] if ctx["cats"][r["category"]]["enabled"]]
    ref = matching.best_ref(listing["title"], listing["condition"], refs)
    if ref is None:
        await conn.execute("delete from nlk.opportunities where listing_id = $1 and status in ('detectee','en_attente')",
                           listing["id"])
        return None
    a = analyse_row(listing, ref, ctx)
    e = a.est or {}
    fees = None
    if a.est:
        fees = Decimal(str(round(sum(e[k] for k in ("platform_fees", "ship_out", "packaging", "social")), 2)))
    dec = lambda k, src=e: Decimal(str(src[k])) if src.get(k) is not None else None  # noqa: E731
    status = "expiree" if not listing["active"] else "en_attente" if a.qualified else "detectee"
    return await conn.fetchrow("""
        insert into nlk.opportunities (listing_id, ref_id, status, qualified, resale, cost, fees, net, net_low, roi_pct,
            margin_pct, score, confidence, analysis)
        values ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14)
        on conflict (listing_id) do update set ref_id = excluded.ref_id, status = excluded.status,
            qualified = excluded.qualified, resale = excluded.resale, cost = excluded.cost, fees = excluded.fees,
            net = excluded.net, net_low = excluded.net_low, roi_pct = excluded.roi_pct,
            margin_pct = excluded.margin_pct, score = excluded.score, confidence = excluded.confidence,
            analysis = excluded.analysis, updated_at = now()
          where opportunities.status in ('detectee', 'en_attente', 'expiree')
        returning *""", listing["id"], ref["id"], status, a.qualified, dec("resale"), dec("capital"), fees, dec("net"),
        dec("net", a.est_low or {}), dec("roi_pct"), dec("margin_pct"), a.score, a.confidence,
        json.loads(json.dumps(asdict(a), default=float)))


async def reanalyse(conn=None) -> int:
    """Recalcule les annonces encore ouvertes : après une nouvelle cote, un réglage ou un mouvement de capital."""
    async def go(c):
        ctx = await load_context(c)
        rows = await c.fetch("""select l.* from nlk.listings l left join nlk.opportunities o on o.listing_id = l.id
            where l.active and l.last_seen > now() - interval '7 days'
              and (o.id is null or o.status in ('detectee', 'en_attente')) order by l.id desc limit 3000""")
        n = 0
        for r in rows:
            n += (await evaluate(c, r, ctx)) is not None
        return n
    if conn:
        return await go(conn)
    async with pool().acquire() as c, c.transaction():
        return await go(c)


async def run_watch(w) -> dict:
    """Une exécution complète d'une surveillance, tracée dans nlk.runs."""
    db = pool()
    run = await db.fetchval("insert into nlk.runs (job, watch_id) values ('recherche', $1) returning id", w["id"])
    found: list[Found] = []
    fresh = qualified = 0
    error = None
    try:
        await consume(w["connector"])
        async with http_client() as http:
            conn = await build(w["connector"], http)
            found = await conn.search(w["query"], w["params"], w["max_price"])
        uniq = {f.external_id: f for f in found}.values()
        async with db.acquire() as c, c.transaction():
            ctx = await load_context(c)
            ref_of = {f.external_id: (matching.best_ref(f.title, f.condition, ctx["refs"]) or {}).get("id")
                      for f in uniq}
            for f in uniq:
                rid, comp = ref_of[f.external_id], None
                if rid and conn.structured:
                    comp = sum(v == rid for v in ref_of.values()) - 1
                row, is_new = await upsert_listing(c, w["connector"], f, w["id"], comp)
                fresh += is_new
                opp = await evaluate(c, row, ctx)
                qualified += bool(opp and opp["qualified"] and opp["status"] == "en_attente")
    except ConnectorError as e:
        error = str(e)
    except Exception as e:  # une source défaillante ne doit jamais arrêter le worker
        log.exception("surveillance %s", w["id"])
        error = f"Erreur interne : {type(e).__name__}"
    await db.execute("""update nlk.runs set status=$2, finished_at=now(), found=$3, fresh=$4, qualified=$5, error=$6
        where id=$1""", run, "erreur" if error else "ok", len(found), fresh, qualified, error)
    await health(w["connector"], error)
    return {"watch": w["id"], "found": len(found), "fresh": fresh, "qualified": qualified, "error": error}


async def health(key: str, error: str | None) -> None:
    if error:
        await pool().execute("""update nlk.connectors set fail_streak = fail_streak + 1, last_error = $2,
            last_error_at = now() where key = $1""", key, error[:500])
    else:
        await pool().execute("update nlk.connectors set fail_streak = 0, last_ok = now() where key = $1", key)


async def check_listing(listing) -> Check:
    """Redemande à la source si l'offre existe encore et à quel prix."""
    if listing["connector"] not in CONNECTORS:
        return Check(None, note="Annonce saisie à la main : à vérifier sur le site")
    if not CONNECTORS[listing["connector"]].structured:
        return Check(None, note="Cette source ne permet pas la revérification automatique")
    await consume(listing["connector"])
    async with http_client() as http:
        c = await build(listing["connector"], http)
        return await c.check(dict(listing), {"condition": listing["condition"]})


async def apply_check(conn, listing, chk: Check):
    """Reporte le résultat d'une vérification sur l'annonce et renvoie la ligne à jour."""
    if chk.found:
        chk.found.active = bool(chk.active)
        return (await upsert_listing(conn, listing["connector"], chk.found, listing["watch_id"], None))[0]
    if chk.active is False:
        return await conn.fetchrow("update nlk.listings set active=false, verified_at=now() where id=$1 returning *",
                                   listing["id"])
    return listing


async def refresh_open(limit: int = 15) -> int:
    """Revérifie les opportunités ouvertes les plus anciennes (toutes les 3 h : eBay impose moins de 6 h)."""
    rows = await pool().fetch("""select l.* from nlk.listings l join nlk.opportunities o on o.listing_id = l.id
        join nlk.connectors c on c.key = l.connector
        where o.status in ('en_attente', 'detectee') and l.active and c.enabled and c.fail_streak < 3
          and l.connector = any($2) and l.verified_at < now() - interval '3 hours'
        order by (o.status = 'en_attente') desc, l.verified_at limit $1""", limit,
        [k for k, v in CONNECTORS.items() if v.structured])
    done = 0
    for r in rows:
        try:
            chk = await check_listing(r)
        except ConnectorError as e:
            await health(r["connector"], str(e))
            break
        async with pool().acquire() as c, c.transaction():
            await evaluate(c, await apply_check(c, r, chk), await load_context(c))
        done += 1
    return done


async def expire_old() -> int:
    """Écarte les offres terminées ou plus vues depuis trop longtemps."""
    async with pool().acquire() as c, c.transaction():
        await c.execute("""update nlk.listings set active = false where active and (ends_at < now()
            or last_seen < now() - interval '7 days'
            or (connector in ('rss', 'email', 'manuel') and last_seen < now() - interval '72 hours'))""")
        r = await c.execute("""update nlk.opportunities o set status = 'expiree', updated_at = now() from nlk.listings l
            where l.id = o.listing_id and not l.active and o.status in ('detectee', 'en_attente')""")
    return int(r.split()[-1])


def now() -> datetime:
    return datetime.now(UTC)
