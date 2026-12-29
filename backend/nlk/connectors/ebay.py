"""eBay Browse API (officielle). Sert à TROUVER des annonces.

Licence eBay : son contenu ne doit pas servir à « suggérer ou modéliser des prix » sans accord écrit. Ce module ne
calcule donc aucune cote : la revente estimée vient uniquement des prix relevés par l'utilisateur et de ses ventes.
"""
import base64
import time
from datetime import datetime
from decimal import Decimal
from urllib.parse import quote

from .base import Check, Connector, ConnectorError, Found, NotConfigured

HOSTS = {"production": "https://api.ebay.com", "sandbox": "https://api.sandbox.ebay.com"}
_tokens: dict[tuple, tuple[str, float]] = {}


def _dec(m: dict | None) -> Decimal | None:
    return Decimal(m["value"]) if m and m.get("value") is not None else None


def condition(cid: str | None) -> str:
    if not cid:
        return "inconnu"
    return "neuf" if cid in ("1000", "1500") else "occasion"


class Ebay(Connector):
    key, label = "ebay", "eBay"
    secret_names = ("ebay_client_id", "ebay_client_secret")

    @property
    def env(self) -> str:
        return "sandbox" if "-SBX-" in self.secrets.get("ebay_client_id", "") else "production"

    async def _token(self) -> str:
        if self.missing():
            raise NotConfigured("Clés eBay absentes")
        cid, sec = self.secrets["ebay_client_id"], self.secrets["ebay_client_secret"]
        tok, exp = _tokens.get((cid, sec), ("", 0))
        if time.time() < exp - 60:
            return tok
        r = await self._send("POST", HOSTS[self.env] + "/identity/v1/oauth2/token", headers={
            "Authorization": "Basic " + base64.b64encode(f"{cid}:{sec}".encode()).decode()},
            data={"grant_type": "client_credentials", "scope": "https://api.ebay.com/oauth/api_scope"})
        if r.status_code != 200:
            raise ConnectorError(f"eBay refuse les clés (HTTP {r.status_code})")
        j = r.json()
        _tokens[(cid, sec)] = (j["access_token"], time.time() + j["expires_in"])
        return j["access_token"]

    async def _get(self, path: str, **params):
        r = await self._send("GET", HOSTS[self.env] + "/buy/browse/v1" + path, params=params, headers={
            "Authorization": f"Bearer {await self._token()}", "X-EBAY-C-MARKETPLACE-ID": "EBAY_FR",
            "X-EBAY-C-ENDUSERCTX": "contextualLocation=country=FR", "Accept-Language": "fr-FR"})
        if r.status_code == 403:
            raise ConnectorError("eBay refuse l'accès à la Browse API : autorisation de production nécessaire")
        if r.status_code == 429:
            raise ConnectorError("Quota eBay atteint")
        if r.status_code != 404 and r.status_code >= 400:
            raise ConnectorError(f"Erreur eBay HTTP {r.status_code}")
        return r

    async def search(self, query, params, max_price):
        if not query:
            raise ConnectorError("Une recherche eBay exige des mots-clés")
        f = ["buyingOptions:{FIXED_PRICE}", "deliveryCountry:FR", "priceCurrency:EUR"]
        f.append(f"price:[1..{max_price}]" if max_price else "price:[1..]")
        cond = {"neuf": "conditions:{NEW}", "occasion": "conditions:{USED}"}.get(params.get("condition"))
        if cond:
            f.append(cond)
        r = await self._get("/item_summary/search", q=query, filter=",".join(f), sort="newlyListed", limit="50")
        return [self._parse(i) for i in r.json().get("itemSummaries", []) if i.get("price")]

    def _parse(self, i: dict) -> Found:
        s, ship = i.get("seller") or {}, None
        costs = [_dec(o.get("shippingCost")) for o in i.get("shippingOptions") or []]
        costs = [c for c in costs if c is not None]
        if costs:
            ship = min(costs)
        end = i.get("itemEndDate")
        fb = s.get("feedbackPercentage")
        return Found(external_id=i["itemId"], title=i["title"], url=i["itemWebUrl"], price=_dec(i["price"]),
                     currency=i["price"].get("currency", "EUR"), marketplace="eBay", shipping=ship,
                     image=(i.get("image") or {}).get("imageUrl"), condition=condition(i.get("conditionId")),
                     condition_label=i.get("condition"), brand=i.get("brand"), seller=s.get("username"),
                     seller_score=Decimal(str(fb)) if fb not in (None, "") else None,
                     seller_reviews=s.get("feedbackScore"),
                     ends_at=datetime.fromisoformat(end.replace("Z", "+00:00")) if end else None)

    async def check(self, listing, params):
        r = await self._get("/item/" + quote(listing["external_id"], safe=""))
        if r.status_code == 404:
            return Check(False, note="Annonce terminée ou supprimée")
        i = r.json()
        av = i.get("estimatedAvailabilities") or [{}]
        out = av[0].get("estimatedAvailabilityStatus") == "OUT_OF_STOCK"
        return Check(not out, self._parse(i), "Vérifié auprès d'eBay")
