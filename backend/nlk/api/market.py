"""Radar, opportunités, cotes et surveillances."""
import hashlib
from datetime import date
from decimal import Decimal
from statistics import median
from typing import Annotated, Literal

from asyncpg import ForeignKeyViolationError
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, field_validator, model_validator

from .. import approvals, catalog, deals, engine, matching, scoring
from ..budget import available
from ..connectors.base import ConnectorError, Found
from ..connectors.registry import CONNECTORS
from ..db import pool
from ..finance import CostParams, buy_max, estimate, money, resale_for
from ..security import audit
from .deps import Admin, User

r = APIRouter(prefix="/api", tags=["marché"])
Money = Field(ge=0, le=100000, max_digits=12, decimal_places=2)
OnePrice = Annotated[Decimal, Field(gt=0, le=100000, max_digits=12, decimal_places=2)]
Cond = Literal["neuf", "occasion", "inconnu"]


@r.get("/radar")
async def radar(u: User, q: str = "", source: str = "", everything: bool = False):
    """Annonces vues. Par défaut, seulement celles des produits phares ou ajoutés par l'utilisateur.

    Les données eBay de plus de 6 h ne sont plus affichées (licence)."""
    rows = await pool().fetch("""select l.id, l.title, l.url, l.image, l.price, l.shipping, l.currency, l.condition,
            l.marketplace, l.connector, l.list_price, l.first_seen, l.verified_at, o.id opportunity_id, o.status,
            o.net, o.score, o.confidence
        from nlk.listings l left join nlk.opportunities o on o.listing_id = l.id
        where l.active and ($1 = '' or l.title ilike '%' || $1 || '%') and ($2 = '' or l.connector = $2)
          and (l.connector <> 'ebay' or l.verified_at > now() - interval '6 hours')
        order by l.first_seen desc, l.id desc limit $3""", q, source, 60 if everything else 3000)
    known = await _targets()
    out = []
    for x in rows:
        t = matching.best_ref(x["title"], x["condition"], known)
        if everything or (t and not matching.flags(x["title"])[0]):  # ni hors sélection, ni cassé ou incomplet
            out.append({**x, "product": t["label"] if t else None, "product_key": t["key"] if t else None})
    return out[:60]


async def _targets() -> list[dict]:
    """Tout ce qui est visé : objets suivis, puis produits phares pas encore commencés."""
    refs = await pool().fetch("select id, label, catalog, include, exclude, condition from nlk.refs where not archived")
    used = {x["catalog"] for x in refs}
    return [{**x, "key": x["catalog"] or f"ref-{x['id']}"} for x in refs] + [
        {"key": p.key, "label": p.label, "include": p.include, "exclude": p.exclude, "condition": "tous"}
        for p in catalog.PRODUCTS if p.key not in used]


# --- Produits --------------------------------------------------------------

@r.get("/products")
async def products(u: User):
    """Produits phares et objets ajoutés : ventes relevées, prix d'achat maximum, liens de recherche."""
    db = pool()
    s = await db.fetchrow("select * from nlk.settings")
    p, goal, budget = CostParams.from_settings(s), s["min_profit"], max(Decimal(0), await available(db))
    cats = {c["slug"]: c for c in await db.fetch("select * from nlk.categories")}
    prices: dict[int, list] = {}
    for x in await db.fetch("select * from nlk.ref_prices where kind = 'vendu' order by observed_on desc, id desc"):
        prices.setdefault(x["ref_id"], []).append(x)
    rows = await db.fetch("select * from nlk.refs where not archived order by label")
    by_key = {x["catalog"]: x for x in rows if x["catalog"]}

    def one(ref, c: catalog.Product | None) -> dict:
        label, cat = (ref["label"], ref["category"]) if ref else (c.label, c.category)
        sold = prices.get(ref["id"], []) if ref else []
        v = scoring.valuate(sold, date.today())
        best = None
        if v.sold >= 2 and v.spread <= 0.6:
            best = min(buy_max(v.resale, v.low, goal, cats[cat]["ebay_fee_pct"], p), budget)
        return {"key": c.key if c else f"ref-{ref['id']}", "label": label, "category": cat,
                "category_label": cats[cat]["label"], "counterfeit_risk": cats[cat]["counterfeit_risk"],
                "group": c.group if c else "Vos autres objets",
                "proof": {"millions": c.millions, "by": c.source[0], "url": c.source[1], "at": c.source[2],
                          "note": c.note} if c else None,
                "sold": [{"id": x["id"], "price": x["price"], "own": x["item_id"] is not None} for x in sold],
                "resale": v.resale, "low": v.low, "high": v.high, "mixed": v.sold >= 2 and v.spread > 0.6,
                "max_total": best, "goal": goal, "links": catalog.links(label, int(best) if best else None)}
    return ([one(by_key.get(c.key), c) for c in catalog.PRODUCTS]
            + [one(x, None) for x in rows if x["catalog"] not in catalog.BY_KEY])


