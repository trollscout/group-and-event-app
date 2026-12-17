"""The database and the encryption of what people tell us.

Migrations are numbered SQL files, one folder for the core and one per module. What a module encrypts
cannot be read from the database or its backups without the key.
"""

import logging
from pathlib import Path
from typing import Annotated

from cryptography.fernet import Fernet, MultiFernet
from fastapi import Depends, Request
from psycopg import AsyncConnection
from psycopg_pool import AsyncConnectionPool

log = logging.getLogger(__name__)

CORE_MIGRATIONS = Path(__file__).parent / "migrations"
# Any fixed number works. It makes two instances that start together migrate one at a time.
_LOCK = 7261


async def migrate(db: AsyncConnection, folders: dict[str, Path]) -> None:
    """Run every migration that has not run yet, all or nothing. `folders` maps an owner to its files.

    Each owner has one file so far, `001_tables.sql`, which creates its tables. The `migration` table records
    what has run, so that a second file, `002_…`, can change them once a database with real data exists.
    Allow more than one file here when that day comes.

    All files run in one transaction, so a file cannot hold BEGIN or COMMIT, nor anything PostgreSQL refuses
    inside a transaction, such as CREATE INDEX CONCURRENTLY.
    """
    async with db.transaction():
        await db.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK,))
        await db.execute("CREATE TABLE IF NOT EXISTS migration (owner text, name text, PRIMARY KEY (owner, name))")
        rows = await db.execute("SELECT owner, name FROM migration")
        done = set(await rows.fetchall())
        for owner, folder in folders.items():
            files = sorted(folder.glob("*.sql"))
            if len(files) != 1:
                raise ValueError(f"{folder} must hold exactly one .sql file, since more are not supported yet")
            file = files[0]
            if (owner, file.name) in done:
                continue
            log.info("Running migration %s/%s", owner, file.name)
            await db.execute(file.read_bytes())
            await db.execute("INSERT INTO migration (owner, name) VALUES (%s, %s)", (owner, file.name))


class Encrypter:
    """Encrypts with the first key and decrypts with any of them, which is how a key is replaced."""

    def __init__(self, keys: list[str]):
        if not keys:
            raise ValueError("ENCRYPTION_KEYS needs at least one key")
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    def encrypt(self, text: str) -> bytes:
        return self._fernet.encrypt(text.encode())

    def decrypt(self, data: bytes) -> str:
        return self._fernet.decrypt(bytes(data)).decode()


def _database(request: Request) -> AsyncConnectionPool:
    return request.app.state.database


def _encryption(request: Request) -> Encrypter:
    return request.app.state.encryption


# What a route can ask for in its parameters.
Database = Annotated[AsyncConnectionPool, Depends(_database)]
Encryption = Annotated[Encrypter, Depends(_encryption)]
