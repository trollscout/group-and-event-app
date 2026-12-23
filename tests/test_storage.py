import pytest
from cryptography.fernet import Fernet

from core.server.app import create_app
from core.server.storage import Encrypter, migrate


async def test_migrations_run_once(app, settings):
    again = create_app(settings)
    async with again.router.lifespan_context(again):
        pass


async def test_a_later_migration_file_runs_on_a_database_that_has_the_first(db, tmp_path):
    (tmp_path / "001_tables.sql").write_text("CREATE TABLE made_up (first integer)")
    await migrate(db, {"made_up": tmp_path})
    (tmp_path / "002_more.sql").write_text("ALTER TABLE made_up ADD COLUMN second integer")
    await migrate(db, {"made_up": tmp_path})
    await db.execute("SELECT first, second FROM made_up")


async def test_migration_files_run_in_order_on_an_empty_database(db, tmp_path):
    (tmp_path / "002_more.sql").write_text("ALTER TABLE made_up ADD COLUMN second integer")
    (tmp_path / "001_tables.sql").write_text("CREATE TABLE made_up (first integer)")
    await migrate(db, {"made_up": tmp_path})
    await db.execute("SELECT first, second FROM made_up")


async def test_a_folder_without_migrations_is_refused(db, tmp_path):
    with pytest.raises(ValueError, match="holds no"):
        await migrate(db, {"made_up": tmp_path})


def test_old_key_still_decrypts_after_a_new_one_is_added():
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    secret = Encrypter([old]).encrypt("jordnötter")
    assert Encrypter([new, old]).decrypt(secret) == "jordnötter"
