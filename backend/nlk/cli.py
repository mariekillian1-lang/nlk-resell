"""Commandes d'administration : python -m nlk.cli <init|generate-key|migrate|create-admin|reset-password|tick|backup FICHIER|restore FICHIER>"""
import asyncio
import getpass
import secrets
import sys
from pathlib import Path

from cryptography.fernet import Fernet

from .backup import backup, restore
from .db import close, connect, migrate, pool
from .security import hash_password


def init() -> None:
    f = Path(".env")
    if f.exists():
        sys.exit(".env existe déjà, rien n'a été modifié")
    f.write_text(f"DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:54329/nlk\nMASTER_KEY={Fernet.generate_key().decode()}\n"
                 f"TICK_TOKEN={secrets.token_urlsafe(32)}\nSETUP_TOKEN={secrets.token_urlsafe(16)}\n"
                 "PUBLIC_URL=http://localhost:8000\nEMBEDDED_WORKER=true\n", "utf-8")
    print("backend/.env créé. Le SETUP_TOKEN qu'il contient sert à créer votre compte au premier lancement.")


async def _user(create: bool) -> None:
    email = input("E-mail : ").strip().lower()
    pw = getpass.getpass("Mot de passe (12 caractères minimum) : ")
    if pw != getpass.getpass("Confirmez : "):
        sys.exit("Les mots de passe diffèrent")
    h = hash_password(pw)
    if create:
        await pool().execute("insert into nlk.users (email, password_hash, role) values ($1,$2,'admin')", email, h)
    else:
        uid = await pool().fetchval("update nlk.users set password_hash=$2 where email=$1 returning id", email, h)
        if not uid:
            sys.exit("Compte introuvable")
        await pool().execute("delete from nlk.sessions where user_id=$1", uid)
    print("OK")


async def run(cmd: str, file: str = "") -> None:
    await connect()
    try:
        print("Migrations :", await migrate() or "à jour")
        if cmd in ("create-admin", "reset-password"):
            await _user(cmd == "create-admin")
        elif cmd == "tick":
            from .worker import tick
            print(await tick())
        elif cmd == "backup":
            print(f"Sauvegarde chiffrée : {file} ({await backup(Path(file)) / 1024:.0f} Ko)")
        elif cmd == "restore":
            print("Base restaurée, état du", await restore(Path(file)))
    finally:
        await close()


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    if c == "init":
        init()
    elif c == "generate-key":
        print(Fernet.generate_key().decode())
    elif c in ("migrate", "create-admin", "reset-password", "tick"):
        asyncio.run(run(c))
    elif c in ("backup", "restore") and len(sys.argv) == 3:
        asyncio.run(run(c, sys.argv[2]))
    else:
        sys.exit(__doc__)
