"""Flux RSS publics de bons plans (Dealabs par défaut). Le flux est fait pour être lu par des logiciels."""
import hashlib
from urllib.parse import urljoin, urlsplit

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from ..matching import detect_condition
from .base import Connector, ConnectorError, Found, parse_price, public_host

DEFAULT = "https://www.dealabs.com/rss/nouveaux"
PEPPER, MEDIA = "{http://www.pepper.com/rss}", "{http://search.yahoo.com/mrss/}"


class Rss(Connector):
    key, label, structured = "rss", "Flux de bons plans (RSS)", False

    async def search(self, query, params, max_price):
        url = params.get("url") or DEFAULT
        for _ in range(4):
            await public_host(url)
            r = await self._send("GET", url)
            if r.status_code not in (301, 302, 303, 307, 308):
                break
            url = urljoin(url, r.headers.get("location", ""))
        if r.status_code != 200:
            raise ConnectorError(f"Flux indisponible (HTTP {r.status_code})")
        out = parse(r.content, urlsplit(url).hostname.removeprefix("www."))
        words = [w for w in query.lower().split() if w]
        return [f for f in out if (max_price is None or f.price <= max_price)
                and all(w in f.title.lower() for w in words)]


def parse(xml: bytes, site: str) -> list[Found]:
    try:
        root = ElementTree.fromstring(xml)
    except (ElementTree.ParseError, DefusedXmlException) as e:
        raise ConnectorError("Flux RSS illisible") from e
    out = []
    for it in root.iter("item"):
        title, link = (it.findtext("title") or "").strip(), (it.findtext("link") or "").strip()
        m = it.find(PEPPER + "merchant")
        price = parse_price(m.get("price") if m is not None else None) or parse_price(title)
        if not title or not price or not link.startswith("https://"):
            continue  # sans prix lisible, on n'invente rien
        merchant = m.get("name") if m is not None else None
        img = it.find(MEDIA + "content")
        gid = it.findtext("guid") or link
        out.append(Found(external_id=hashlib.sha256(gid.encode()).hexdigest()[:32], title=title, url=link, price=price,
                         marketplace=f"{merchant} via {site}" if merchant else site, seller=merchant,
                         image=img.get("url") if img is not None else None,
                         condition=detect_condition(title)))
    return out
