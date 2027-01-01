"""Boutiques Shopify via leur catalogue UCP public, l'interface que Shopify met à disposition des agents.

Aucune clé : chaque requête présente un « profil d'agent ». Doc : shopify.dev/docs/agents/catalog/storefront-catalog
"""
import json
from decimal import Decimal

from ..config import config
from .base import Check, Connector, ConnectorError, Found, public_host

VERSION = "2026-08-25"
EXAMPLE = f"https://shopify.dev/ucp/agent-profiles/examples/{VERSION}/valid-with-capabilities.json"
_DOC, _SCHEMA = "https://shopify.dev/docs/agents/catalog/", f"https://shopify.dev/ucp/schemas/{VERSION}/"
_UCP = f"https://ucp.dev/{VERSION}/"
_BASE = ["dev.ucp.shopping.catalog.lookup", "dev.ucp.shopping.catalog.search"]
PROFILE = {"ucp": {"version": VERSION, "payment_handlers": {}, "services": {"dev.ucp.shopping": [{
    "version": VERSION, "spec": _UCP + "specification/overview", "transport": "mcp",
    "schema": _UCP + "services/shopping/mcp.openrpc.json"}]}, "capabilities": {
    "dev.shopify.catalog": [{"version": VERSION, "spec": _DOC + "storefront-catalog",
                             "schema": _SCHEMA + "shopify_catalog.json", "extends": _BASE}],
    "dev.shopify.catalog.global": [{"version": VERSION, "spec": _DOC + "global-catalog",
                                    "schema": _SCHEMA + "shopify_catalog_global.json", "extends": _BASE}],
    "dev.ucp.shopping.catalog.search": [{"version": VERSION, "spec": _UCP + "specification/catalog/search",
                                         "schema": _UCP + "schemas/shopping/catalog_search.json"}],
    "dev.ucp.shopping.catalog.lookup": [{"version": VERSION, "spec": _UCP + "specification/catalog/lookup",
                                         "schema": _UCP + "schemas/shopping/catalog_lookup.json"}]}}}


def profile_url() -> str:
    u = config().public_url.rstrip("/")
    return f"{u}/ucp-agent.json" if u.startswith("https://") else EXAMPLE


def _amt(m: dict | None) -> Decimal | None:
    return (Decimal(m["amount"]) / 100).quantize(Decimal("0.01")) if m and m.get("amount") is not None else None


class Shopify(Connector):
    key, label, shop = "shopify", "Boutiques Shopify", True

    async def _call(self, shop: str, tool: str, catalog: dict) -> dict:
        host = await public_host("https://" + shop)
        catalog["context"] = {"address_country": "FR", "language": "fr", "currency": "EUR"}
        r = await self._send("POST", f"https://{host}/api/ucp/mcp", headers={"Accept": "application/json"}, json={
            "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": tool, "arguments": {
                "meta": {"ucp-agent": {"profile": profile_url()}}, "catalog": catalog}}})
        if r.status_code != 200:
            raise ConnectorError(f"{shop} n'offre pas de catalogue public aux agents (HTTP {r.status_code})")
        try:
            res = r.json()
            if "error" in res:
                raise ConnectorError(f"{shop} : {str(res['error'].get('message'))[:200]}")
            res = res["result"]
            data = res.get("structuredContent") or json.loads(res["content"][0]["text"])
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise ConnectorError(f"Réponse illisible de {shop}") from e
        if res.get("isError"):
            raise ConnectorError(f"{shop} a refusé la requête")
        return data

    @staticmethod
    def shop_of(params: dict) -> str:
        s = (params.get("shop") or "").strip().lower().removeprefix("https://").removeprefix("http://").split("/")[0]
        if not s:
            raise ConnectorError("Domaine de la boutique manquant")
        return s

    async def search(self, query, params, max_price):
        shop = self.shop_of(params)
        d = await self._call(shop, "search_catalog", {"query": query or "", "pagination": {"limit": 50}})
        out = [f for p in d.get("products", []) for f in self._variants(p, shop, params)]
        return [f for f in out if f.active and (max_price is None or f.price <= max_price)]

    def _variants(self, p: dict, shop: str, params: dict) -> list[Found]:
        out, img = [], ((p.get("media") or [{}])[0]).get("url")
        for v in p.get("variants", []):
            price, vt = _amt(v.get("price")), v.get("title")
            if price is None:
                continue
            url = p.get("url") or v.get("url") or f"https://{shop}/products/{p.get('handle', '')}"
            out.append(Found(
                external_id=f"{shop}:{v['id']}", url=url, price=price, currency=v["price"].get("currency", "EUR"),
                title=p["title"] + (f" - {vt}" if vt and vt != "Default Title" else ""), marketplace=shop,
                image=((v.get("media") or [{}])[0]).get("url") or img, condition=params.get("condition") or "neuf",
                seller=shop, list_price=_amt(v.get("list_price")),
                active=bool((v.get("availability") or {}).get("available"))))
        return out

    async def check(self, listing, params):
        shop, _, vid = listing["external_id"].partition(":")
        d = await self._call(shop, "lookup_catalog", {"ids": [vid]})
        found = [f for p in d.get("products", []) for f in self._variants(p, shop, params)
                 if f.external_id == listing["external_id"]]
        if not found:
            return Check(False, note="Produit retiré de la boutique")
        return Check(found[0].active, found[0], f"Vérifié auprès de {shop}")
