"""Serveur d'essai de l'interface : base jetable nlk_ui_test, port 8010, données fictives. Ne touche jamais à la base réelle."""
import asyncio
import os
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).parent.parent
os.chdir(ROOT / "backend")
sys.path.insert(0, ".")
BASE = "postgresql://postgres:postgres@127.0.0.1:54329/"
os.environ.update(DATABASE_URL=BASE + "nlk_ui_test", SETUP_TOKEN="essai-local", PUBLIC_URL="http://localhost:8010")

import asyncpg  # noqa: E402
import httpx  # noqa: E402
import uvicorn  # noqa: E402

from nlk import db  # noqa: E402
from nlk.main import app  # noqa: E402


async def seed():
    c = await asyncpg.connect(BASE + "postgres")
    await c.execute("drop database if exists nlk_ui_test with (force)")
    await c.execute("create database nlk_ui_test")
    await c.close()
    await db.connect()
    await db.migrate()
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost",
                                 headers={"X-NLK": "1"}) as h:
        async def go(m, p, **j):
            r = await h.request(m, "/api" + p, json=j)
            assert r.status_code < 300, (p, r.text)
            return r.json()
        await go("POST", "/auth/setup", email="essai@example.com", password="mot-de-passe-essai", token="essai-local")
        ago = lambda n: str(date.today() - timedelta(days=n))
        for label, cat, inc, prices in (("Casque gaming X200", "accessoires", ["casque", "x200"], [62, 60, 58, 61, 65, 60, 59, 63]),
                                        ("Console portable Z OLED", "gaming", ["console", "z", "oled"], [150, 145, 155])):
            rid = (await go("POST", "/refs", label=label, brand="Marque", model="M1", category=cat, include=inc))["id"]
            for i, p in enumerate(prices):
                await go("POST", f"/refs/{rid}/prices", kind="vendu", price=p, source="Donnée fictive d'essai",
                         observed_on=ago(i * 4 + 1), days_to_sell=8 + i)
        for i, (t, p, s, cond) in enumerate((("Casque gaming X200 noir avec boîte", 22, 4, "occasion"), ("Casque X200 blanc sans boîte", 25, None, "inconnu"),
                                             ("Console Z OLED blanche", 72, 5, "occasion"), ("Casque gaming X200 HS pour pièces", 8, 4, "occasion"),
                                             ("Lampe de bureau vintage", 12, 5, "occasion"))):
            await go("POST", "/listings", title=t, url=f"https://example.com/annonce/{i}", price=p, shipping=s, condition=cond, marketplace="Essai")
        iid = (await go("POST", "/items", title="Perceuse visseuse 18 V", category="outillage", source="Brocante", paid_price=18, purchased_on=ago(20)))["id"]
        for to in ("recu", "pret", "en_vente"):
            await go("PATCH", f"/items/{iid}", to=to, received_state="Très bon état", notes="Avec deux batteries et le chargeur.")
        await go("PATCH", f"/items/{iid}", to="vendu", sale_platform="eBay", sale_price=52, sale_shipping=7, sold_on=ago(3))
        i2 = (await go("POST", "/items", title="Lot de figurines", category="figurines", source="Vide-grenier", paid_price=15))["id"]
        await go("PATCH", f"/items/{i2}", to="recu", received_state="Bon état")
        await go("POST", "/watches", label="Nouveautés Dealabs", connector="rss")
    await db.close()


asyncio.run(seed())
uvicorn.run(app, port=8010)
