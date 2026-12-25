"""Runs the real application against a real database, with core/testing/fakes answering for ScoutID and
Scoutnet, and the mail catcher for the mail relay. Loaded for every test through `-p core.testing.plugin` in
pyproject.toml.
"""

import json
import os
import re
from datetime import timedelta
from urllib.parse import urlsplit

import httpx2
import psycopg
import pytest
from cryptography.fernet import Fernet
from httpx2 import ASGITransport

from core.server.app import create_app
from core.server.camps import NewCamp
from core.server.config import Settings
from core.server.members import today
from core.testing.database import development_database
from core.testing.fakes import services
from core.testing.fakes.services import app as fakes
from core.testing.mail_catcher import FakeSmtp

HOME = "http://localhost:5173"


@pytest.fixture(scope="session")
def database_url(pytestconfig) -> str:
    if url := os.environ.get("TEST_DATABASE_URL"):
        return url
    _, port = development_database(pytestconfig.rootpath)
    return f"postgresql://app:app@localhost:{port}/test"


@pytest.fixture
def settings(database_url) -> Settings:
    return Settings(
        _env_file=None,
        PUBLIC_URL=HOME,
        GROUP_NAME="Testkåren",
        # The core is tested alone. A module's own tests, in modules/<name>/tests, add the module.
        MODULES=[],
        DATABASE_URL=database_url,
        SESSION_SECRET="not-a-secret" * 4,
        ENCRYPTION_KEYS=Fernet.generate_key().decode(),
        SCOUTID_ISSUER=f"{HOME}/fake-scoutid",
        SCOUTID_CLIENT_ID="made-up-client",
        SCOUTID_CLIENT_SECRET="not-a-secret",
        SCOUTNET_URL="http://scoutnet",
        SCOUTNET_GROUP_ID="1",
        SCOUTNET_MEMBERLIST_KEY="not-a-secret",
    )


@pytest.fixture
async def db(database_url):
    """A connection to an emptied test database."""
    server, name = database_url.rsplit("/", 1)
    # The whole schema is dropped below, so refuse to touch anything that is not plainly a test database.
    assert "test" in name, "TEST_DATABASE_URL must name a test database"
    async with await psycopg.AsyncConnection.connect(f"{server}/postgres", autocommit=True) as admin:
        if not await (await admin.execute("SELECT 1 FROM pg_database WHERE datname = %s", (name,))).fetchone():
            await admin.execute(f'CREATE DATABASE "{name}"')
    async with await psycopg.AsyncConnection.connect(database_url, autocommit=True) as connection:
        await connection.execute("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
        yield connection


@pytest.fixture
async def app(settings, db):
    app = create_app(settings, transport=ASGITransport(fakes))
    async with app.router.lifespan_context(app):
        yield app


@pytest.fixture
async def browser(app):
    """Makes browsers. `await browser()` is signed out, `await browser(9001)` is signed in as Lina."""
    opened = []

    async def open_browser(member_no: int | None = None) -> httpx2.AsyncClient:
        client = httpx2.AsyncClient(transport=ASGITransport(app), base_url=HOME)
        opened.append(client)
        if member_no is not None:
            response = await client.get(await pick_person(client, member_no))
            assert response.status_code == 303
        return client

    yield open_browser
    for client in opened:
        await client.aclose()


async def pick_person(client: httpx2.AsyncClient, member_no: int, login: str = "/auth/login") -> str:
    """Go to ScoutID and choose a person there. Returns the address ScoutID sends the browser back to."""
    to_scoutid = (await client.get(login)).headers["location"]
    asked = dict(httpx2.QueryParams(urlsplit(to_scoutid).query))
    assert asked["code_challenge_method"] == "S256"
    wanted = {name: asked[name] for name in ("redirect_uri", "state", "nonce", "code_challenge")}
    async with httpx2.AsyncClient(transport=ASGITransport(fakes), base_url=HOME) as scoutid:
        answer = await scoutid.post("/fake-scoutid/authorize", data=wanted | {"member_no": member_no})
    return answer.headers["location"]


@pytest.fixture
def signed_up(monkeypatch):
    """`signed_up(9011, 9012)` puts them on the fake Scoutnet project and the fake Google sheet, and no others."""

    def sign_up(*numbers: int | str) -> None:
        monkeypatch.setattr(services, "project", {number: False for number in numbers if type(number) is int})
        rows = [["2027-01-01", number, "Inget"] for number in numbers]
        monkeypatch.setattr(services, "sheet", [["Tidstämpel", services.COLUMN, "Allergier"], *rows])

    sign_up()
    return sign_up


@pytest.fixture
def google_account(tmp_path):
    """The key file of the service account the fake Google knows."""
    file = tmp_path / "google.json"
    key = services.google_key.as_pem(private=True).decode()
    file.write_text(json.dumps({"client_email": services.GOOGLE_ACCOUNT, "private_key": key}))
    return file


FROM_PROJECT = {"kind": "project", "project_id": services.PROJECT}
FROM_SHEET = {"kind": "sheet", "sheet_id": services.SHEET, "tab": services.TAB, "column": services.COLUMN}


def a_camp(source: dict = FROM_PROJECT, *, starts_in: int = 30, days: int = 7, **changes) -> dict:
    """What someone sends to make a camp."""
    starts = today() + timedelta(days=starts_in)
    dates = {"starts_on": str(starts), "ends_on": str(starts + timedelta(days=days))}
    key = {"key": services.PROJECT_KEY} if source["kind"] == "project" else {}
    return {"name": "Sommarläger", "source": source} | dates | key | changes


@pytest.fixture
def add_camp(app):
    """`await add_camp()` adds a camp to the core and returns its id."""

    async def add(source: dict = FROM_PROJECT) -> int:
        async with app.state.database.connection() as db:
            return await app.state.camps.save(db, NewCamp(**a_camp(source)))

    return add


@pytest.fixture
async def mail_relay():
    """A fake mail relay on a free port. Its `inbox` holds what the app sent."""
    relay = FakeSmtp()
    async with await relay.start() as server:
        relay.port = server.sockets[0].getsockname()[1]
        yield relay


def with_email_login(settings: Settings, relay: FakeSmtp) -> Settings:
    return settings.model_copy(
        update={
            "EMAIL_LOGIN": True,
            "SMTP_HOST": "127.0.0.1",
            "SMTP_PORT": relay.port,
            "MAIL_FROM": "noreply@example.org",
            "CONTACT_EMAIL": "it@example.org",
            "DEMO_MAIL_TO": ["@example.org"],
        }
    )


@pytest.fixture
def by_email(browser, mail_relay):
    """`await by_email(number, address)` asks for a link, uses it, and returns the browser signed in."""

    async def sign_in(number: str, address: str) -> httpx2.AsyncClient:
        client = await browser()
        response = await client.post("/api/email-login", json={"number": number, "email": address})
        assert response.status_code == 202
        response = await client.post("/api/email-login/redeem", json={"secret": secret_in(mail_relay.inbox[-1])})
        assert response.status_code == 204
        return client

    return sign_in


def secret_in(mail) -> str:
    """The secret in a sign-in link."""
    return re.search(r"/email-link#([^\s/]+)", mail.get_content())[1]
