"""Achats, stock, ventes, annonces, finances et tableau de bord."""
from datetime import date
from decimal import Decimal
from typing import Literal

from asyncpg import ForeignKeyViolationError
from fastapi import APIRouter, HTTPException, Response, UploadFile
from pydantic import BaseModel, Field

from .. import drafts, stock
from ..budget import budget
from ..db import pool
from ..engine import reanalyse
from ..security import audit
from .deps import Admin, User

r = APIRouter(prefix="/api", tags=["activité"])
Amount = Field(None, ge=0, le=100000, max_digits=12, decimal_places=2)
Url = Field(None, pattern=r"^https?://\S+$", max_length=2000)


@r.get("/items")
async def items(u: User):
    return await pool().fetch("""select i.*, c.label category_label,
        (select min(id) from nlk.item_photos p where p.item_id = i.id) photo_id, r.label ref_label
        from nlk.items i join nlk.categories c on c.slug = i.category left join nlk.refs r on r.id = i.ref_id
        order by i.updated_at desc""")


@r.get("/items/{iid}")
async def item(iid: int, u: User):
    i = await pool().fetchrow("select * from nlk.items where id = $1", iid)
    if not i:
        raise HTTPException(404, "Objet introuvable")
    return {**i, "next": stock.FLOW[i["status"]],
            "events": await pool().fetch("select at, to_status from nlk.item_events where item_id=$1 order by at", iid),
            "photos": [p["id"] for p in await pool().fetch(
                "select id from nlk.item_photos where item_id = $1 order by id", iid)],
            "drafts": await pool().fetch("select * from nlk.drafts where item_id = $1 order by platform", iid)}


class NewItem(BaseModel):
    title: str = Field(min_length=2, max_length=300)
    category: str
    source: str = Field(min_length=2, max_length=60)
    source_url: str | None = Url
    ref_id: int | None = None
    paid_price: Decimal = Field(ge=0, le=100000, max_digits=12, decimal_places=2)
    paid_shipping: Decimal = Field(Decimal(0), ge=0, le=100000, max_digits=12, decimal_places=2)
    purchased_on: date | None = None


@r.post("/items")
async def add_item(b: NewItem, u: Admin):
    """Achat fait en dehors de l'application (brocante, main propre...)."""
    async with pool().acquire() as c, c.transaction():
        try:
            iid = await c.fetchval("""insert into nlk.items (title, category, source, source_url, ref_id, committed)
                values ($1,$2,$3,$4,$5,0) returning id""", b.title, b.category, b.source, b.source_url, b.ref_id)
        except ForeignKeyViolationError as e:
            raise HTTPException(422, "Catégorie ou objet suivi inconnu") from e
        await stock.update_item(c, iid, {"paid_price": b.paid_price, "paid_shipping": b.paid_shipping,
                                         "purchased_on": b.purchased_on}, "commande", u["id"])
    await reanalyse()
    return {"id": iid}


class Patch(BaseModel):
    to: str | None = None
    title: str | None = Field(None, min_length=2, max_length=300)
    paid_price: Decimal | None = Amount
    paid_shipping: Decimal | None = Amount
    other_costs: Decimal | None = Amount
    refund: Decimal | None = Amount
    purchased_on: date | None = None
    tracking_in: str | None = Field(None, max_length=100)
    received_state: str | None = Field(None, max_length=200)
    notes: str | None = Field(None, max_length=4000)
    sale_platform: str | None = Field(None, max_length=60)
    sale_url: str | None = Url
    listed_on: date | None = None
    sale_price: Decimal | None = Amount
    sale_shipping: Decimal | None = Amount
    sale_fees: Decimal | None = Amount
    ship_out_paid: Decimal | None = Amount
    packaging_paid: Decimal | None = Amount
    social_charges: Decimal | None = Amount
    sold_on: date | None = None
    tracking_out: str | None = Field(None, max_length=100)