@r.get("/deals/{key}")
async def deal(key: str, u: User):
    """Un produit : les offres d'occasion en stock, le prix de revente, et ce qu'il reste après les frais.

    Prix de revente : ventes conclues relevées par l'utilisateur, sinon estimation à partir des prix demandés par
    les boutiques, toujours signalée comme telle (`basis`). Rien n'est enregistré."""
    db = pool()
    ref = await db.fetchrow("select * from nlk.refs where not archived and (catalog = $1 or 'ref-' || id = $1)", key)
    c = catalog.BY_KEY.get(ref["catalog"] if ref else key)
    if not ref and not c:
        raise HTTPException(404, "Produit introuvable")
    label, cat, inc, exc = ((ref["label"], ref["category"], ref["include"], ref["exclude"]) if ref
                            else (c.label, c.category, c.include, c.exclude))
    try:
        offers = await deals.offers_for(key, deals.query_for(label, c.group if c else ""), inc, exc)
    except ConnectorError as e:
        raise HTTPException(502, str(e)) from e
    s = await db.fetchrow("select * from nlk.settings")
    fee = await db.fetchval("select ebay_fee_pct from nlk.categories where slug = $1", cat)
    p, budget = CostParams.from_settings(s), max(Decimal(0), await available(db))
    v = scoring.valuate(await db.fetch("select * from nlk.ref_prices where ref_id = $1", ref["id"]) if ref else [],
                        date.today())
    resale = low = basis = None
    if v.sold >= 2 and v.spread <= 0.6:
        resale, low, basis = v.resale, v.low, "ventes"
    elif len(offers) >= deals.MIN_SHOPS:
        prices = [o.price for o in offers]
        resale, low, basis = money(median(prices)), min(prices), "boutiques"
    rows = [{"title": o.title, "url": o.url, "shop": o.shop, "price": o.price, "shipping": o.shipping,
             "image": o.image, "foreign": o.foreign, "over_budget": estimate(Decimal(0), o.price, o.shipping, fee, p).capital > budget,
             "net": estimate(resale, o.price, o.shipping, fee, p).net if resale else None} for o in offers]
    best = min(buy_max(resale, low, s["min_profit"], fee, p), budget) if resale else None
    return {"key": key, "label": label, "resale": resale, "basis": basis,
            "count": v.sold if basis == "ventes" else len(offers), "offers": rows, "max_total": best,
            "goal": s["min_profit"], "links": catalog.links(label, int(best) if best else None)}


class Sold(BaseModel):
    price: OnePrice


@r.post("/products/{key}/prices")
async def product_price(key: str, b: Sold, u: Admin):
    """Ajoute une vente conclue. Le produit phare devient un objet suivi à la première."""
    async with pool().acquire() as c, c.transaction():
        if key.startswith("ref-") and key[4:].isdigit():
            rid = await c.fetchval("select id from nlk.refs where id = $1 and not archived", int(key[4:]))
        elif p := catalog.BY_KEY.get(key):
            await c.execute("""insert into nlk.refs (label, category, include, exclude, catalog) values ($1,$2,$3,$4,$5)
                on conflict (catalog) where catalog is not null and not archived do nothing""", p.label, p.category,
                p.include, p.exclude, p.key)
            rid = await c.fetchval("select id from nlk.refs where catalog = $1 and not archived", key)
        else:
            rid = None
        if not rid:
            raise HTTPException(404, "Produit introuvable")
        await _add_prices(c, rid, "vendu", [b.price], "Relevé manuel", date.today(), None)
    await engine.reanalyse()
    return {"ok": True}


