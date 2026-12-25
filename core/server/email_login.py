"""Sign-in by a link sent to an address in Scoutnet. What and why is in docs/email-login.md.

The routes exist only where `EMAIL_LOGIN` is on. Someone gives a member number or personal number and an
email address. If the address is the member's own, or a guardian's while the member is under 18, a link
is sent there. It signs in as the member. Otherwise a mail to the address says that it did not work.
The page answers the same either way, so only the owner of the inbox learns anything.

A signed-in member is treated as having no roles, which keeps them to their own information (see `auth`).

Mail goes through an SMTP relay. Nothing is queued: a mail that cannot be sent is lost, and is asked for again.
"""

import asyncio
import hashlib
import hmac
import logging
import secrets
import smtplib
import time
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, FastAPI, HTTPException, Request
from pydantic import BaseModel, StringConstraints

from .auth import Session, address_tag, page_after_sign_in, start_session
from .config import Settings
from .members import AddressField, Member, MemberList, Members
from .storage import Database

log = logging.getLogger(__name__)

LINK_SECONDS = 15 * 60
HOUR, DAY = 60 * 60, 24 * 60 * 60
# A guardian's address comes before the member's own, since a child's own address is often a parent's.
FIELDS_IN_ORDER: tuple[AddressField, ...] = ("guardian_1", "guardian_2", "own")

router = APIRouter(prefix="/api/email-login", tags=["email-login"])


class LinkRequest(BaseModel):
    # A personal number or a member number, typed by a person.
    number: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
    # One address and nothing else: "a@x, b@y" would otherwise reach both, past the limit per address.
    email: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            to_lower=True,
            min_length=3,
            max_length=254,
            pattern=r"^[^@\s,;<>()\"]+@[^@\s,;<>()\"]+$",
        ),
    ]
    # The page to open once signed in.
    to: str = "/"


class Link(BaseModel):
    secret: Annotated[str, StringConstraints(min_length=20, max_length=100)]


class MailLimits:
    """How many mails went where lately, so the app cannot flood an inbox or mail random addresses.

    Kept in memory, by a hash of what is counted. A restart forgets them. Known: each running copy of the app
    counts for itself, so with two replicas every limit is twice as high.
    """

    def __init__(self):
        self._sent: dict[str, list[float]] = {}

    def allow(self, counted: list[tuple[str, int, int]]) -> bool:
        """`counted` holds (what, at most, in seconds). Counts one more mail for each `what` if all allow it."""
        now = time.monotonic()
        self._sent = {key: [at for at in times if now - at < DAY] for key, times in self._sent.items()}
        self._sent = {key: times for key, times in self._sent.items() if times}
        hashed = [(hashlib.sha256(what.encode()).hexdigest(), most, seconds) for what, most, seconds in counted]
        for key, most, seconds in hashed:
            if sum(1 for at in self._sent.get(key, []) if now - at < seconds) >= most:
                return False
        for key in {key for key, _, _ in hashed}:
            self._sent.setdefault(key, []).append(now)
        return True


def _secret_hash(secret: str) -> bytes:
    return hashlib.sha256(secret.encode()).digest()


def match(members: MemberList, number: str, email: str) -> tuple[Member, AddressField] | None:
    member = members.by_number(number)
    if member is None:
        return None
    for field in FIELDS_IN_ORDER:
        if member.addresses.get(field) == email and (field == "own" or member.under_18()):
            return member, field
    return None


@router.post("", status_code=202)
async def request_link(wanted: LinkRequest, request: Request, members: Members, later: BackgroundTasks) -> None:
    """Answers the same whatever happens. Any mail is sent after answering, so that the time it takes to
    answer does not tell either.
    """
    ip = request.client.host if request.client else "unknown"
    later.add_task(_send_link_or_refusal, request.app, members, wanted, ip)


async def _send_link_or_refusal(app: FastAPI, members: MemberList, wanted: LinkRequest, ip: str) -> None:
    settings = app.state.settings
    found = match(members, wanted.number, wanted.email)
    # Known: `FORWARDED_ALLOW_IPS=*` in the Containerfile trusts X-Forwarded-For from anyone, so if the ingress
    # adds to that header instead of replacing it, a client can claim any address and dodge the limit per IP.
    # The limits per address and per member still hold.
    counted = [(f"to:{wanted.email}", 3, HOUR), (f"to:{wanted.email}", 10, DAY), (f"ip:{ip}", 30, HOUR)]
    if found:
        counted.append((f"member:{found[0].member_no}", 10, HOUR))
    if not app.state.mail_limits.allow(counted):
        log.warning("A sign-in mail was not sent, since too many have been sent lately")
        return
    if found is None:
        await app.state.mailer.send(wanted.email, *refusal_mail(settings))
        return
    member, field = found
    secret = secrets.token_urlsafe(32)
    try:
        async with app.state.database.connection() as db:
            await db.execute("DELETE FROM email_link WHERE expires_at < now()")
            await db.execute(
                """
                INSERT INTO email_link (secret_hash, address_tag, member_no, address_field, expires_at)
                VALUES (%s, %s, %s, %s, now() + make_interval(secs => %s))
                """,
                (_secret_hash(secret), address_tag(secret, wanted.email), member.member_no, field, LINK_SECONDS),
            )
    except Exception as error:  # nobody waits for this, so the log is the only trace
        log.error("Could not store a sign-in link: %s", type(error).__name__)
        return
    # In the link, since it may be opened in another browser than the one that asked. The secret has no slash,
    # so the page's address begins at the first one.
    to = page_after_sign_in(wanted.to)
    link = f"{settings.PUBLIC_URL}/email-link#{secret}{'' if to == '/' else to}"
    await app.state.mailer.send(wanted.email, *link_mail(settings, member, link))