@r.patch("/items/{iid}")
async def patch_item(iid: int, b: Patch, u: Admin):
    ch = b.model_dump(exclude_unset=True, exclude={"to"})
    if ch.get("title", "") is None:
        ch.pop("title")
    async with pool().acquire() as c, c.transaction():
        row = await stock.update_item(c, iid, ch, b.to, u["id"])
    await reanalyse()
    return row


MAGIC = {b"\xff\xd8\xff": "image/jpeg", b"\x89PNG": "image/png", b"RIFF": "image/webp"}


@r.post("/items/{iid}/photos")
async def add_photo(iid: int, file: UploadFile, u: Admin):
    data = await file.read(2_000_001)
    mime = next((m for k, m in MAGIC.items() if data.startswith(k)), None)
    if not mime or len(data) > 2_000_000:
        raise HTTPException(422, "Image JPEG, PNG ou WebP de 2 Mo maximum")
    if await pool().fetchval("select count(*) from nlk.item_photos where item_id = $1", iid) >= 10:
        raise HTTPException(422, "10 photos maximum par objet")
    try:
        return {"id": await pool().fetchval(
            "insert into nlk.item_photos (item_id, mime, data) values ($1,$2,$3) returning id", iid, mime, data)}
    except ForeignKeyViolationError as e:
        raise HTTPException(404, "Objet introuvable") from e


@r.get("/photos/{pid}")
async def photo(pid: int, u: User):
    p = await pool().fetchrow("select mime, data from nlk.item_photos where id = $1", pid)
    if not p:
        raise HTTPException(404, "Photo introuvable")
    return Response(p["data"], media_type=p["mime"], headers={"Cache-Control": "private, max-age=86400"})


@r.delete("/photos/{pid}")
async def del_photo(pid: int, u: Admin):
    await pool().execute("delete from nlk.item_photos where id = $1", pid)
    return {"ok": True}


# --- Annonces de revente ---------------------------------------------------

async def _platforms() -> list[dict]:
    return drafts.platforms(await pool().fetchval("select vinted_pro from nlk.settings"))


@r.get("/sell-platforms")
async def sell_platforms(u: User):
    return await _platforms()


class DraftReq(BaseModel):
    platform: str
    ai: bool = False


@r.post("/items/{iid}/draft")
async def make_draft(iid: int, b: DraftReq, u: Admin):
    if b.platform not in {p["key"] for p in await _platforms()}:
        raise HTTPException(422, "Cette plateforme n'accepte pas la revente de stock avec votre compte")
    i = await pool().fetchrow("select * from nlk.items where id = $1", iid)
    if not i:
        raise HTTPException(404, "Objet introuvable")
    ref = await pool().fetchrow("select * from nlk.refs where id = $1", i["ref_id"])
    photos = await pool().fetchval("select count(*) from nlk.item_photos where item_id = $1", iid)
    try:
        d = await drafts.with_claude(i, ref, b.platform) if b.ai else drafts.template(i, ref, b.platform)
    except (RuntimeError, OSError) as e:
        raise HTTPException(502, str(e)) from e
    return await pool().fetchrow("""insert into nlk.drafts (item_id, platform, title, description, price, keywords,
            missing, engine) values ($1,$2,$3,$4,$5,$6,$7,$8)
        on conflict (item_id, platform) do update set title=excluded.title, description=excluded.description,
            price=excluded.price, keywords=excluded.keywords, missing=excluded.missing, engine=excluded.engine,
            updated_at=now() returning *""", iid, b.platform, d["title"], d["description"], i["est_resale"],
        d["keywords"], drafts.missing_info(i, ref, photos), d["engine"])


