"""Sauvegarde complète, chiffrée avec MASTER_KEY, et restauration dans une base vide."""
import io
import json
import zipfile
from datetime import UTC, datetime
from pathlib import Path

from .db import pool
from .security import fernet

# Ordre des clés étrangères. Ni sessions ni tentatives de connexion : elles n'ont pas à survivre.
TABLES = ("users", "settings", "secrets", "categories", "refs", "connectors", "quota_usage", "watches", "runs",
          "listings", "listing_prices", "opportunities", "items", "ref_prices", "item_events", "item_photos",
          "drafts", "ledger", "notifications", "deliveries", "audit")
SKIPPED = ("sessions", "login_attempts", "heartbeats", "migrations")


async def backup(path: Path) -> int:
    buf = io.BytesIO()
    async with pool().acquire() as c, c.transaction(isolation="repeatable_read", readonly=True):
        cols = {t: [r["attname"] for r in await c.fetch("""select attname from pg_attribute
            where attrelid = $1::regclass and attnum > 0 and not attisdropped order by attnum""", f"nlk.{t}")]
            for t in TABLES}
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps({"at": datetime.now(UTC).isoformat(), "columns": cols}))
            for t in TABLES:
                out = io.BytesIO()
                await c.copy_from_table(t, schema_name="nlk", columns=cols[t], output=out, format="csv", null="\\N")
                z.writestr(t, out.getvalue())
    path.write_bytes(fernet().encrypt(buf.getvalue()))
    return path.stat().st_size


async def restore(path: Path) -> str:
    z = zipfile.ZipFile(io.BytesIO(fernet().decrypt(path.read_bytes())))
    man = json.loads(z.read("manifest.json"))
    async with pool().acquire() as c, c.transaction():
        if await c.fetchval("select exists(select 1 from nlk.users)"):
            raise RuntimeError("Cette base contient déjà un compte. La restauration exige une base vide.")
        await c.execute("truncate " + ", ".join(f"nlk.{t}" for t in TABLES) + " cascade")
        for t in TABLES:
            await c.copy_to_table(t, schema_name="nlk", columns=man["columns"][t], source=io.BytesIO(z.read(t)),
                                  format="csv", null="\\N")
            if "id" in man["columns"][t] and await c.fetchval("select pg_get_serial_sequence($1, 'id')", f"nlk.{t}"):
                await c.execute(f"""select setval(pg_get_serial_sequence('nlk.{t}', 'id'),
                    coalesce((select max(id) from nlk.{t}), 0) + 1, false)""")
    return man["at"]
