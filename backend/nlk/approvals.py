"""Validation humaine des achats. Aucun paiement, aucune donnée bancaire : accepter réserve le budget, c'est tout."""
from decimal import Decimal

from .budget import budget
from .connectors.base import Check, ConnectorError
from .db import pool
from .engine import apply_check, check_listing, evaluate, load_context, reanalyse
from .finance import fr
from .security import audit


class Refusal(Exception):
    """Règle métier non respectée ; le message est affiché tel quel."""

    def __init__(self, msg: str, code: str = "refus"):
        super().__init__(fr(msg))
        self.code = code


async def accept(opp_id: int, user_id: int, seen_cost: Decimal, confirmed: bool) -> dict:
    """`seen_cost` : coût affiché à l'écran. S'il a changé depuis, on redemande au lieu d'acheter à l'aveugle."""
    db = pool()
    listing = await db.fetchrow("""select l.* from nlk.listings l join nlk.opportunities o on o.listing_id = l.id
        where o.id = $1""", opp_id)
    if not listing:
        raise Refusal("Opportunité introuvable", "introuvable")
    try:
        chk = await check_listing(listing)
    except ConnectorError as e:
        chk = Check(None, note=f"Vérification impossible : {e}")
    if chk.active is None and not confirmed:
        raise Refusal(f"{chk.note}. Ouvrez l'annonce, vérifiez prix et disponibilité, puis confirmez.", "a_confirmer")

    async with db.acquire() as c:
        async with c.transaction():
            # Verrou unique sur les paramètres : deux validations simultanées ne peuvent pas dépenser le même euro.
            await c.execute("select 1 from nlk.settings for update")
            opp = await c.fetchrow("select * from nlk.opportunities where id = $1 for update", opp_id)
            if opp["status"] in ("acceptee", "refusee"):
                raise Refusal("Cette opportunité a déjà été traitée", "deja_traitee")
            fresh = await apply_check(c, listing, chk)
            opp = await evaluate(c, fresh, await load_context(c)) or None
            problem = _problem(opp, seen_cost, await budget(c))
            if not problem:
                ref = await c.fetchrow("select * from nlk.refs where id = $1", opp["ref_id"])
                item = await c.fetchval("""insert into nlk.items (opportunity_id, ref_id, title, category, source,
                    source_url, committed, est_resale, est_net) values ($1,$2,$3,$4,$5,$6,$7,$8,$9) returning id""",
                    opp_id, ref["id"], fresh["title"][:300], ref["category"], fresh["marketplace"], fresh["url"],
                    opp["cost"], opp["resale"], opp["net"])
                await c.execute("insert into nlk.item_events (item_id, to_status) values ($1, 'achat_valide')", item)
                await c.execute("""update nlk.opportunities set status='acceptee', decided_at=now(), decided_by=$2
                    where id=$1""", opp_id, user_id)
                await audit(user_id, "achat_accepte", f"opportunite:{opp_id}", c, cout=opp["cost"],
                            verification=chk.note)
        # La transaction est validée même en cas de problème : le prix actualisé reste enregistré.
    if problem:
        raise problem
    await reanalyse()  # le budget a baissé : les autres opportunités sont réévaluées
    return {"item_id": item, "url": fresh["url"], "verification": chk.note}


def _problem(opp, seen_cost: Decimal, b: dict) -> Refusal | None:
    if opp is None:
        return Refusal("Cette annonce ne correspond plus à aucun objet suivi", "expiree")
    if opp["status"] == "expiree":
        return Refusal("L'offre n'est plus disponible", "expiree")
    if opp["cost"] is None:
        return Refusal("Données insuffisantes : pas assez de prix de revente", "insuffisant")
    if any(r["niveau"] == "bloquant" for r in opp["analysis"]["risks"]):
        return Refusal("Un risque bloquant a été détecté sur cette annonce", "risque")
    if opp["cost"] > b["available"]:
        return Refusal(f"Budget insuffisant : {opp['cost']} € nécessaires, {max(b['available'], Decimal(0))} € "
                       "disponibles hors réserve", "budget")
    if opp["cost"] > seen_cost:
        return Refusal(f"Le coût est passé de {seen_cost} € à {opp['cost']} €. Relisez l'analyse avant de décider.",
                       "prix_change")
    if not opp["qualified"]:
        return Refusal("L'opportunité ne remplit pas vos critères : " + " ; ".join(opp["analysis"]["reasons"]),
                       "non_qualifiee")
    return None


async def refuse(opp_id: int, user_id: int, reason: str | None) -> None:
    r = await pool().execute("""update nlk.opportunities set status='refusee', qualified=false, decided_at=now(),
        decided_by=$2 where id=$1 and status in ('detectee','en_attente','expiree')""", opp_id, user_id)
    if r == "UPDATE 0":
        raise Refusal("Cette opportunité a déjà été traitée", "deja_traitee")
    await audit(user_id, "achat_refuse", f"opportunite:{opp_id}", motif=reason)