class DraftEdit(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: str = Field(max_length=8000)
    price: Decimal | None = Amount


@r.put("/items/{iid}/draft/{platform}")
async def edit_draft(iid: int, platform: str, b: DraftEdit, u: Admin):
    await pool().execute("""update nlk.drafts set title=$3, description=$4, price=$5, updated_at=now()
        where item_id=$1 and platform=$2""", iid, platform, b.title, b.description, b.price)
    return {"ok": True}


# --- Finances --------------------------------------------------------------

@r.get("/ledger")
async def ledger(u: User):
    return {"budget": await budget(pool()), "entries": await pool().fetch(
        "select * from nlk.ledger order by at desc, id desc limit 500")}


class Entry(BaseModel):
    kind: Literal["apport", "retrait", "depense"]
    amount: Decimal = Field(gt=0, le=100000, max_digits=12, decimal_places=2)
    note: str = Field(min_length=2, max_length=300)


@r.post("/ledger")
async def add_entry(b: Entry, u: Admin):
    amount = b.amount if b.kind == "apport" else -b.amount
    async with pool().acquire() as c, c.transaction():
        await c.execute("select 1 from nlk.settings for update")
        await c.execute("insert into nlk.ledger (kind, amount, note) values ($1,$2,$3)", b.kind, amount, b.note)
        if await c.fetchval("select sum(amount) from nlk.ledger") < 0:
            raise HTTPException(409, "Trésorerie insuffisante")
        await audit(u["id"], "ecriture", b.kind, c, montant=amount, note=b.note)
    await reanalyse()
    return {"ok": True}


@r.get("/dashboard")
async def dashboard(u: User):
    db = pool()
    k = await db.fetchrow("""select
        (select -coalesce(sum(amount),0) from nlk.ledger where kind = 'achat') invested,
        (select -coalesce(sum(amount),0) from nlk.ledger where kind in ('achat','frais_vente','charges','depense')) spent,
        (select coalesce(sum(amount),0) from nlk.ledger where kind = 'vente') revenue,
        (select -coalesce(sum(amount),0) from nlk.ledger where kind = 'depense') overheads,
        (select coalesce(sum(real_net),0) from nlk.items) realised,
        (select coalesce(sum(est_net),0) from nlk.items where status not in ('vendu','expedie','termine','annule')) expected,
        (select coalesce(sum(coalesce(paid_price + paid_shipping + other_costs, committed)),0) from nlk.items
          where status not in ('vendu','expedie','termine','annule')) locked,
        (select count(*) from nlk.items where status not in ('achat_valide','annule')) bought,
        (select count(*) from nlk.items where status in ('vendu','expedie','termine')) sold,
        (select count(*) from nlk.items where status in ('recu','a_photographier','pret','en_vente')) in_stock,
        (select count(*) from nlk.opportunities) detected,
        (select count(*) from nlk.opportunities where status = 'en_attente') pending""")
    return {**k, "budget": await budget(db),
        "setup": await db.fetchrow("""select exists(select 1 from nlk.ref_prices where kind = 'vendu') prices,
            exists(select 1 from nlk.watches where enabled) watches,
            (select count(*) = 2 from nlk.secrets where name in ('telegram_token', 'telegram_chat_id')) alerts"""),
        "best": await db.fetch("""select o.id, o.score, o.net, o.confidence, l.title, l.price, l.image, l.marketplace
            from nlk.opportunities o join nlk.listings l on l.id = o.listing_id where o.status = 'en_attente'
            order by o.score desc, o.net desc limit 5"""),
        "capital": await db.fetch("""select day, sum(s) over (order by day) as value from (
            select (at at time zone 'Europe/Paris')::date as day, sum(amount) s from nlk.ledger group by 1) x order by day"""),
        "profits": await db.fetch("""select sold_on as day, sum(sum(real_net)) over (order by sold_on) as value
            from nlk.items where real_net is not null group by sold_on order by sold_on"""),
        "by_category": await db.fetch("""select c.label, count(*) n, sum(coalesce(paid_price + paid_shipping + other_costs, committed)) value
            from nlk.items i join nlk.categories c on c.slug = i.category where i.status <> 'annule'
            group by c.label order by value desc"""),
        "by_source": await db.fetch("""select source as label, count(*) n, sum(real_net) as value, avg(real_net) avg_net
            from nlk.items where real_net is not null group by source order by value desc"""),
        "gap": await db.fetchrow("""select avg(real_net) avg_net, avg(est_net) filter (where est_net is not null) avg_est,
            avg(real_net - est_net) avg_gap from nlk.items where real_net is not null""")}
