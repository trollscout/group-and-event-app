"""Runs the real application against a real database, with core/testing/fakes answering for ScoutID and
Scoutnet, and the mail catcher for the mail relay. Loaded for every test through `-p core.testing.plugin` in
pyproject.toml.
"""

import os
import re
from urllib.parse import urlsplit

import httpx2
import psycopg
import pytest
from cryptography.fernet import Fernet
from httpx2 import ASGITransport

from core.server.app import create_app
from core.server.config import Settings
from core.testing.database import development_database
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


def with_project(settings: Settings) -> Settings:
    """The same settings, for an app whose people come from the made-up project in core/testing/fakes/project.py.
    The app still needs a `people.py`, its own or that file.
    """
    return settings.model_copy(
        update={
            "SCOUTNET_GROUP_ID": "",
            "SCOUTNET_MEMBERLIST_KEY": "",
            "SCOUTNET_PROJECT_ID": "1",
            "SCOUTNET_PARTICIPANTS_KEY": "not-a-secret",
            "SCOUTNET_QUESTIONS_KEY": "not-a-secret",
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
