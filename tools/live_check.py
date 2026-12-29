"""Contrôle en conditions réelles : interroge Shopify et Dealabs et fait passer le résultat dans le vrai moteur.

Usage : cd backend && uv run python ../tools/live_check.py   (utilise la base jetable nlk_live_test)
"""
import asyncio
import os
import sys

sys.path.insert(0, ".")
sys.stdout.reconfigure(encoding="utf-8")
BASE = "postgresql://postgres:postgres@127.0.0.1:54329/"
os.environ["DATABASE_URL"] = BASE + "nlk_live_test"

import asyncpg  # noqa: E402

from nlk import db, worker  # noqa: E402
from nlk.engine import check_listing  # noqa: E402


async def main():
    c = await asyncpg.connect(BASE + "postgres")
    await c.execute("drop database if exists nlk_live_test")
    await c.execute("create database nlk_live_test")
    await c.close()
    p = await db.connect()
    await db.migrate()
    await p.execute("""insert into nlk.watches (label, connector, query, params) values
        ('Dealabs', 'rss', '', '{}'), ('Cabaia', 'shopify', 'sac', '{"shop": "cabaia.fr"}'),
        ('Boutique sans catalogue', 'shopify', 'x', '{"shop": "www.asphalte.com"}')""")
    print("tick :", await worker.tick())
    for r in await p.fetch("select w.label, r.status, r.found, r.fresh, r.error, r.finished_at - r.started_at d "
                           "from nlk.runs r join nlk.watches w on w.id = r.watch_id"):
        print(dict(r))
    for r in await p.fetch("select distinct on (connector) connector, title, price, currency, condition, marketplace, url "
                           "from nlk.listings"):
        print(dict(r))
    row = await p.fetchrow("select * from nlk.listings where connector = 'shopify' limit 1")
    if row:
        chk = await check_listing(row)
        print("revérification Shopify :", chk.active, chk.note, chk.found and chk.found.price)
    await p.execute("update nlk.watches set next_run = now()")
    await worker.tick()
    print("2e passage, nouvelles annonces :", await p.fetchval("select sum(fresh) from (select fresh from nlk.runs "
                                                              "order by id desc limit 3) x"))
    await db.close()


asyncio.run(main())
