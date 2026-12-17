import pytest
from cryptography.fernet import Fernet

from core.server.app import create_app
from core.server.storage import Encrypter, migrate


async def test_migrations_run_once(app, settings):
    again = create_app(settings)
    async with again.router.lifespan_context(again):
        pass


async def test_more_than_one_migration_file_is_refused(db, tmp_path):
    (tmp_path / "001_tables.sql").write_text("SELECT 1")
    (tmp_path / "002_more.sql").write_text("SELECT 1")
    with pytest.raises(ValueError, match="exactly one"):
        await migrate(db, {"made_up": tmp_path})


def test_old_key_still_decrypts_after_a_new_one_is_added():
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    secret = Encrypter([old]).encrypt("jordnötter")
    assert Encrypter([new, old]).decrypt(secret) == "jordnötter"
