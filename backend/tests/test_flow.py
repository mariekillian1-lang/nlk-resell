"""Parcours complets sur un vrai PostgreSQL, avec une source simulée."""
import asyncio
from decimal import Decimal as D

import pytest

from nlk import db, engine, notify, worker
from nlk.connectors import registry
from nlk.connectors.base import Check, Connector, ConnectorError, Found

from .conftest import PW, client


class Fake(Connector):
    key, label = "ebay", "Source simulée"
    items: dict = {}
    fail = None

    async def search(self, query, params, max_price):
        if Fake.fail:
            raise ConnectorError(Fake.fail)
        return list(Fake.items.values())

    async def check(self, listing, params):
        f = Fake.items.get(listing["external_id"])
        return Check(True, f, "Vérifié") if f else Check(False, note="Annonce terminée")


def found(i="1", price=15, title="Casque Gaming X200", **k):
    return Found(external_id=i, title=title, url=f"https://ex.com/{i}", price=D(str(price)), marketplace="Test",
                 **({"shipping": D(4), "condition": "occasion", "seller": "bob", "seller_score": D(99),
                     "seller_reviews": 200} | k))


@pytest.fixture
def fake(monkeypatch):
    Fake.items, Fake.fail = {}, None
    monkeypatch.setitem(registry.CONNECTORS, "ebay", Fake)
    return Fake


async def setup_ref(api, prices=(58, 60, 60, 61, 62), **k):
    from datetime import date
    r = await api.post("/api/refs", json={"label": "Casque X200", "brand": "Gaming", "model": "X200",
                                          "category": "accessoires", "include": ["casque", "x200"]} | k)
    rid = r.json()["id"]
    for p in prices:
        r = await api.post(f"/api/refs/{rid}/prices", json={"kind": "vendu", "price": p, "source": "relevé manuel",
                                                            "observed_on": str(date.today())})
        assert r.status_code == 200, r.text
    return rid


