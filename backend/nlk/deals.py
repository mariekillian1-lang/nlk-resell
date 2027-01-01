"""« Acheter ici, revendre là » : annonces d'occasion en stock, lues en direct dans le catalogue mondial de Shopify.

Accès officiel sans clé (shopify.dev/docs/agents/catalog/global-catalog). Ses règles sont appliquées ici :
recherche seulement quand l'utilisateur ouvre la page, prix gardés 10 minutes au plus et en mémoire seulement,
jamais en base, liens transmis tels quels.
"""
import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from decimal import Decimal
from statistics import median
from urllib.parse import urlsplit

from . import engine, matching
from .connectors.base import ConnectorError
from .connectors.registry import http_client
from .connectors.shopify import _amt, profile_url

URL = "https://catalog.shopify.com/api/ucp/mcp"
# Union européenne seulement : pas de douane ni de TVA à l'import.
FROM = ["FR", "BE", "LU", "DE", "ES", "IT", "NL", "PT", "AT", "IE"]
TTL, GAP = 540, 1.1  # secondes : durée de vie (limite Shopify : 600) et écart entre deux appels
MIN_SHOPS = 3        # en dessous, aucune estimation du prix de revente

# Ce qui n'est pas l'objet complet et ordinaire : cartouche nue, accessoire, code, pack, import, version rare, carte à jouer.
NOT_PLAIN = ["cartouche", "cartouches", "cartuccia", "cartucho", "cartridge", "loose", "modul", "nur spiel", "sans boite",
             "case", "starter kit", "bundle", "limited", "collector", "graded", "grade", "jp", "jap", "japan", "japon",
             "japonais", "import", "boite de protection", "boite vide", "notice", "key", "digital", "eshop", "controller",
             "coffret", "booster", "promo", "carte", "card", "x o y", "x y", "journal", "livre", "ost", "upgrade"]
FOREIGN = ["gioco", "usato", "versione", "gebraucht", "mit ovp", "fur die", "usado", "juego", "jogo"]

ABROAD = re.compile(r"\((DE|GB|UK|US|USA|IT|ES|NL|NTSC)\)")

log = logging.getLogger("nlk.deals")
_cache: dict[str, tuple[float, list]] = {}
_lock = asyncio.Lock()
_last = 0.0


@dataclass(frozen=True)
class Offer:
    title: str
    url: str
    shop: str
    price: Decimal
    shipping: Decimal | None
    image: str | None
    foreign: bool

    @property
    def total(self) -> Decimal:
        return self.price + (self.shipping or 0)


def query_for(label: str, group: str) -> str:
    console = group.removeprefix("Jeux ")
    return label if console == group or console.split()[-1].lower() in label.lower().split() else f"{label} {console}"


def parse(products: list[dict], include: list[str], exclude: list[str]) -> list[Offer]:
    """Offres du bon objet, en euros, disponibles, complètes. Une seule par boutique : la moins chère."""
    best: dict[str, Offer] = {}
    for p in products:
        title = p.get("title") or ""
        if not matching.matches(title, include, [*exclude, *NOT_PLAIN]) or matching.flags(title)[0]:
            continue
        for v in p.get("variants") or []:
            price, url, seller = _amt(v.get("price")), v.get("url") or "", v.get("seller") or {}
            if (not price or v["price"].get("currency") != "EUR" or urlsplit(url).scheme != "https"
                    or "secondhand" not in (v.get("condition") or [])
                    or not (v.get("availability") or {}).get("available") or not seller.get("name")):
                continue
            ships = [_amt(o.get("total")) for m in (v.get("fulfillment") or {}).get("methods", [])
                     for o in m.get("options", []) if (o.get("total") or {}).get("currency") == "EUR"]
            ships = [s for s in ships if s is not None]
            img = ((v.get("media") or p.get("media") or [{}])[0]).get("url")
            o = Offer(title, url, re.sub(r"\s*P\.?\s?IVA.*", "", seller["name"]).strip()[:40], price, min(ships) if ships else None, img,
                      bool(ABROAD.search(title)) or any(matching.has(matching.norm(title), w) for w in FOREIGN))
            k = seller.get("id") or o.shop
            if k not in best or o.total < best[k].total:
                best[k] = o
    offers = list(best.values())
    if len(offers) >= MIN_SHOPS:  # un prix sans rapport avec les autres ne désigne pas le même objet
        m = median(o.price for o in offers)
        offers = [o for o in offers if m * Decimal("0.4") <= o.price <= m * Decimal("2.5")]
    return sorted(offers, key=lambda o: o.total)


async def _fetch(query: str) -> list[dict]:
    global _last
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": "search_catalog", "arguments": {
        "meta": {"ucp-agent": {"profile": profile_url()}}, "catalog": {
            "query": query, "context": {"address_country": "FR", "language": "fr", "currency": "EUR"},
            "filters": {"ships_to": {"country": "FR"}, "ships_from": [{"country": c} for c in FROM],
                        "available": True, "condition": ["secondhand"]}}}}}
    async with http_client() as http:
        for _ in range(4):
            await asyncio.sleep(max(0, _last + GAP - time.monotonic()))
            _last = time.monotonic()
            try:
                r = await http.post(URL, json=body)
                d = r.json()
            except Exception as e:
                raise ConnectorError("Le catalogue des boutiques ne répond pas. Réessayez dans un moment.") from e
            err = d.get("error") or {}
            if r.status_code == 429 or "rate limit" in str(err.get("message")).lower():
                await asyncio.sleep(1.5)  # la source demande de ralentir : on attend
                continue
            try:
                res = d["result"]
                if res.get("isError"):
                    raise KeyError
                return (res.get("structuredContent") or json.loads(res["content"][0]["text"]))["products"]
            except (KeyError, IndexError, TypeError, ValueError) as e:
                log.warning("catalogue mondial : HTTP %s, %s", r.status_code, str(err)[:300])
                raise ConnectorError("Réponse inattendue du catalogue des boutiques.") from e
    raise ConnectorError("Trop de recherches à la suite. Réessayez dans une minute.")


async def offers_for(key: str, query: str, include: list[str], exclude: list[str]) -> list[Offer]:
    async with _lock:  # une seule recherche à la fois, même si la page est ouverte deux fois
        now = time.monotonic()
        for k in [k for k, (t, _) in _cache.items() if now - t > TTL]:
            del _cache[k]
        if key not in _cache:
            await engine.consume("shopify")
            _cache[key] = (time.monotonic(), parse(await _fetch(query), include, exclude))
        return _cache[key][1]
