"""Cycle de vie d'un objet acheté, et écritures comptables qui en découlent."""
from datetime import date
from decimal import Decimal

from .approvals import Refusal
from .finance import ebay_fees, money, real_net
from .security import audit

D = Decimal
FLOW = {
    "achat_valide": ["commande", "annule"], "commande": ["en_livraison", "recu", "annule"],
    "en_livraison": ["recu", "annule"], "recu": ["a_photographier", "pret", "annule"],
    "a_photographier": ["pret"], "pret": ["en_vente", "a_photographier"], "en_vente": ["vendu", "pret"],
    "vendu": ["expedie", "en_vente"], "expedie": ["termine", "en_vente"], "termine": [], "annule": [],
}
BOUGHT = set(FLOW) - {"achat_valide"}
SOLD = {"vendu", "expedie", "termine"}
EDITABLE = {"title", "category", "paid_price", "paid_shipping", "other_costs", "purchased_on", "tracking_in",
            "received_state", "notes", "sale_platform", "sale_url", "listed_on", "sale_price", "sale_shipping",
            "sale_fees", "ship_out_paid", "packaging_paid", "social_charges", "sold_on", "tracking_out", "refund"}


def expected_entries(i: dict) -> dict[str, Decimal]:
    """Ce que le livre de caisse doit contenir pour cet objet, vu son état actuel."""
    z, s = D(0), i["status"]
    spent = (i["paid_price"] or z) + (i["paid_shipping"] or z) + i["other_costs"]
    sold = s in SOLD
    return {
        "achat": -(spent - i["refund"]) if s in BOUGHT else z,
        "vente": (i["sale_price"] or z) + (i["sale_shipping"] or z) if sold else z,
        "frais_vente": -((i["sale_fees"] or z) + (i["ship_out_paid"] or z) + (i["packaging_paid"] or z)) if sold else z,
        "charges": -(i["social_charges"] or z) if sold else z,
    }


async def _sync_ledger(conn, i: dict) -> None:
    """Écrit seulement l'écart avec l'existant : corriger un montant ajoute une contre-passation, rien n'est effacé."""
    have = {r["kind"]: r["s"] for r in await conn.fetch(
        "select kind, sum(amount) s from nlk.ledger where item_id = $1 group by kind", i["id"])}
    for kind, want in expected_entries(i).items():
        delta = want - have.get(kind, D(0))
        if delta:
            await conn.execute("insert into nlk.ledger (kind, amount, item_id, note) values ($1,$2,$3,$4)", kind, delta,
                               i["id"], ("Ajustement : " if kind in have else "") + i["title"][:150])


async def update_item(conn, item_id: int, changes: dict, to: str | None, user_id: int) -> dict:
    """À appeler dans une transaction."""
    await conn.execute("select 1 from nlk.settings for update")
    cur = await conn.fetchrow("select * from nlk.items where id = $1 for update", item_id)
    if not cur:
        raise Refusal("Objet introuvable", "introuvable")
    i = dict(cur) | {k: v for k, v in changes.items() if k in EDITABLE}
    for k in ("other_costs", "refund"):
        i[k] = i[k] or D(0)
    if to and to != cur["status"]:
        if to not in FLOW[cur["status"]]:
            raise Refusal(f"Passage impossible de « {cur['status']} » à « {to} »", "transition")
        i["status"] = to
        if to == "en_vente":
            i["listed_on"] = i["listed_on"] or date.today()
    if i["status"] in BOUGHT - {"annule"} and i["paid_price"] is None:
        raise Refusal("Indiquez le prix réellement payé", "champ")
    if i["status"] in BOUGHT:
        i["paid_shipping"] = i["paid_shipping"] or D(0)
        i["purchased_on"] = i["purchased_on"] or date.today()
    if i["status"] == "annule" and i["refund"] > (i["paid_price"] or 0) + (i["paid_shipping"] or 0) + i["other_costs"]:
        raise Refusal("Le remboursement dépasse le montant payé", "champ")
    if i["status"] in SOLD:
        await _complete_sale(conn, i)
    else:
        i["real_net"] = None

    cols = sorted(EDITABLE | {"status", "real_net"})
    sets = ", ".join(f"{c} = ${n}" for n, c in enumerate(cols, 2))
    row = dict(await conn.fetchrow(f"update nlk.items set {sets}, updated_at = now() where id = $1 returning *",
                                   item_id, *[i[c] for c in cols]))
    await _sync_ledger(conn, row)
    if await conn.fetchval("select sum(amount) from nlk.ledger") < 0:
        raise Refusal("Ce montant dépasse la trésorerie. Enregistrez d'abord un apport dans Finances.", "budget")
    await _own_sale_as_reference(conn, row)
    if row["status"] != cur["status"]:
        await conn.execute("insert into nlk.item_events (item_id, from_status, to_status) values ($1,$2,$3)", item_id,
                           cur["status"], row["status"])
    await audit(user_id, "objet_modifie", f"objet:{item_id}", conn, statut=row["status"], champs=sorted(changes))
    return row


async def _complete_sale(conn, i: dict) -> None:
    if i["sale_price"] is None or not i["sale_platform"]:
        raise Refusal("Indiquez le prix de vente et la plateforme", "champ")
    s = await conn.fetchrow("select * from nlk.settings")
    i["sold_on"] = i["sold_on"] or date.today()
    i["sale_shipping"] = i["sale_shipping"] or D(0)
    revenue = i["sale_price"] + i["sale_shipping"]
    if i["sale_fees"] is None:
        if i["sale_platform"].strip().lower() != "ebay":
            raise Refusal("Indiquez les frais prélevés par la plateforme (0 s'il n'y en a pas)", "champ")
        rate = await conn.fetchval("select ebay_fee_pct from nlk.categories where slug = $1", i["category"])
        i["sale_fees"] = ebay_fees(revenue, rate, s["fee_vat_pct"])
    if i["ship_out_paid"] is None:
        i["ship_out_paid"] = s["ship_out_cost"]
    if i["packaging_paid"] is None:
        i["packaging_paid"] = s["packaging_cost"]
    if i["social_charges"] is None:
        i["social_charges"] = money(revenue * s["social_rate_pct"] / 100)
    i["real_net"] = real_net(sale_price=i["sale_price"], sale_shipping=i["sale_shipping"], sale_fees=i["sale_fees"],
                             ship_out=i["ship_out_paid"], packaging=i["packaging_paid"], social=i["social_charges"],
                             paid_price=i["paid_price"], paid_shipping=i["paid_shipping"], other=i["other_costs"])


async def _own_sale_as_reference(conn, i: dict) -> None:
    """Une vraie vente est la meilleure donnée possible : elle alimente la cote."""
    await conn.execute("delete from nlk.ref_prices where item_id = $1", i["id"])
    if i["status"] in SOLD and i["ref_id"] and i["sale_price"] > 0:
        days = (i["sold_on"] - i["listed_on"]).days if i["listed_on"] else None
        await conn.execute("""insert into nlk.ref_prices (ref_id, kind, price, source, observed_on, days_to_sell, item_id)
            values ($1,'vendu',$2,$3,$4,$5,$6)""", i["ref_id"], i["sale_price"], f"Ma vente ({i['sale_platform']})",
            i["sold_on"], max(days, 0) if days is not None else None, i["id"])