async def setup_watch(api):
    r = await api.post("/api/watches", json={"label": "Casques", "connector": "ebay", "query": "casque x200"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


async def pending(api):
    return (await api.get("/api/opportunities")).json()


async def test_full_cycle(api, fake, clean):
    await setup_ref(api)
    await setup_watch(api)
    fake.items = {"1": found(), "2": found("2", 14, "Casque Gaming X200 HS"), "3": found("3", 10, "Souris")}
    out = await worker.tick()
    assert out["recherches"] == 1 and out["alertes"] == 1
    opps = await pending(api)
    assert [o["title"] for o in opps] == ["Casque Gaming X200"]
    o = opps[0]
    assert o["cost"] == 19 and o["net"] > 20
    assert len((await api.get("/api/radar?everything=true")).json()) == 3  # rien n'est caché dans le radar

    r = await api.post(f"/api/opportunities/{o['id']}/accept", json={"seen_cost": 19})
    assert r.status_code == 200, r.text
    iid = r.json()["item_id"]
    d = (await api.get("/api/dashboard")).json()
    assert d["budget"] == {"cash": 100, "committed": 19, "reserve": 20, "available": 61}

    # Achat réel un peu plus cher que prévu
    assert (await api.patch(f"/api/items/{iid}", json={"to": "commande"})).status_code == 409  # prix payé manquant
    r = await api.patch(f"/api/items/{iid}", json={"to": "commande", "paid_price": 15, "paid_shipping": 5})
    assert r.status_code == 200, r.text
    assert (await api.get("/api/dashboard")).json()["budget"]["cash"] == 80
    assert (await api.patch(f"/api/items/{iid}", json={"to": "vendu"})).status_code == 409  # étape sautée
    for to in ("recu", "a_photographier", "pret", "en_vente"):
        assert (await api.patch(f"/api/items/{iid}", json={"to": to, "received_state": "Très bon état"})).status_code == 200
    r = await api.patch(f"/api/items/{iid}", json={"to": "vendu", "sale_platform": "eBay", "sale_price": 60,
                                                   "sale_shipping": 6})
    i = r.json()
    # CA 66 ; frais (66x7,85 %+0,35)x1,2 = 6,64 ; envoi 6 ; emballage 1 ; cotisations 8,18 ; achat 20
    assert i["sale_fees"] == 6.64 and i["social_charges"] == 8.18 and i["real_net"] == 24.18
    d = (await api.get("/api/dashboard")).json()
    assert d["budget"]["cash"] == 124.18 and d["realised"] == 24.18 and d["sold"] == 1 and d["locked"] == 0
    refs = (await api.get("/api/refs")).json()
    assert refs[0]["valuation"]["sold"] == 6  # ma vente alimente la cote

    # Correction du prix puis annulation de la vente : contre-passations, rien n'est effacé
    await api.patch(f"/api/items/{iid}", json={"sale_price": 50, "sale_fees": None, "social_charges": None})
    r = await api.patch(f"/api/items/{iid}", json={"to": "en_vente"})
    assert r.json()["real_net"] is None
    assert (await api.get("/api/dashboard")).json()["budget"]["cash"] == 80
    assert (await api.get("/api/refs")).json()[0]["valuation"]["sold"] == 5


async def test_no_double_purchase(api, fake):
    await setup_ref(api)
    await setup_watch(api)
    fake.items = {"1": found()}
    await worker.tick()
    oid = (await pending(api))[0]["id"]
    rs = await asyncio.gather(*[api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": 19}) for _ in range(4)])
    assert sorted(r.status_code for r in rs) == [200, 409, 409, 409]
    assert len((await api.get("/api/items")).json()) == 1
    await worker.tick()
    assert (await api.get(f"/api/opportunities/{oid}")).json()["status"] == "acceptee"  # jamais rouverte


async def test_budget_cannot_be_overspent_concurrently(api, fake):
    await setup_ref(api, prices=(120, 120, 121, 122))
    await setup_watch(api)
    fake.items = {str(n): found(str(n), 40) for n in range(3)}  # 44 € chacun pour 80 € disponibles
    await worker.tick()
    ids = [o["id"] for o in await pending(api)]
    assert len(ids) == 3
    rs = await asyncio.gather(*[api.post(f"/api/opportunities/{i}/accept", json={"seen_cost": 44}) for i in ids])
    assert sorted(r.status_code for r in rs) == [200, 409, 409]
    assert await pending(api) == []  # 36 € restants : les autres ne sont plus proposées


async def test_price_change_and_expiry_block(api, fake):
    await setup_ref(api)
    await setup_watch(api)
    fake.items = {"1": found()}
    await worker.tick()
    oid = (await pending(api))[0]["id"]
    fake.items = {"1": found(price=18)}
    r = await api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": 19})
    assert r.status_code == 409 and r.json()["code"] == "prix_change"
    o = (await api.get(f"/api/opportunities/{oid}")).json()
    assert o["cost"] == 22 and len(o["history"]) == 2
    fake.items = {}
    r = await api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": 22})
    assert r.json()["code"] == "expiree"
    assert (await api.get("/api/items")).json() == []


async def test_manual_listing_needs_confirmation(api):
    await setup_ref(api)
    r = await api.post("/api/listings", json={"title": "Casque X200 noir", "url": "https://www.leboncoin.fr/ad/1",
                                              "price": 15, "shipping": 4, "condition": "occasion", "marketplace": "Leboncoin"})
    oid = r.json()["opportunity_id"]
    r = await api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": 19})
    assert r.json()["code"] == "a_confirmer"
    r = await api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": 19, "confirmed": True})
    assert r.status_code == 200, r.text


async def test_unqualified_cannot_be_accepted(api, fake):
    await setup_ref(api, prices=(60,))
    await setup_watch(api)
    fake.items = {"1": found()}
    await worker.tick()
    assert await pending(api) == []
    o = (await api.get("/api/opportunities?status=detectee")).json()[0]
    assert o["confidence"] == "insuffisant"
    r = await api.post(f"/api/opportunities/{o['id']}/accept", json={"seen_cost": 19})
    assert r.json()["code"] == "non_qualifiee"


async def test_refused_stays_refused(api, fake):
    await setup_ref(api)
    await setup_watch(api)
    fake.items = {"1": found()}
    await worker.tick()
    oid = (await pending(api))[0]["id"]
    assert (await api.post(f"/api/opportunities/{oid}/refuse", json={})).status_code == 200
    fake.items = {"1": found(price=12)}
    await engine.pool().execute("update nlk.watches set next_run = now()")
    await worker.tick()
    assert await pending(api) == []


async def test_alerts_grouped_retried_and_not_repeated(api, fake, clean, monkeypatch):
    await setup_ref(api)
    await setup_watch(api)
    await api.put("/api/secrets", json={"values": {"telegram_token": "123:SECRET", "telegram_chat_id": "42"}})
    fake.items = {str(n): found(str(n), 15) for n in range(4)}
    sent, broken = [], True

    async def tg(sec, title, body, url):
        if broken:
            raise OSError("https://api.telegram.org/bot123:SECRET/x")
        sent.append(title)
    monkeypatch.setattr(notify, "send_telegram", tg)
    await worker.tick()
    d = await clean.fetchrow("select * from nlk.deliveries")
    assert d["status"] == "a_envoyer" and "SECRET" not in d["error"]
    broken = False
    await clean.execute("update nlk.deliveries set next_try = now()")
    await worker.tick()
    await worker.tick()
    assert sent == ["4 OPPORTUNITÉS : Casque X200"]


async def test_hourly_cap(api, fake, clean):
    await setup_ref(api)
    await setup_watch(api)
    await clean.execute("update nlk.settings set max_alerts_per_hour = 1")
    await clean.execute("insert into nlk.notifications (kind, title, body) values ('groupe','x','y')")
    fake.items = {"1": found()}
    assert (await worker.tick())["alertes"] == 0
    assert await clean.fetchval("select alerted_at from nlk.opportunities") is None  # reportée, pas perdue


async def test_outage_and_recovery(api, fake, clean):
    await setup_watch(api)
    fake.fail = "Source en panne"
    for _ in range(4):
        await clean.execute("update nlk.watches set next_run = now()")
        await worker.tick()
    assert await clean.fetchval("select count(*) from nlk.notifications where kind='panne'") == 1
    assert await clean.fetchval("select next_run > now() + interval '1 hour' from nlk.watches")  # on espace les essais
    fake.fail = None
    await clean.execute("update nlk.watches set next_run = now()")
    await worker.tick()
    assert await clean.fetchval("select count(*) from nlk.notifications where kind='retablissement'") == 1


async def test_crash_recovery(api, fake, clean):
    wid = await setup_watch(api)
    await clean.execute("update nlk.watches set leased_until = now() + interval '1 hour', next_run = now() + interval '1 hour'")
    await clean.execute("insert into nlk.runs (job, watch_id, started_at) values ('recherche', $1, now() - interval '9 minutes')", wid)
    out = await worker.tick()
    assert out["reprises"] == 1 and out["recherches"] == 1


async def test_only_one_worker_at_a_time(api, fake, clean):
    a, b = await asyncio.gather(worker.tick(), worker.tick())
    assert ("skipped" in a) != ("skipped" in b)


async def test_quota(api, fake, clean):
    await setup_watch(api)
    await clean.execute("update nlk.connectors set daily_quota = 3")
    res = await asyncio.gather(*[engine.consume("ebay") for _ in range(6)], return_exceptions=True)
    assert sum(r is None for r in res) == 3


async def test_cancel_refund_and_cash_guard(api):
    r = await api.post("/api/items", json={"title": "Perceuse", "category": "outillage", "source": "Brocante", "paid_price": 30})
    iid = r.json()["id"]
    assert (await api.patch(f"/api/items/{iid}", json={"to": "annule", "refund": 31})).status_code == 409
    assert (await api.patch(f"/api/items/{iid}", json={"to": "annule", "refund": 25})).status_code == 200
    assert (await api.get("/api/dashboard")).json()["budget"]["cash"] == 95
    r = await api.post("/api/items", json={"title": "Trop cher", "category": "outillage", "source": "X1", "paid_price": 500})
    assert r.status_code == 409 and len((await api.get("/api/items")).json()) == 1
    assert (await api.post("/api/ledger", json={"kind": "retrait", "amount": 200, "note": "test"})).status_code == 409


async def test_ledger_is_append_only(api, clean):
    for q in ("update nlk.ledger set amount = 1", "delete from nlk.ledger", "delete from nlk.audit"):
        with pytest.raises(Exception, match="ajout seul"):
            await clean.execute(q)


async def test_auth(api, clean):
    async with client() as anon:
        for p in ("dashboard", "opportunities", "items", "settings", "platforms", "admin", "ledger", "radar", "photos/1"):
            assert (await anon.get(f"/api/{p}")).status_code == 401, p
        bad = {"email": "admin@example.com", "password": "faux"}
        r = await anon.post("/api/auth/setup", json=bad | {"password": PW, "token": "jeton-test"})
        assert r.status_code == 409  # un seul premier compte
        assert (await anon.post("/api/auth/login", json=bad | {"password": PW})).status_code == 200
        c = anon.cookies.jar.__iter__().__next__()
        assert c.has_nonstandard_attr("HttpOnly")
        for _ in range(8):
            await anon.post("/api/auth/login", json=bad)
        assert (await anon.post("/api/auth/login", json=bad | {"password": PW})).status_code == 429


async def test_csrf_and_roles(api, clean):
    r = await api.post("/api/ledger", json={"kind": "apport", "amount": 5, "note": "x1"}, headers={"X-NLK": ""})
    assert r.status_code == 403
    await clean.execute("update nlk.users set role = 'lecteur'")
    assert (await api.get("/api/dashboard")).status_code == 200
    assert (await api.post("/api/ledger", json={"kind": "apport", "amount": 5, "note": "x1"})).status_code == 403
    assert (await api.post("/api/opportunities/1/accept", json={"seen_cost": 1})).status_code == 403


async def test_secrets_encrypted_and_write_only(api, clean):
    await api.put("/api/secrets", json={"values": {"ebay_client_secret": "TRES-SECRET"}})
    raw = await clean.fetchval("select ciphertext from nlk.secrets")
    assert b"TRES-SECRET" not in raw
    for p in ("platforms", "notifications", "admin", "settings"):
        assert "TRES-SECRET" not in (await api.get(f"/api/{p}")).text
    assert (await api.put("/api/secrets", json={"values": {"inconnu": "x"}})).status_code == 422


async def test_injection_and_validation(api, fake):
    for q in ("' or 1=1 --", "%'; drop table nlk.users; --"):
        assert (await api.get("/api/radar", params={"q": q, "everything": True})).json() == []
    r = await api.post("/api/listings", json={"title": "abc", "url": "javascript:alert(1)", "price": 1, "marketplace": "xx"})
    assert r.status_code == 422
    assert (await api.post("/api/refs", json={"label": "ab", "category": "nope", "include": ["xx"]})).status_code == 422


async def test_drafts_and_photos(api):
    iid = (await api.post("/api/items", json={"title": "Perceuse Bosch", "category": "outillage", "source": "Brocante",
                                              "paid_price": 20})).json()["id"]
    d = (await api.post(f"/api/items/{iid}/draft", json={"platform": "ebay"})).json()
    assert "Photos de l'objet réel" in d["missing"] and len(d["title"]) <= 80
    assert (await api.post(f"/api/items/{iid}/draft", json={"platform": "vinted"})).status_code == 422
    assert (await api.post(f"/api/items/{iid}/photos", files={"file": ("a.jpg", b"<svg onload=x>")})).status_code == 422
    pid = (await api.post(f"/api/items/{iid}/photos", files={"file": ("a.jpg", b"\xff\xd8\xff\xe0data")})).json()["id"]
    r = await api.get(f"/api/photos/{pid}")
    assert r.headers["content-type"] == "image/jpeg" and r.headers["x-content-type-options"] == "nosniff"


async def test_status_is_honest(api, fake):
    async with client() as anon:
        assert (await anon.get("/api/health")).status_code == 503  # jamais « en ligne » sans preuve
        assert (await anon.post("/api/tick")).status_code == 403
        assert (await anon.post("/api/tick", headers={"Authorization": "Bearer tick-test"})).status_code == 200
        assert (await anon.get("/api/health")).json() == {"status": "actif"}
    p = {x["key"]: x["status"] for x in (await api.get("/api/platforms")).json()}
    assert p["shopify"] == "a_configurer" and p["vinted"] == "manuel"  # jamais testée = pas « connectée »
    assert "connecte" not in p.values()


async def test_ebay_account_deletion(api, fake, clean):
    import hashlib
    await setup_watch(api)
    fake.items = {"1": found()}
    await worker.tick()
    async with client() as anon:
        r = await anon.get("/api/ebay/account-deletion?challenge_code=abc")
        want = hashlib.sha256(("abc" + "v" * 40 + "http://test/api/ebay/account-deletion").encode()).hexdigest()
        assert r.json()["challengeResponse"] == want
        await anon.post("/api/ebay/account-deletion", json={"notification": {"data": {"username": "bob"}}})
    assert await clean.fetchval("select seller from nlk.listings") is None


async def test_backup_restores_everything(api, clean, tmp_path):
    from cryptography.fernet import InvalidToken
    from nlk.backup import SKIPPED, TABLES, backup, restore
    known = {r["tablename"] for r in await clean.fetch("select tablename from pg_tables where schemaname = 'nlk'")}
    assert known == set(TABLES) | set(SKIPPED), "une table manque à la sauvegarde"
    iid = (await api.post("/api/items", json={"title": "Perceuse « Bosch », 18V", "category": "outillage",
                                              "source": "Brocante", "paid_price": 20})).json()["id"]
    await api.post(f"/api/items/{iid}/photos", files={"file": ("a.jpg", b"\xff\xd8\xff\xe0data")})
    await api.put("/api/secrets", json={"values": {"ebay_client_secret": "TRES-SECRET"}})

    async def snapshot():
        return {t: sorted(map(str, await clean.fetch(f"select * from nlk.{t}"))) for t in TABLES}
    before, f = await snapshot(), tmp_path / "s.nlk"
    await backup(f)
    assert b"Perceuse" not in f.read_bytes()
    with pytest.raises(RuntimeError):
        await restore(f)  # jamais par-dessus une base utilisée
    await clean.execute("drop schema nlk cascade")
    await db.migrate()
    await restore(f)
    assert await snapshot() == before
    async with client() as c:
        assert (await c.post("/api/auth/login", json={"email": "admin@example.com", "password": PW})).status_code == 200
        r = await c.post("/api/items", json={"title": "Autre objet", "category": "outillage", "source": "Brocante", "paid_price": 5})
        assert r.status_code == 200 and r.json()["id"] > iid
    f.write_bytes(f.read_bytes()[:-9] + b"xxxxxxxx=")
    await clean.execute("delete from nlk.users")
    with pytest.raises(InvalidToken):
        await restore(f)


def test_ui_serves_next_files(tmp_path):
    from starlette.testclient import TestClient
    from nlk.main import Ui
    (tmp_path / "radar" / "__next.radar").mkdir(parents=True)
    (tmp_path / "radar" / "__next.radar" / "__PAGE__.txt").write_text("ok")
    (tmp_path / "404.html").write_text("absent")
    c = TestClient(Ui(directory=tmp_path, html=True))
    assert c.get("/radar/__next.radar.__PAGE__.txt").text == "ok"
    assert c.get("/radar/__next.autre.__PAGE__.txt").status_code == 404
    assert c.get("/..%2f..%2fsecret.__PAGE__.txt").status_code == 404


async def test_check_gives_target_price_and_verdict(api):
    body = {"price": 29.99, "category": "electronique"}
    r = (await api.post("/api/check", json=body)).json()
    assert r["verdict"] == "inconnu" and r["est"] is None and r["break_even"] < r["goal_price"]
    for key, goal in (("break_even", 0), ("goal_price", r["goal"])):  # le prix annoncé suffit, un centime de moins non
        calc = lambda v: api.post("/api/calculate", json=body | {"resale": round(v, 2)})
        assert (await calc(r[key])).json()["net"] >= goal > (await calc(r[key] - 0.01)).json()["net"]

    async def verdict(prices, **k):
        return (await api.post("/api/check", json=body | {"prices": prices} | k)).json()["verdict"]
    assert await verdict([90]) == "inconnu"
    assert await verdict([90, 92, 95]) == "oui"
    assert await verdict([35, 38, 42]) == "non"
    assert await verdict([40, 90, 92, 95, 96]) == "oui"
    assert await verdict([5, 100, 100]) == "incoherent" or await verdict([5, 5, 200]) == "incoherent"
    assert await verdict([300, 310], price=95) == "prudence"  # rentable, mais au-dessus du budget
    assert (await api.post("/api/check", json=body | {"prices": [-1]})).status_code == 422
    assert (await api.post("/api/check", json=body | {"category": "zzz"})).status_code == 422


async def test_keep_creates_everything_once(api, clean):
    body = {"title": "Casque Gaming X200", "url": "https://ex.com/a", "price": 15, "shipping": 4, "condition": "occasion",
            "marketplace": "Leboncoin", "category": "accessoires", "prices": [58, 60, 61, 62]}
    oid = (await api.post("/api/check/keep", json=body)).json()["opportunity_id"]
    o = (await api.get(f"/api/opportunities/{oid}")).json()
    assert o["status"] == "en_attente" and o["resale"] == 60.5 and len(o["ref_prices"]) == 4
    assert (await api.post("/api/check/keep", json=body | {"prices": [58, 60]})).json()["opportunity_id"] == oid
    assert await clean.fetchval("select count(*) from nlk.refs") == 1
    assert await clean.fetchval("select count(*) from nlk.ref_prices") == 2  # remplacé, pas compté deux fois
    assert await clean.fetchval("select count(*) from nlk.items") == 0  # rien n'est acheté sans validation
    assert (await api.post("/api/check/keep", json=body | {"category": "zzz"})).status_code == 422
    async with client() as anon:
        assert (await anon.post("/api/check/keep", json=body)).status_code == 401


async def test_ref_with_prices_in_one_go(api):
    r = await api.post("/api/refs", json={"label": "Zelda 2 sur Switch 2", "category": "jeux-video", "prices": [40, 42.5]})
    ref = (await api.get("/api/refs")).json()[0]
    assert ref["include"] == ["zelda 2", "switch 2"] and ref["valuation"]["sold"] == 2
    p = {"kind": "vendu", "source": "relevé", "observed_on": "2026-01-01"}
    url = f"/api/refs/{r.json()['id']}/prices"
    assert (await api.post(url, json=p)).status_code == 422
    assert (await api.post(url, json=p | {"prices": [41, 43]})).status_code == 200
    assert len((await api.get("/api/refs")).json()[0]["prices"]) == 4


async def test_good_deal_checked_by_hand_can_be_accepted(api):
    """« Bonne affaire » à l'écran doit rester vrai jusqu'à l'acceptation, sans lever les autres sécurités."""
    body = {"title": "Enceinte Boom 3", "url": "https://ex.com/b", "price": 25, "condition": "occasion",
            "marketplace": "Leboncoin", "category": "divers", "prices": [62, 58.5, 65]}
    assert (await api.post("/api/check", json={k: body[k] for k in ("price", "category", "prices")})).json()["verdict"] == "oui"
    oid = (await api.post("/api/check/keep", json=body)).json()["opportunity_id"]
    o = (await api.get(f"/api/opportunities/{oid}")).json()
    assert o["score"] < 50 and o["status"] == "en_attente"
    r = await api.post(f"/api/opportunities/{oid}/accept", json={"seen_cost": o["cost"], "confirmed": True})
    assert r.status_code == 200, r.text
    for i, bad in enumerate(({"title": "Enceinte Boom 3 HS"}, {"price": 60}, {"price": 95, "prices": [300, 310]})):
        oid = (await api.post("/api/check/keep", json=body | {"url": f"https://ex.com/z{i}"} | bad)).json()["opportunity_id"]
        assert (await api.get(f"/api/opportunities/{oid}")).json()["status"] == "detectee", bad


async def test_pages_are_revalidated_and_api_never_stored(api):
    assert (await api.get("/")).headers["cache-control"] == "no-cache"
    assert (await api.get("/api/live")).headers["cache-control"] == "no-store"
    for path in ("/api/auth/me", "/api/auth/state"):  # premières routes appelées par l'ancienne interface
        assert (await api.get(path)).headers["clear-site-data"] == '"cache"'
        assert "clear-site-data" not in (await api.get(path, headers={"X-NLK-UI": "2"})).headers


def test_catalog_recognises_its_own_products_only():
    from nlk import catalog, matching
    refs = [{"label": p.label, "include": p.include, "exclude": p.exclude, "condition": "tous"} for p in catalog.PRODUCTS]
    assert len(catalog.BY_KEY) == len(catalog.PRODUCTS)
    for p in catalog.PRODUCTS:
        assert matching.best_ref(p.label, "occasion", refs)["label"] == p.label
    for title in ("Mario Kart 8 Deluxe Switch 2 Edition", "Volant Mario Kart 8 Deluxe", "Coque console Nintendo Switch",
                  "Console Nintendo Switch OLED", "Console Nintendo Switch 2", "Super Mario Party Jamboree", "Aspirateur robot",
                  "Pokémon Épée et Bouclier", "Chargeur console PS4"):
        assert matching.best_ref(title, "occasion", refs) is None, title


async def test_product_from_first_price_to_verdict(api):
    get = lambda: api.get("/api/products")
    mk = lambda r: next(x for x in r.json() if x["key"] == "mk8")
    p = mk(await get())
    assert p["max_total"] is None and p["sold"] == [] and p["proof"]["millions"] == 72 and "LH_Sold=1" in p["links"]["sold"]
    for x in (40, 42, 44):
        assert (await api.post("/api/products/mk8/prices", json={"price": x})).status_code == 200
    p = mk(await get())
    assert len(p["sold"]) == 3 and p["resale"] == 42 and p["max_total"] > 0
    assert f"price=min-{int(p['max_total'])}" in p["links"]["leboncoin"]

    async def net(total, resale=42):
        return (await api.post("/api/calculate", json={"resale": resale, "price": round(total, 2), "shipping": 0, "category": p["category"]})).json()["net"]
    assert await net(p["max_total"]) >= 10 > await net(p["max_total"] + 0.01)  # un centime de plus ne suffit plus
    o = (await api.post("/api/listings", json={"title": p["label"], "url": "https://ex.com/mk", "price": 12, "shipping": 0,
                                               "condition": "occasion", "marketplace": "Leboncoin"})).json()
    assert (await api.get(f"/api/opportunities/{o['opportunity_id']}")).json()["status"] == "en_attente"
    assert (await api.delete(f"/api/ref-prices/{p['sold'][0]['id']}")).status_code == 200
    assert len(mk(await get())["sold"]) == 2
    assert (await api.post("/api/products/zzz/prices", json={"price": 5})).status_code == 404
    assert (await api.post("/api/products/ref-999/prices", json={"price": 5})).status_code == 404


async def test_max_price_never_above_budget_and_mixed_prices_refused(api):
    async def product(key):
        return next(x for x in (await api.get("/api/products")).json() if x["key"] == key)
    for x in (400, 410):
        await api.post("/api/products/ps4/prices", json={"price": x})
    assert (await product("ps4"))["max_total"] == (await api.get("/api/ledger")).json()["budget"]["available"]
    for x in (5, 5, 200):
        await api.post("/api/products/ps2/prices", json={"price": x})
    p = await product("ps2")
    assert p["mixed"] and p["max_total"] is None


async def test_radar_shows_only_targets_by_default(api):
    for i, t in enumerate(("Zelda Tears of the Kingdom", "Brosse à dents électrique", "Mario Kart 8 Deluxe HS")):
        await api.post("/api/listings", json={"title": t, "url": f"https://ex.com/r{i}", "price": 9, "marketplace": "Essai"})
    r = (await api.get("/api/radar")).json()
    assert [(x["title"], x["product_key"]) for x in r] == [("Zelda Tears of the Kingdom", "totk")]
    assert len((await api.get("/api/radar?everything=true")).json()) == 3


def _offer(title, shop, price, ship=None, **kw):
    v = {"url": f"https://{shop}.fr/p", "price": {"amount": price, "currency": "EUR"}, "condition": ["secondhand"],
         "availability": {"available": True}, "seller": {"id": shop, "name": shop}} | kw
    if ship is not None:
        v["fulfillment"] = {"methods": [{"options": [{"total": {"amount": ship, "currency": "EUR"}}, {}]}]}
    return {"title": title, "variants": [v]}


SAPHIR = [
    _offer("Pokémon Saphir Alpha - 3DS", "aaa", 3000, 399), _offer("Pokémon Saphir Alpha", "bbb", 7000, 0),
    _offer("Pokémon Saphir Alpha (GB)", "ccc", 8000), _offer("Pokémon Saphir Alpha", "ccc", 9000, 0),
    _offer("Pokémon Saphir Alpha cartouche seule", "ddd", 1000, 0), _offer("Pokémon Saphir Alpha", "eee", 100, 0),
    _offer("Pokémon Saphir Alpha", "fff", 2000, 0, condition=["new"]), _offer("Pokémon Saphir Alpha HS", "ggg", 2000, 0),
    _offer("Pokémon Saphir Alpha", "hhh", 2000, 0, availability={"available": False}),
    _offer("Pokémon Saphir Alpha", "iii", 2000, 0, seller={}),
    _offer("Pokémon Saphir Alpha", "jjj", 2000, 0, url="javascript:alert(1)"), _offer("Carte Pokémon", "kkk", 100, 0)]
SAPHIR[9]["variants"][0] |= {"price": {"amount": 2000, "currency": "USD"}, "seller": {"id": "iii", "name": "iii"}}


async def test_deal_compares_real_offers_and_labels_the_estimate(api, monkeypatch):
    from nlk import deals
    calls = []

    async def fetch(q):
        calls.append(q)
        return SAPHIR
    monkeypatch.setattr(deals, "_fetch", fetch)
    deals._cache.clear()
    d = (await api.get("/api/deals/saphir")).json()
    assert [(o["shop"], o["price"], o["shipping"]) for o in d["offers"]] == [("aaa", 30, 3.99), ("bbb", 70, 0), ("ccc", 80, None)]
    assert d["offers"][2]["foreign"] and not d["offers"][0]["foreign"]
    assert d["basis"] == "boutiques" and d["resale"] == 70 and d["offers"][0]["net"] > 0 > d["offers"][1]["net"]
    assert d["offers"][0]["net"] == (await api.post("/api/calculate", json={
        "resale": 70, "price": 30, "shipping": 3.99, "category": "jeux-video"})).json()["net"]
    for x in (40, 42):  # de vraies ventes relevées remplacent toujours l'estimation
        await api.post("/api/products/saphir/prices", json={"price": x})
    d = (await api.get("/api/deals/saphir")).json()
    assert d["basis"] == "ventes" and d["resale"] == 41 and d["count"] == 2 and d["offers"][0]["net"] < 10
    assert calls == ["Pokémon Saphir Alpha Nintendo 3DS"]  # une seule recherche en moins de dix minutes
    assert await db_count() == 0
    assert (await api.get("/api/deals/zzz")).status_code == 404
    monkeypatch.setattr(deals, "TTL", -1)  # passé ce délai, rien n'est gardé
    await api.get("/api/deals/saphir")
    assert len(calls) == 2


async def db_count():
    from nlk.db import pool
    return await pool().fetchval("select count(*) from nlk.listings")


async def test_deal_without_enough_shops_stays_unknown(api, monkeypatch):
    from nlk import deals
    from nlk.connectors.base import ConnectorError

    async def two(q):
        return SAPHIR[:2]

    async def down(q):
        raise ConnectorError("Panne")
    monkeypatch.setattr(deals, "_fetch", two)
    deals._cache.clear()
    d = (await api.get("/api/deals/saphir")).json()
    assert d["resale"] is None and d["basis"] is None and d["max_total"] is None and all(o["net"] is None for o in d["offers"])
    monkeypatch.setattr(deals, "_fetch", down)
    deals._cache.clear()
    assert (await api.get("/api/deals/saphir")).status_code == 502


async def test_deals_need_an_account(clean):
    from .conftest import client
    async with client() as c:
        assert (await c.get("/api/deals/saphir")).status_code == 401


async def test_agent_profile_is_cacheable_and_declares_the_global_catalog(api):
    r = await api.get("/ucp-agent.json")
    assert r.headers["cache-control"] == "public, max-age=3600" and "dev.shopify.catalog.global" in r.json()["ucp"]["capabilities"]