OPP = """select o.*, l.title, l.url, l.image, l.price, l.shipping, l.currency, l.condition, l.condition_label,
    l.marketplace, l.connector, l.seller, l.seller_score, l.seller_reviews, l.competitors, l.brand, l.active, l.first_seen,
    l.verified_at, r.label ref_label, r.category, r.brand ref_brand, r.model ref_model, c.label category_label
    from nlk.opportunities o join nlk.listings l on l.id = o.listing_id left join nlk.refs r on r.id = o.ref_id
    left join nlk.categories c on c.slug = r.category"""


@r.get("/opportunities")
async def opportunities(u: User, status: str = "en_attente", min_net: Decimal | None = None,
                        max_price: Decimal | None = None, category: str = "", source: str = "", condition: str = "",
                        min_score: int = 0, confidence: str = ""):
    levels = scoring.LEVELS[scoring.LEVELS.index(confidence):] if confidence in scoring.LEVELS else scoring.LEVELS
    return await pool().fetch(OPP + """ where ($1 = '' or o.status = $1) and ($2::numeric is null or o.net >= $2)
        and ($3::numeric is null or l.price <= $3) and ($4 = '' or r.category = $4) and ($5 = '' or l.connector = $5)
        and ($6 = '' or l.condition = $6) and o.score >= $7 and o.confidence = any($8)
        order by o.score desc, o.net desc nulls last limit 200""", status, min_net, max_price, category, source,
        condition, min_score, levels)


@r.get("/opportunities/{oid}")
async def opportunity(oid: int, u: User):
    o = await pool().fetchrow(OPP + " where o.id = $1", oid)
    if not o:
        raise HTTPException(404, "Opportunité introuvable")
    return {**o, "history": await pool().fetch(
        "select at, price, shipping from nlk.listing_prices where listing_id = $1 order by at", o["listing_id"]),
        "ref_prices": await pool().fetch("""select kind, price, source, observed_on from nlk.ref_prices
            where ref_id = $1 order by observed_on desc limit 50""", o["ref_id"]),
        "item_id": await pool().fetchval("select id from nlk.items where opportunity_id = $1", oid)}


class Accept(BaseModel):
    seen_cost: Decimal = Money
    confirmed: bool = False


@r.post("/opportunities/{oid}/accept")
async def accept(oid: int, b: Accept, u: Admin):
    return await approvals.accept(oid, u["id"], b.seen_cost, b.confirmed)


class Refuse(BaseModel):
    reason: str | None = Field(None, max_length=300)


@r.post("/opportunities/{oid}/refuse")
async def refuse(oid: int, b: Refuse, u: Admin):
    await approvals.refuse(oid, u["id"], b.reason)
    return {"ok": True}


class Manual(BaseModel):
    title: str = Field(min_length=3, max_length=300)
    url: str = Field(pattern=r"^https?://\S+$", max_length=2000)
    price: Decimal = Money
    shipping: Decimal | None = Field(None, ge=0, le=10000)
    condition: Cond = "inconnu"
    marketplace: str = Field(min_length=2, max_length=60)


@r.post("/listings")
async def manual_listing(b: Manual, u: Admin):
    """Annonce trouvée à la main (Leboncoin, Vinted, brocante...) : même analyse que les autres."""
    ext = hashlib.sha256(b.url.split("#")[0].encode()).hexdigest()[:32]
    async with pool().acquire() as c, c.transaction():
        row, _ = await engine.upsert_listing(c, "manuel", Found(
            external_id=ext, title=b.title, url=b.url, price=b.price, shipping=b.shipping, condition=b.condition,
            marketplace=b.marketplace), None, None)
        o = await engine.evaluate(c, row, await engine.load_context(c))
    return {"listing_id": row["id"], "opportunity_id": o["id"] if o else None}


