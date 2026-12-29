"""Accès PostgreSQL : pool asyncpg et migrations SQL ordonnées."""
import json
from pathlib import Path

import asyncpg

from .config import config

_pool: asyncpg.Pool | None = None
MIGRATIONS = Path(__file__).parent.parent / "migrations"


async def _init(conn: asyncpg.Connection) -> None:
    await conn.set_type_codec("jsonb", encoder=lambda v: json.dumps(v, default=str), decoder=json.loads,
                              schema="pg_catalog")


async def connect(url: str | None = None) -> asyncpg.Pool:
    global _pool
    if _pool is None:
        # statement_cache_size=0 : compatible avec le pooler Supabase.
        _pool = await asyncpg.create_pool(url or config().database_url, min_size=1, max_size=5, init=_init,
                                          command_timeout=30, statement_cache_size=0,
                                          server_settings={"timezone": "UTC"})
    return _pool


async def close() -> None:
    global _pool
    if _pool:
        await _pool.close()
        _pool = None


def pool() -> asyncpg.Pool:
    if _pool is None:
        raise RuntimeError("Base de données non connectée")
    return _pool


async def migrate() -> list[str]:
    """Applique les migrations manquantes, chacune dans sa transaction, sous verrou."""
    done = []
    async with pool().acquire() as c, c.transaction():
        await c.execute("select pg_advisory_xact_lock(727001)")
        await c.execute("create schema if not exists nlk")
        await c.execute("create table if not exists nlk.migrations (name text primary key, at timestamptz default now())")
        await c.execute("alter table nlk.migrations enable row level security")
        seen = {r["name"] for r in await c.fetch("select name from nlk.migrations")}
        for f in sorted(MIGRATIONS.glob("*.sql")):
            if f.name not in seen:
                await c.execute(f.read_text("utf-8"))
                await c.execute("insert into nlk.migrations (name) values ($1)", f.name)
                done.append(f.name)
    return done
