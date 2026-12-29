"""Capital : tout est déduit du livre de caisse, rien n'est stocké en double."""
from decimal import Decimal


async def budget(conn) -> dict:
    r = await conn.fetchrow("""select
        (select coalesce(sum(amount), 0) from nlk.ledger) cash,
        (select coalesce(sum(committed), 0) from nlk.items where status = 'achat_valide') committed,
        (select safety_reserve from nlk.settings) reserve""")
    d = dict(r)
    d["available"] = r["cash"] - r["reserve"] - r["committed"]
    return d


async def available(conn) -> Decimal:
    return (await budget(conn))["available"]
