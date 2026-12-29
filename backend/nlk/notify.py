"""Notifications : boîte d'envoi en base, donc aucune alerte perdue si Telegram ou l'e-mail tombe en panne."""
import asyncio
import html
import logging
import smtplib
from email.message import EmailMessage

import httpx

from .config import config
from .db import pool
from .security import get_secrets

log = logging.getLogger("nlk.notify")
TELEGRAM, EMAIL = ("telegram_token", "telegram_chat_id"), ("smtp_host", "smtp_user", "smtp_password", "mail_to")
OUTAGE_AFTER = 3


def eur(v) -> str:
    return "inconnu" if v is None else f"{v:.2f} €".replace(".", ",")


def link(path: str) -> str:
    return config().public_url.rstrip("/") + path


async def push(conn, kind: str, title: str, body: str, opp: int | None = None) -> int:
    nid = await conn.fetchval("""insert into nlk.notifications (kind, title, body, opportunity_id)
        values ($1,$2,$3,$4) returning id""", kind, title, body, opp)
    s = await conn.fetchrow("select notify_telegram, notify_email from nlk.settings")
    have = {r["name"] for r in await conn.fetch("select name from nlk.secrets")}
    for ch, on, need in (("telegram", s["notify_telegram"], TELEGRAM), ("email", s["notify_email"], EMAIL)):
        if on and have.issuperset(need):
            await conn.execute("insert into nlk.deliveries (notification_id, channel) values ($1,$2)", nid, ch)
    return nid


def one(o) -> str:
    return (f"Produit : {o['title']}\nPrix d'achat : {eur(o['price'])}\n"
            f"Livraison : {eur(o['shipping'])}\nRevente estimée : {eur(o['resale'])}\n"
            f"Frais estimés : {eur(o['fees'])}\nBénéfice net estimé : {eur(o['net'])}\n"
            f"Score : {o['score']}/100\nPlateforme : {o['marketplace']}\nAnnonce : {o['url']}")


async def collect_alerts() -> int:
    """Crée les alertes des nouvelles opportunités qualifiées, en regroupant celles qui se ressemblent."""
    async with pool().acquire() as c, c.transaction():
        cap = await c.fetchval("select max_alerts_per_hour from nlk.settings for update")
        used = await c.fetchval("""select count(*) from nlk.notifications where kind in ('opportunite','groupe')
            and created_at > now() - interval '1 hour'""")
        if used >= cap:
            return 0
        rows = await c.fetch("""select o.id, o.ref_id, o.resale, o.fees, o.net, o.score, l.title, l.price, l.shipping,
                l.marketplace, l.url, r.label
            from nlk.opportunities o join nlk.listings l on l.id = o.listing_id join nlk.refs r on r.id = o.ref_id
            where o.qualified and o.status = 'en_attente' and o.alerted_at is null
              and not exists (select 1 from nlk.opportunities p where p.ref_id = o.ref_id
                              and p.alerted_at > now() - interval '15 minutes')
            order by o.score desc limit 100""")
        if not rows:
            return 0
        groups: dict[int, list] = {}
        for r in rows:
            groups.setdefault(r["ref_id"], []).append(r)
        batches = list(groups.values()) if len(groups) <= min(3, cap - used) else [list(rows)]
        for b in batches:
            if len(b) == 1:
                await push(c, "opportunite", "NOUVELLE OPPORTUNITÉ", one(b[0]), b[0]["id"])
            else:
                same = len({x["ref_id"] for x in b}) == 1
                lines = [f"• {x['title'][:70]} : {eur(x['price'])}, net estimé {eur(x['net'])}, {x['score']}/100"
                         for x in b[:8]]
                if len(b) > 8:
                    lines.append(f"… et {len(b) - 8} de plus")
                await push(c, "groupe", f"{len(b)} OPPORTUNITÉS" + (f" : {b[0]['label']}" if same else ""),
                           "\n".join(lines))
            await c.execute("update nlk.opportunities set alerted_at = now() where id = any($1)", [x["id"] for x in b])
        return len(batches)