class Calc(BaseModel):
    resale: Decimal = Money
    price: Decimal = Money
    shipping: Decimal | None = Field(None, ge=0, le=10000)
    other: Decimal = Field(Decimal(0), ge=0, le=10000)
    category: str


@r.post("/calculate")
async def calculate(b: Calc, u: User):
    fee = await pool().fetchval("select ebay_fee_pct from nlk.categories where slug = $1", b.category)
    if fee is None:
        raise HTTPException(422, "Catégorie inconnue")
    s = await pool().fetchrow("select * from nlk.settings")
    return estimate(b.resale, b.price, b.shipping, fee, CostParams.from_settings(s), b.other).dict()


# --- Vérifier un objet -----------------------------------------------------

class Check(BaseModel):
    price: Decimal = Money
    shipping: Decimal | None = Field(None, ge=0, le=10000)
    other: Decimal = Field(Decimal(0), ge=0, le=10000)
    category: str
    prices: list[OnePrice] = Field([], max_length=50)


@r.post("/check")
async def check(b: Check, u: User):
    """Prix de revente à viser, puis verdict dès qu'au moins deux ventes conclues sont connues."""
    fee = await pool().fetchval("select ebay_fee_pct from nlk.categories where slug = $1", b.category)
    if fee is None:
        raise HTTPException(422, "Catégorie inconnue")
    s = await pool().fetchrow("select * from nlk.settings")
    p, args = CostParams.from_settings(s), (b.price, b.shipping, fee)
    goal = s["min_profit"]
    v = scoring.valuate([{"kind": "vendu", "price": x, "observed_on": date.today(), "days_to_sell": None}
                         for x in b.prices], date.today())
    est = estimate(v.resale, *args, p, b.other) if v.resale else None
    low = estimate(v.low, *args, p, b.other) if v.low else None
    capital = estimate(Decimal(0), *args, p, b.other).capital
    budget = await available(pool())
    if v.sold < 2:
        verdict = "inconnu"
    elif v.spread > 0.6:
        verdict = "incoherent"
    elif est.net < goal:
        verdict = "non"
    else:
        verdict = "oui" if low.net >= 0 and capital <= budget else "prudence"
    return {"break_even": resale_for(Decimal(0), *args, p, b.other), "goal_price": resale_for(goal, *args, p, b.other),
            "goal": goal, "capital": capital, "available": budget, "over_budget": capital > budget, "sold": v.sold,
            "verdict": verdict, "est": est.dict() if est else None, "net_low": low.net if low else None}


class Keep(Manual):
    title: str = Field(min_length=3, max_length=200)
    category: str
    prices: list[OnePrice] = Field(min_length=2, max_length=50)


CHECKED = "Vérification d'un objet"


@r.post("/check/keep")
async def keep(b: Keep, u: Admin):
    """Enregistre en une fois les prix de revente et l'annonce, puis l'analyse comme n'importe quelle autre."""
    words = matching.keywords(b.title)
    if not words:
        raise HTTPException(422, "Donnez un nom plus précis à l'objet")
    async with pool().acquire() as c, c.transaction():
        rid = await c.fetchval("select id from nlk.refs where not archived and lower(label) = lower($1) and category = $2 "
                               "order by id limit 1", b.title, b.category)
        if not rid:
            try:
                rid = await c.fetchval("insert into nlk.refs (label, category, include) values ($1,$2,$3) returning id",
                                       b.title, b.category, words)
            except ForeignKeyViolationError as e:
                raise HTTPException(422, "Catégorie inconnue") from e
        # Revérifier le même jour remplace le relevé précédent au lieu de compter deux fois les mêmes ventes.
        await c.execute("delete from nlk.ref_prices where ref_id = $1 and source = $2 and observed_on = current_date",
                        rid, CHECKED)
        await _add_prices(c, rid, "vendu", b.prices, CHECKED, date.today(), None)
        await audit(u["id"], "cote_creee", f"cote:{rid}", conn=c)
    await engine.reanalyse()
    return await manual_listing(b, u)


