"""Worker autonome. Lancement séparé : python -m nlk.worker - ou intégré à l'API (EMBEDDED_WORKER=true)."""
import asyncio
import logging
import time

from . import notify
from .db import close, connect, migrate, pool
from .engine import expire_old, refresh_open, run_watch

log = logging.getLogger("nlk.worker")
PERIOD = 30
LOCK = 727002
_last_daily = 0.0


async def claim(limit: int = 5):
    """Réserve les surveillances dues. Le bail de 5 min les rend à la file si le worker meurt en route."""
    return await pool().fetch("""update nlk.watches w set leased_until = now() + interval '5 minutes', last_run = now(),
            next_run = now() + make_interval(secs => greatest(w.interval_s, c.min_interval_s))
        from nlk.connectors c where c.key = w.connector and w.id in (
            select x.id from nlk.watches x join nlk.connectors k on k.key = x.connector
            where x.enabled and k.enabled and x.next_run <= now() and coalesce(x.leased_until, '-infinity') < now()
            order by x.next_run limit $1 for update of x skip locked)
        returning w.*, c.fail_streak""", limit)


async def recover() -> int:
    """Après une panne : clôt les exécutions orphelines et remet leur surveillance dans la file."""
    rows = await pool().fetch("""update nlk.runs set status='interrompu', finished_at=now(),
        error='Worker arrêté pendant la tâche, relancée' where status='en_cours' and started_at < now() - interval '5 minutes'
        returning watch_id""")
    await pool().execute("update nlk.watches set leased_until=null, next_run=now() where id = any($1)",
                         [r["watch_id"] for r in rows if r["watch_id"]])
    return len(rows)


async def searches() -> int:
    rows = await claim()
    for w in rows:
        res = await run_watch(w)
        # En cas d'échecs répétés, on espace (jusqu'à x8) au lieu d'insister sur une source en difficulté.
        slow = min(2 ** w["fail_streak"], 8) if res["error"] else 1
        await pool().execute("""update nlk.watches set leased_until = null,
            next_run = next_run + make_interval(secs => interval_s * $2) where id = $1""", w["id"], slow - 1)
    return len(rows)


async def daily() -> int:
    global _last_daily
    if time.monotonic() - _last_daily < 86400 and _last_daily:
        return 0
    _last_daily = time.monotonic()
    for q in ("delete from nlk.sessions where expires_at < now()",
              "delete from nlk.login_attempts where at < now() - interval '1 day'",
              "delete from nlk.runs where started_at < now() - interval '30 days'",
              "delete from nlk.quota_usage where day < current_date - 60",
              # Annonces jamais retenues : purgées pour rester sous les 500 Mo gratuits et ne pas archiver les sources.
              """delete from nlk.listings l where not active and last_seen < now() - interval '30 days' and not exists
                 (select 1 from nlk.opportunities o where o.listing_id = l.id and o.status in ('acceptee','refusee'))"""):
        await pool().execute(q)
    return 1


async def tick() -> dict:
    """Un cycle complet. Chaque étape est isolée : l'échec de l'une n'empêche pas les autres."""
    async with pool().acquire() as guard:
        if not await guard.fetchval("select pg_try_advisory_lock($1)", LOCK):
            return {"skipped": "un autre worker est déjà actif"}
        try:
            out = {}
            for name, step in (("reprises", recover), ("recherches", searches), ("expirees", expire_old),
                               ("reverifiees", refresh_open), ("alertes", notify.collect_alerts),
                               ("pannes", notify.outage_alerts), ("envois", notify.deliver), ("menage", daily)):
                try:
                    out[name] = await step()
                except Exception as e:
                    log.exception("étape %s", name)
                    out[name] = f"erreur : {type(e).__name__}"
                    await pool().execute("""insert into nlk.runs (job, status, finished_at, error)
                        values ($1, 'erreur', now(), $2)""", name, type(e).__name__)
            await pool().execute("""insert into nlk.heartbeats (service, detail) values ('worker', $1)
                on conflict (service) do update set at = now(), detail = excluded.detail""", out)
            return out
        finally:
            await guard.execute("select pg_advisory_unlock($1)", LOCK)


async def loop() -> None:
    while True:
        try:
            await tick()
        except asyncio.CancelledError:
            raise
        except Exception:
            log.exception("cycle en échec, nouvel essai dans %s s", PERIOD)
        await asyncio.sleep(PERIOD)


async def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    logging.getLogger("httpx").setLevel(logging.WARNING)  # ses URL contiendraient le jeton Telegram
    await connect()
    await migrate()
    try:
        await loop()
    finally:
        await close()


if __name__ == "__main__":
    asyncio.run(main())
