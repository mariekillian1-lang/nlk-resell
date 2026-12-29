"""Alertes e-mail officielles (recherches sauvegardées Leboncoin, eBay...) lues dans VOTRE boîte via IMAP.

C'est la voie conforme pour Leboncoin : le site vous envoie l'alerte, l'application lit votre courrier.
Lecture seule : aucun message n'est modifié, déplacé ni marqué comme lu.
"""
import asyncio
import email
import hashlib
import imaplib
import re
from datetime import UTC, datetime, timedelta
from email.header import decode_header, make_header
from email.utils import parseaddr
from html.parser import HTMLParser
from urllib.parse import urlsplit

from ..matching import detect_condition, norm
from .base import Connector, ConnectorError, Found, NotConfigured, parse_price

SENDERS = ["leboncoin.fr", "ebay.fr", "ebay.com"]
NOISE = {"voir l annonce", "voir", "voir plus", "acheter", "decouvrir", "je decouvre", "voir toutes les annonces"}


def within(host: str | None, domain: str) -> bool:
    return bool(host) and (host == domain or host.endswith("." + domain))


class _Blocks(HTMLParser):
    """Regroupe, pour chaque lien, son texte et ses images."""

    def __init__(self):
        super().__init__()
        self.blocks, self.cur, self.skip = [], None, 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("style", "script"):
            self.skip += 1
        elif tag == "a" and a.get("href"):
            if self.cur is None or self.cur["href"] != a["href"]:
                self.cur = {"href": a["href"], "text": [], "img": None}
                self.blocks.append(self.cur)
        elif tag == "img" and self.cur and not self.cur["img"] and (a.get("src") or "").startswith("https://"):
            self.cur["img"] = a["src"]

    def handle_endtag(self, tag):
        if tag in ("style", "script"):
            self.skip = max(0, self.skip - 1)

    def handle_data(self, data):
        if self.cur is not None and not self.skip and data.strip():
            self.cur["text"].append(" ".join(data.split()))


def parse_alert(html: str, domain: str) -> list[Found]:
    p = _Blocks()
    p.feed(html)
    out, seen = [], set()
    for b in p.blocks:
        u = urlsplit(b["href"])
        price = parse_price(" ".join(b["text"]))
        if u.scheme != "https" or not within(u.hostname, domain) or not price:
            continue
        title = next((t for t in b["text"] if len(t) > 5 and parse_price(t) is None and norm(t) not in NOISE), None)
        if not title:
            continue
        num = re.search(r"\d{8,}", u.path)
        ext = num[0] if num else hashlib.sha256(f"{norm(title)}|{price}".encode()).hexdigest()[:24]
        if ext not in seen:
            seen.add(ext)
            out.append(Found(external_id=f"{domain}:{ext}", title=title[:300], url=b["href"], price=price,
                             marketplace=domain, image=b["img"], condition=detect_condition(title)))
    return out


def authentic(msg, domain: str) -> bool:
    """L'expéditeur affiché est falsifiable : on exige une signature DKIM valide constatée par votre messagerie."""
    res = " ".join((msg.get_all("Authentication-Results") or [])[:1]).lower()
    return any(within(d, domain) for d in re.findall(r"dkim=pass[^;]*?header\.(?:i=@?|d=)([a-z0-9.\-]+)", res))


def parse_message(raw: bytes, senders: list[str]) -> list[Found]:
    msg = email.message_from_bytes(raw)
    host = parseaddr(str(make_header(decode_header(msg.get("From", "")))))[1].rpartition("@")[2].lower()
    domain = next((d for d in senders if within(host, d)), None)
    if not domain or not authentic(msg, domain):
        return []
    for part in msg.walk():
        if part.get_content_type() == "text/html":
            body = part.get_payload(decode=True) or b""
            return parse_alert(body.decode(part.get_content_charset() or "utf-8", "replace"), domain)
    return []


class Mail(Connector):
    key, label, structured = "email", "Alertes e-mail (Leboncoin, eBay)", False
    secret_names = ("imap_host", "imap_user", "imap_password")

    async def search(self, query, params, max_price):
        if self.missing():
            raise NotConfigured("Accès IMAP absent")
        senders = [s.strip().lower() for s in (params.get("senders") or "").split(",") if s.strip()] or SENDERS
        words = norm(query).split()
        try:
            found = await asyncio.wait_for(asyncio.to_thread(self._read, senders), 60)
        except (imaplib.IMAP4.error, OSError, TimeoutError) as e:
            raise ConnectorError(f"Boîte e-mail inaccessible ({type(e).__name__})") from e
        return [f for f in found if (max_price is None or f.price <= max_price)
                and all(w in norm(f.title).split() for w in words)]

    def _read(self, senders):
        out = []
        since = (datetime.now(UTC) - timedelta(days=1)).strftime("%d-%b-%Y")
        with imaplib.IMAP4_SSL(self.secrets["imap_host"], timeout=20) as m:
            m.login(self.secrets["imap_user"], self.secrets["imap_password"])
            m.select("INBOX", readonly=True)
            for s in senders:
                if not re.fullmatch(r"[a-z0-9.\-]+", s):
                    continue
                _, ids = m.search(None, f'(SINCE {since} FROM "{s}")')
                for i in ids[0].split()[-30:]:
                    _, d = m.fetch(i, "(BODY.PEEK[])")
                    if d and d[0]:
                        out += parse_message(d[0][1], senders)
        return out
