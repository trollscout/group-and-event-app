import psycopg
import pytest
from cryptography.fernet import Fernet

from core.server.app import create_app
from core.server.config import Settings
from core.server.storage import Encrypter, migrate
from core.testing.database import development_database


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


async def test_two_apps_can_share_a_database(db, settings):
    schemas = ["made_up_first", "made_up_second"]
    for schema in schemas:
        await db.execute(f"DROP SCHEMA IF EXISTS {schema} CASCADE")
    first, second = (create_app(settings.model_copy(update={"DATABASE_SCHEMA": schema})) for schema in schemas)
    async with first.router.lifespan_context(first), second.router.lifespan_context(second):
        async with first.state.database.connection() as connection:
            await connection.execute(
                "INSERT INTO access_log (actor, action, module, subject, signed_in_with)"
                " VALUES (9001, 'read', 'made_up', 9011, 'scoutid')"
            )
        async with second.state.database.connection() as connection:
            assert await (await connection.execute("SELECT subject FROM access_log")).fetchall() == []
    assert await (await db.execute("SELECT subject FROM made_up_first.access_log")).fetchall() == [(9011,)]
    # Nothing ends up where an app without a schema of its own would look.
    tables = await db.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
    assert await tables.fetchall() == []


async def test_a_schema_that_exists_needs_no_right_to_create_one(db, tmp_path):
    (tmp_path / "001_tables.sql").write_text("CREATE TABLE made_up (first integer)")
    await db.execute("DROP SCHEMA IF EXISTS made_up_first CASCADE")
    await db.execute("DROP ROLE IF EXISTS made_up_role")
    await db.execute("CREATE ROLE made_up_role")
    await db.execute("CREATE SCHEMA made_up_first AUTHORIZATION made_up_role")
    try:
        await db.execute("SET search_path = made_up_first")
        await db.execute("SET ROLE made_up_role")
        with pytest.raises(psycopg.errors.InsufficientPrivilege):
            await db.execute("CREATE SCHEMA made_up_second_try")
        await migrate(db, {"made_up": tmp_path}, "made_up_first")
        await db.execute("SELECT first FROM made_up_first.made_up")
    finally:
        await db.execute("RESET ROLE")
        await db.execute("DROP SCHEMA made_up_first CASCADE")
        await db.execute("DROP ROLE made_up_role")


@pytest.mark.parametrize("name", ["", "Trollapp", "troll-app", "1troll", "pg_troll", "a, public", "x" * 64])
def test_a_schema_name_that_would_need_quoting_is_refused(settings, name):
    with pytest.raises(ValueError, match="DATABASE_SCHEMA"):
        Settings(_env_file=None, **settings.model_dump() | {"DATABASE_SCHEMA": name})


def test_an_app_can_name_its_own_development_database(tmp_path):
    project = tmp_path / "pyproject.toml"
    project.write_text('[project]\nname = "made-up"')
    assert development_database(tmp_path) == ("food-and-health-app-db", 5433)
    project.write_text('[tool.group-and-event-app.database]\ncontainer = "made-up-db"\nport = 5439')
    assert development_database(tmp_path) == ("made-up-db", 5439)
    project.write_text("[tool.group-and-event-app.database]\nport = 5439")
    with pytest.raises(ValueError, match="needs a container and a port"):
        development_database(tmp_path)


def test_old_key_still_decrypts_after_a_new_one_is_added():
    old, new = Fernet.generate_key().decode(), Fernet.generate_key().decode()
    secret = Encrypter([old]).encrypt("jordnötter")
    assert Encrypter([new, old]).decrypt(secret) == "jordnötter"
