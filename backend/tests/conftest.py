import os

os.environ.update(
    DATABASE_URL=os.environ.get("TEST_DATABASE_URL", "postgresql://postgres:postgres@127.0.0.1:54329/nlk_test"),
    MASTER_KEY="8Jx6b0m0sYVJ2cX1l1mYw3m0m1mR0Z4o2k3q5v7x9zA=", SETUP_TOKEN="jeton-test", TICK_TOKEN="tick-test",
    EBAY_VERIFICATION_TOKEN="v" * 40, PUBLIC_URL="http://test", EMBEDDED_WORKER="false", STATIC_DIR="absent")

import httpx  # noqa: E402
import pytest  # noqa: E402

from nlk import db  # noqa: E402
from nlk.main import app  # noqa: E402

PW = "un mot de passe long"


@pytest.fixture(scope="session")
async def pg():
    p = await db.connect()
    name = await p.fetchval("select current_database()")
    assert name.endswith("_test"), "les tests effacent la base : refus hors d'une base *_test"
    await p.execute("drop schema if exists nlk cascade")
    await db.migrate()
    yield p
    await db.close()


@pytest.fixture
async def clean(pg):
    """Base remise à zéro avant chaque test."""
    await pg.execute("drop schema nlk cascade")
    await db.migrate()
    return pg


def client() -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test", headers={"X-NLK": "1"})


@pytest.fixture
async def api(clean):
    async with client() as c:
        r = await c.post("/api/auth/setup", json={"email": "Admin@Example.com", "password": PW, "token": "jeton-test"})
        assert r.status_code == 200, r.text
        yield c