async def outage_alerts() -> None:
    async with pool().acquire() as c, c.transaction():
        for r in await c.fetch("""update nlk.connectors set outage_notified = true
                where enabled and fail_streak >= $1 and not outage_notified returning key, last_error""", OUTAGE_AFTER):
            await push(c, "panne", f"PANNE : source {r['key']}",
                       f"{OUTAGE_AFTER} échecs de suite. Dernière erreur : {r['last_error']}")
        for r in await c.fetch("""update nlk.connectors set outage_notified = false
                where fail_streak = 0 and outage_notified returning key"""):
            await push(c, "retablissement", f"RÉTABLIE : source {r['key']}", "La source répond de nouveau.")


async def send_telegram(sec: dict, title: str, body: str, url: str) -> None:
    text = f"<b>NLK RESELL AI — {html.escape(title)}</b>\n\n{html.escape(body)}"[:3900]
    msg = {"chat_id": sec["telegram_chat_id"], "text": text, "parse_mode": "HTML",
           "link_preview_options": {"is_disabled": True}}
    if url.startswith("https://"):  # Telegram refuse les boutons vers localhost
        msg["reply_markup"] = {"inline_keyboard": [[{"text": "VOIR L'OPPORTUNITÉ", "url": url}]]}
    async with httpx.AsyncClient(timeout=20) as h:
        r = await h.post(f"https://api.telegram.org/bot{sec['telegram_token']}/sendMessage", json=msg)
    if r.status_code != 200:
        try:
            why = r.json().get("description")
        except ValueError:
            why = r.status_code
        raise RuntimeError(f"Telegram : {why}")


def _smtp(sec: dict, title: str, body: str, url: str) -> None:
    m = EmailMessage()
    m["Subject"], m["From"], m["To"] = f"NLK Resell AI — {title}", sec["smtp_user"], sec["mail_to"]
    m.set_content(f"{body}\n\nVoir dans l'application : {url}\n")
    port = int(sec.get("smtp_port") or 465)
    cls = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
    with cls(sec["smtp_host"], port, timeout=20) as s:
        if port != 465:
            s.starttls()
        s.login(sec["smtp_user"], sec["smtp_password"])
        s.send_message(m)


async def send(channel: str, title: str, body: str, url: str) -> None:
    sec = await get_secrets(*TELEGRAM, *EMAIL, "smtp_port")
    if any(not sec.get(k) for k in (TELEGRAM if channel == "telegram" else EMAIL)):
        raise RuntimeError("Canal non configuré")
    if channel == "telegram":
        await send_telegram(sec, title, body, url)
    else:
        await asyncio.to_thread(_smtp, sec, title, body, url)


async def deliver() -> int:
    """Envoie ce qui attend. Cinq essais espacés, puis échec visible dans l'application."""
    rows = await pool().fetch("""update nlk.deliveries d set attempts = attempts + 1,
            next_try = now() + make_interval(mins => (2 ^ attempts)::int * 2)
        from (select notification_id, channel from nlk.deliveries where status = 'a_envoyer' and next_try <= now()
              order by next_try limit 20 for update skip locked) t, nlk.notifications n
        where d.notification_id = t.notification_id and d.channel = t.channel and n.id = d.notification_id
        returning d.*, n.title, n.body, n.opportunity_id""")
    sent = 0
    for r in rows:
        url = link(f"/analyse/?id={r['opportunity_id']}" if r["opportunity_id"] else "/notifications/")
        try:
            await send(r["channel"], r["title"], r["body"], url)
            status, err, sent = "envoye", None, sent + 1
        except Exception as e:
            status, err = ("echec" if r["attempts"] >= 5 else "a_envoyer"), _clean(e)
            log.warning("envoi %s : %s", r["channel"], err)
        await pool().execute("""update nlk.deliveries set status=$3, error=$4,
            sent_at = case when $3 = 'envoye' then now() end where notification_id=$1 and channel=$2""",
                             r["notification_id"], r["channel"], status, err)
    return sent


def _clean(e: Exception) -> str:
    """Les erreurs httpx contiennent l'URL, donc le jeton Telegram : on ne garde que le type."""
    return str(e)[:200] if isinstance(e, RuntimeError) else type(e).__name__
