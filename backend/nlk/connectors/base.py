"""Contrat commun des connecteurs. Un connecteur ne fait que lire une source autorisée."""
import ipaddress
import re
import socket
from asyncio import get_running_loop
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from urllib.parse import urlsplit

import httpx

UA = "NLKResellAI/1.0"


class ConnectorError(Exception):
    """Erreur de source, avec un message destiné à l'utilisateur."""


class NotConfigured(ConnectorError):
    pass


@dataclass
class Found:
    external_id: str
    title: str
    url: str
    price: Decimal
    marketplace: str
    shipping: Decimal | None = None
    currency: str = "EUR"
    image: str | None = None
    condition: str = "inconnu"
    condition_label: str | None = None
    brand: str | None = None
    seller: str | None = None
    seller_score: Decimal | None = None
    seller_reviews: int | None = None
    list_price: Decimal | None = None
    ends_at: datetime | None = None
    active: bool = True


@dataclass
class Check:
    """Résultat d'une revérification. active=None : la source ne permet pas de le savoir."""
    active: bool | None
    found: Found | None = None
    note: str = ""


class Connector:
    key: str = ""
    label: str = ""
    structured = True   # prix et disponibilité fournis par une API
    shop = False        # vendeur professionnel identifié
    secret_names: tuple[str, ...] = ()

    def __init__(self, secrets: dict[str, str], http: httpx.AsyncClient):
        self.secrets, self.http = secrets, http

    def missing(self) -> list[str]:
        return [s for s in self.secret_names if not self.secrets.get(s)]

    async def search(self, query: str, params: dict, max_price: Decimal | None) -> list[Found]:
        raise NotImplementedError

    async def check(self, listing: dict, params: dict) -> Check:
        return Check(None, note="Cette source ne permet pas la revérification automatique")

    async def _send(self, method: str, url: str, **kw) -> httpx.Response:
        try:
            return await self.http.request(method, url, **kw)
        except httpx.HTTPError as e:
            raise ConnectorError(f"{self.label} injoignable ({type(e).__name__})") from e


PRICE = re.compile(r"(?<![\d,.])(\d{1,3}(?:[ \u00a0\u202f.]\d{3})+|\d{1,6})(?:[,.](\d{1,2}))?\s*(?:€|EUR\b)", re.I)


def parse_price(text: str | None) -> Decimal | None:
    m = PRICE.search(text or "")
    if not m:
        return None
    try:
        return Decimal(re.sub(r"\D", "", m[1]) + "." + (m[2] or "00"))
    except InvalidOperation:
        return None


async def public_host(url: str) -> str:
    """Refuse toute adresse interne : une URL saisie ne doit pas permettre de sonder le réseau du serveur."""
    u = urlsplit(url)
    if u.scheme != "https" or not u.hostname or u.username or u.port not in (None, 443):
        raise ConnectorError("Adresse refusée : une URL https publique est attendue")
    try:
        infos = await get_running_loop().getaddrinfo(u.hostname, 443, type=socket.SOCK_STREAM)
    except (socket.gaierror, UnicodeError) as e:
        raise ConnectorError(f"Domaine introuvable : {u.hostname}") from e
    if not infos or any(not ipaddress.ip_address(i[4][0]).is_global for i in infos):
        raise ConnectorError("Adresse refusée : elle pointe vers un réseau privé")
    return u.hostname