# --- Cotes -----------------------------------------------------------------

def _words(v: list[str]) -> list[str]:
    return [w.strip()[:80] for w in v if w.strip()][:20]


class Ref(BaseModel):
    label: str = Field(min_length=2, max_length=200)
    brand: str | None = Field(None, max_length=80)
    model: str | None = Field(None, max_length=80)
    category: str
    include: list[str] = []  # vide : déduit du nom
    exclude: list[str] = []
    condition: Literal["neuf", "occasion", "tous"] = "tous"

    _w = field_validator("include", "exclude")(_words)

    @model_validator(mode="after")
    def _need(self):
        self.include = self.include or matching.keywords(self.label)
        if not any(len(w) >= 2 for w in self.include):
            raise ValueError("Au moins un mot obligatoire est nécessaire")
        return self


class NewRef(Ref):
    prices: list[OnePrice] = Field([], max_length=50)  # ventes conclues, relevées aujourd'hui


class Price(BaseModel):
    kind: Literal["vendu", "affiche"]
    price: OnePrice | None = None
    prices: list[OnePrice] = Field([], max_length=50)
    source: str = Field(min_length=2, max_length=200)
    observed_on: date
    days_to_sell: int | None = Field(None, ge=0, le=3650)

    @field_validator("observed_on")
    @classmethod
    def _past(cls, v):
        if v > date.today():
            raise ValueError("La date est dans le futur")
        return v

    @model_validator(mode="after")
    def _some(self):
        self.prices = self.prices or ([self.price] if self.price else [])
        if not self.prices:
            raise ValueError("Ajoutez au moins un prix")
        return self


async def _add_prices(conn, rid: int, kind: str, prices: list[Decimal], source: str, day: date, days: int | None):
    await conn.executemany("""insert into nlk.ref_prices (ref_id, kind, price, source, observed_on, days_to_sell)
        values ($1,$2,$3,$4,$5,$6)""", [(rid, kind, p, source, day, days) for p in prices])


@r.get("/refs")
async def refs(u: User):
    rows = await pool().fetch("select * from nlk.refs where not archived order by label")
    by: dict[int, list] = {}
    for p in await pool().fetch("select * from nlk.ref_prices order by observed_on desc, id desc"):
        by.setdefault(p["ref_id"], []).append(p)
    return [{**x, "prices": by.get(x["id"], []),
             "valuation": scoring._val(scoring.valuate(by.get(x["id"], []), date.today()))} for x in rows]


@r.post("/refs")
async def add_ref(b: NewRef, u: Admin):
    try:
        async with pool().acquire() as c, c.transaction():
            rid = await c.fetchval("""insert into nlk.refs (label, brand, model, category, include, exclude, condition)
                values ($1,$2,$3,$4,$5,$6,$7) returning id""", b.label, b.brand, b.model, b.category, b.include,
                b.exclude, b.condition)
            await _add_prices(c, rid, "vendu", b.prices, "Relevé manuel", date.today(), None)
    except ForeignKeyViolationError as e:
        raise HTTPException(422, "Catégorie inconnue") from e
    await audit(u["id"], "cote_creee", f"cote:{rid}")
    await engine.reanalyse()
    return {"id": rid}


@r.put("/refs/{rid}")
async def edit_ref(rid: int, b: Ref, u: Admin):
    if (await pool().execute("""update nlk.refs set label=$2, brand=$3, model=$4, category=$5, include=$6, exclude=$7,
            condition=$8 where id=$1""", rid, b.label, b.brand, b.model, b.category, b.include, b.exclude,
            b.condition)) == "UPDATE 0":
        raise HTTPException(404, "Objet suivi introuvable")
    await engine.reanalyse()
    return {"ok": True}