@router.post("/redeem", status_code=204)
async def redeem(link: Link, request: Request, members: Members, database: Database) -> None:
    """Use a link, once. Everything that let it be sent is checked again."""
    async with database.connection() as db:
        row = await (
            await db.execute(
                """
                DELETE FROM email_link WHERE secret_hash = %s AND expires_at > now()
                RETURNING member_no, address_field, address_tag
                """,
                (_secret_hash(link.secret),),
            )
        ).fetchone()
    if row is None:
        raise HTTPException(400, "link_not_valid")
    member_no, field, tag = row
    member = members.get(member_no)
    address = member and member.addresses.get(field)
    if not (
        address
        and hmac.compare_digest(tag, address_tag(link.secret, address))
        and (field == "own" or member.under_18())
    ):
        raise HTTPException(400, "link_not_valid")
    session_tag = address_tag(request.app.state.settings.SESSION_SECRET, address)
    start_session(request, Session(member.member_no, "email", field, session_tag))


def link_mail(settings: Settings, member: Member, link: str) -> tuple[str, str]:
    return (
        f"Logga in hos {settings.GROUP_NAME}",
        f"""Hej!

Här är länken för att logga in som {member.name} hos {settings.GROUP_NAME}:

{link}

Länken gäller i {LINK_SECONDS // 60} minuter och fungerar en gång. Har du inte bett om den kan du \
strunta i det här mejlet.

{_signature(settings)}""",
    )


def refusal_mail(settings: Settings) -> tuple[str, str]:
    """The same for every failure, and without the number, so it says nothing about who is a member."""
    return (
        f"Inloggningen hos {settings.GROUP_NAME} gick inte",
        f"""Hej!

Någon, kanske du, försökte logga in hos {settings.GROUP_NAME} med den här e-postadressen. Det gick inte, \
eftersom numret och adressen inte hör ihop.

Kontrollera att
- personnumret eller medlemsnumret är rätt skrivet
- e-postadressen är den som står i Scoutnet, antingen medlemmens egen eller, om medlemmen är under 18 år, \
en vårdnadshavares.

Har du inte försökt logga in kan du strunta i det här mejlet.

{_signature(settings)}""",
    )


def _signature(settings: Settings) -> str:
    return (
        f"Frågor? Kontakta {settings.CONTACT_EMAIL}. Svar på det här mejlet läses inte.\n\n{settings.GROUP_NAME}"
    )


class Mailer:
    def __init__(self, settings: Settings):
        self._settings = settings

    def _allowed(self, to: str) -> bool:
        """In a test version, only the listed addresses, so that a copy of the real member list cannot mail
        anyone by mistake.
        """
        if not self._settings.DEMO:
            return True
        allowed = [entry.lower() for entry in self._settings.DEMO_MAIL_TO]
        return to in allowed or any(entry.startswith("@") and to.endswith(entry) for entry in allowed)

    async def send(self, to: str, subject: str, body: str) -> None:
        """Never raises, and never logs the address or the text: both are personal."""
        to = to.lower()
        if not self._allowed(to):
            log.info("A mail was dropped, since DEMO allows only the addresses in DEMO_MAIL_TO")
            return
        message = EmailMessage()
        message["From"] = self._settings.MAIL_FROM
        message["To"] = to
        message["Subject"] = subject
        message["Date"] = formatdate(localtime=True)
        message["Message-ID"] = make_msgid(domain=self._settings.MAIL_FROM.rpartition("@")[2] or None)
        message.set_content(body, cte="quoted-printable")
        try:
            await asyncio.to_thread(self._deliver, message, to)
        except (OSError, smtplib.SMTPException) as error:
            log.error("Could not send a mail: %s", type(error).__name__)

    def _deliver(self, message: EmailMessage, to: str) -> None:
        # Neither TLS nor a login, which suits a relay inside the cluster such as postfix-mail. Add them when a
        # group's relay needs them.
        with smtplib.SMTP(self._settings.SMTP_HOST, self._settings.SMTP_PORT, timeout=15) as smtp:
            # Named here, since the relay would otherwise send to every address it finds in the To header.
            smtp.send_message(message, to_addrs=[to])
