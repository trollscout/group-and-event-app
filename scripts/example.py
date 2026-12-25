"""The example, with made-up people and no keys. `pnpm dev --example` runs it, and only in the core's repository.

It is the same application as always, but it asks the tests' stand-ins instead of ScoutID and Scoutnet. They are
handed to it here, so that no setting of an app could turn them on. They run beside it on the same address, where
the fake ScoutID has a page to choose who to be. Nothing is read from `.env`, which may name real members.
"""

from html import escape
from pathlib import Path

from cryptography.fernet import Fernet
from fastapi import Request
from fastapi.responses import HTMLResponse
from httpx2 import ASGITransport

from core.server.app import create_app
from core.server.config import Settings
from core.testing.database import development_database
from core.testing.fakes.people import OUTSIDER, PEOPLE
from core.testing.fakes.services import app as fakes
from modules.stations.camp import PEOPLE as CAMP

HOME = "http://localhost:5173"
FAKE_SCOUTID = "/fake-scoutid"


def create():
    _, port = development_database(Path.cwd())
    settings = Settings(
        _env_file=None,
        PUBLIC_URL=HOME,
        GROUP_NAME="Distriktslägret",
        MODULES=["stations"],
        # A database of its own, beside the one `pnpm dev` keeps real members' answers in.
        DATABASE_URL=f"postgresql://app:app@localhost:{port}/example",
        # Always the same, so that a restart signs nobody out. They protect nothing: everyone here is made up.
        SESSION_SECRET="made-up-secret" * 3,  # noqa: S106
        ENCRYPTION_KEYS=Fernet.generate_key().decode(),
        SCOUTID_ISSUER=HOME + FAKE_SCOUTID,
        SCOUTID_CLIENT_ID="made-up-client",
        SCOUTID_CLIENT_SECRET="made-up",  # noqa: S106
        SCOUTNET_URL="http://scoutnet",
        SCOUTNET_GROUP_ID="1",
        SCOUTNET_MEMBERLIST_KEY="made-up",
        SCOUTNET_CACHE_FILE=None,
        GOOGLE_SERVICE_ACCOUNT_FILE=None,
        # Mail goes to the mail catcher that `pnpm dev` starts.
        EMAIL_LOGIN=True,
        SMTP_HOST="localhost",
        SMTP_PORT=8125,
        MAIL_FROM="noreply@example.org",
        CONTACT_EMAIL="it@example.org",
        DEMO_MAIL_TO=["@example.org"],
    )
    app = create_app(settings, transport=ASGITransport(fakes))

    async def both(scope, receive, send):
        for_scoutid = scope["type"] == "http" and scope["path"].startswith(FAKE_SCOUTID)
        await (fakes if for_scoutid else app)(scope, receive, send)

    return both


def _does(member_no: int) -> str:
    """What someone does at the camp, to choose by."""
    person = next((person for person in CAMP if person.member_no == member_no), None)
    if person is None:
        return "inte med på lägret"
    if person.camp_management:
        return "lägerledning"
    does = f"leder {person.leads}" if person.leads else f"deltagare i {person.village}"
    return f"{does}, {person.group}"


@fakes.get(f"{FAKE_SCOUTID}/authorize")
def choose_someone(request: Request) -> HTMLResponse:
    """Where the real ScoutID asks for a password. The form goes to the stand-in the tests use."""
    asked = "".join(
        f'<input type="hidden" name="{escape(name)}" value="{escape(value)}">'
        for name, value in request.query_params.items()
    )
    people = "".join(
        f'<p><button name="member_no" value="{number}">{escape(first)} {escape(last)}</button> '
        f"{escape(_does(number))}</p>"
        for number, first, last, *_ in [*PEOPLE, OUTSIDER]
    )
    return HTMLResponse(
        '<!doctype html><html lang="sv"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1"><title>Låtsas-ScoutID</title>'
        "<style>body{font:17px/1.5 system-ui;max-width:38rem;margin:2rem auto;padding:0 1rem}"
        "button{font:inherit;padding:.5rem .9rem;margin-right:.5rem}</style>"
        "<h1>Låtsas-ScoutID</h1><p>Alla här är påhittade. Vem vill du vara?</p>"
        f'<form method="post">{asked}{people}</form>'
    )