@r.delete("/refs/{rid}")
async def archive_ref(rid: int, u: Admin):
    await pool().execute("update nlk.refs set archived = true where id = $1", rid)
    await audit(u["id"], "cote_archivee", f"cote:{rid}")
    await engine.reanalyse()
    return {"ok": True}


@r.post("/refs/{rid}/prices")
async def add_price(rid: int, b: Price, u: Admin):
    try:
        async with pool().acquire() as c, c.transaction():
            await _add_prices(c, rid, b.kind, b.prices, b.source, b.observed_on, b.days_to_sell)
    except ForeignKeyViolationError as e:
        raise HTTPException(404, "Objet suivi introuvable") from e
    await engine.reanalyse()
    return {"ok": True}


@r.delete("/ref-prices/{pid}")
async def del_price(pid: int, u: Admin):
    await pool().execute("delete from nlk.ref_prices where id = $1 and item_id is null", pid)
    await engine.reanalyse()
    return {"ok": True}


# --- Surveillances ---------------------------------------------------------

class Watch(BaseModel):
    label: str = Field(min_length=2, max_length=200)
    connector: str
    query: str = Field("", max_length=200)
    params: dict[str, str] = {}
    max_price: Decimal | None = Field(None, gt=0, le=100000)
    interval_s: int = Field(1800, ge=60, le=604800)
    enabled: bool = True

    @field_validator("params")
    @classmethod
    def _params(cls, v):
        return {k: s.strip()[:500] for k, s in v.items() if k in ("shop", "url", "senders", "condition") and s.strip()}


def _check_watch(b: Watch) -> None:
    if b.connector not in CONNECTORS:
        raise HTTPException(422, "Source inconnue")
    if b.connector == "shopify" and not b.params.get("shop"):
        raise HTTPException(422, "Indiquez le domaine de la boutique")
    if b.connector == "ebay" and not b.query.strip():
        raise HTTPException(422, "Indiquez des mots-clés")


@r.get("/watches")
async def watches(u: User):
    return await pool().fetch("""select w.*, c.min_interval_s, x.status last_status, x.error last_error, x.found, x.fresh,
            x.finished_at from nlk.watches w join nlk.connectors c on c.key = w.connector
        left join lateral (select * from nlk.runs where watch_id = w.id order by id desc limit 1) x on true
        order by w.label""")


@r.post("/watches")
async def add_watch(b: Watch, u: Admin):
    _check_watch(b)
    return {"id": await pool().fetchval("""insert into nlk.watches (label, connector, query, params, max_price,
        interval_s, enabled) values ($1,$2,$3,$4,$5,$6,$7) returning id""", b.label, b.connector, b.query, b.params,
        b.max_price, b.interval_s, b.enabled)}


@r.put("/watches/{wid}")
async def edit_watch(wid: int, b: Watch, u: Admin):
    _check_watch(b)
    await pool().execute("""update nlk.watches set label=$2, connector=$3, query=$4, params=$5, max_price=$6,
        interval_s=$7, enabled=$8, next_run=now() where id=$1""", wid, b.label, b.connector, b.query, b.params,
        b.max_price, b.interval_s, b.enabled)
    return {"ok": True}


@r.delete("/watches/{wid}")
async def del_watch(wid: int, u: Admin):
    await pool().execute("delete from nlk.watches where id = $1", wid)
    return {"ok": True}


@r.post("/watches/{wid}/run")
async def run_now(wid: int, u: Admin):
    w = await pool().fetchrow("""update nlk.watches set leased_until = now() + interval '5 minutes', last_run = now()
        where id = $1 and coalesce(leased_until, '-infinity') < now()
          and coalesce(last_run, '-infinity') < now() - interval '30 seconds' returning *""", wid)
    if not w:
        raise HTTPException(409, "Déjà lancée il y a moins de 30 secondes, ou en cours")
    try:
        return await engine.run_watch(w)
    finally:
        await pool().execute("update nlk.watches set leased_until = null where id = $1", wid)
