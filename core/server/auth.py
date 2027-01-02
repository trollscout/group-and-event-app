"""Who is signed in, and what they did: sign-in through ScoutID, the session, the access log and impersonation.

ScoutID, or a link sent by email (see `email_login`), only tells us who someone is. What they may do comes
from the member list, see `members`. The session is a signed cookie holding the member number, the time and
the way of sign-in, and for email which address field the link went to, with a tag that tells whether the
address is still there. In a test version it can also hold who is really signed in, see "Impersonation" below.
For someone with a role on an event's project it also holds what ScoutID said about them, see `RoleHolder`.
All of it is read and written through `Session`.

Routes ask for the signed-in member as `Viewer`. It is looked up in the member list on every request.
"""

import hashlib
import hmac
import logging
import re
import time
from collections.abc import Iterable
from dataclasses import asdict, dataclass, field, fields, replace
from datetime import date
from typing import Annotated, Any, Literal
from urllib.parse import urlencode

import httpx2
from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from joserfc.errors import JoseError
from psycopg import AsyncConnection
from pydantic import BaseModel

from .config import Settings
from .members import AddressField, Member, Members
from .storage import Database

log = logging.getLogger(__name__)

SESSION_SECONDS = 12 * 60 * 60

Method = Literal["scoutid", "email"]

scoutid_router = APIRouter(prefix="/auth", include_in_schema=False)
impersonation_router = APIRouter(prefix="/api/impersonation", tags=["impersonation"])


# ---- The session ----


@dataclass(frozen=True)
class RoleHolder:
    """Someone with a role in Scoutnet on the event's project, as ScoutID described them when they signed in.

    They get in also without a registration, and the app then knows them from nowhere else. Kept in the session, so
    a role taken away in Scoutnet works here until the session ends.
    """

    project_id: str
    # Scoutnet's keys, such as "project_admin".
    roles: list[str]
    first_name: str
    last_name: str
    # YYYY-MM-DD, since the session is JSON. None if ScoutID did not say.
    born: str | None = field(repr=False)


def role_holder(claims: dict[str, Any], project_id: str) -> RoleHolder | None:
    """What ScoutID's token says, if it names a role on this project. `project_roles` holds texts such as
    "54321:project_admin", for all projects.
    """
    held = claims.get("project_roles")
    if not project_id or not isinstance(held, list):
        return None
    parts = [role.partition(":") for role in held if isinstance(role, str)]
    roles = sorted({key for project, _, key in parts if project == project_id and key})
    if not roles:
        return None
    try:
        born = date.fromisoformat(claims["birthdate"]).isoformat()
    except (KeyError, TypeError, ValueError):
        log.warning("ScoutID gave no birth date for someone with a role on the project")
        born = None
    return RoleHolder(
        project_id, roles, str(claims.get("given_name") or ""), str(claims.get("family_name") or ""), born
    )


@dataclass(frozen=True)
class Session:
    member_no: int
    method: Method
    # Only for email. None when an impersonator chose to be someone signed in by email.
    address_field: AddressField | None = None
    address_tag: str | None = None
    # Who is really signed in, while they are being `member_no`. Always signed in through ScoutID.
    impersonator: int | None = None
    # Always about who is really signed in, never about the one they have become.
    role_holder: RoleHolder | None = None
    signed_in_at: int = field(default_factory=lambda: int(time.time()))


def address_tag(key: str, address: str) -> str:
    """Tells whether an address is still the same, without keeping the address."""
    return hmac.new(key.encode(), address.lower().encode(), hashlib.sha256).hexdigest()


def start_session(request: Request, session: Session) -> None:
    """Replace whatever session there was."""
    request.session.clear()
    request.session.update(
        member_no=session.member_no,
        method=session.method,
        address_field=session.address_field,
        address_tag=session.address_tag,
        impersonator=session.impersonator,
        role_holder=asdict(session.role_holder) if session.role_holder else None,
        signed_in_at=session.signed_in_at,
    )


def current_session(request: Request) -> Session:
    session = request.session
    if "method" not in session or time.time() - session["signed_in_at"] > SESSION_SECONDS:
        raise HTTPException(401, "not_signed_in")
    # `get`, since sessions started before 0.14.0 lack it.
    holder = session.get("role_holder")
    return Session(
        member_no=session["member_no"],
        method=session["method"],
        address_field=session["address_field"],
        address_tag=session["address_tag"],
        # `get`, since sessions started before impersonation moved into `Session` lack it.
        impersonator=session.get("impersonator"),
        role_holder=RoleHolder(**holder) if holder else None,
        signed_in_at=session["signed_in_at"],
    )


CurrentSession = Annotated[Session, Depends(current_session)]


# ---- Who is signed in ----


@dataclass(frozen=True)
class SignedInMember(Member):
    """The member as the access rules see them, with how they signed in."""

    signed_in_with: Method = "scoutid"
    address_field: AddressField | None = None
    # Scoutnet's own roles on the event's project, such as "project_admin", as they were at sign-in. Not on
    # `Member`, since they are known only of the person who is signed in.
    project_roles: frozenset[str] = frozenset()


def signed_in(
    member: Member,
    method: Method,
    address_field: AddressField | None = None,
    project_roles: Iterable[str] = (),
) -> SignedInMember:
    if method == "email":
        # Roles are what let someone see others, and seeing others needs ScoutID. Without roles, every
        # module's rules leave someone signed in by email with only their own.
        member = replace(member, troop_roles={}, group_roles=frozenset(), roles=frozenset())
    return SignedInMember(
        **{f.name: getattr(member, f.name) for f in fields(Member)},
        signed_in_with=method,
        address_field=address_field,
        project_roles=frozenset(project_roles),
    )


def address_still_valid(request: Request, member: Member, session: Session) -> bool:
    """The address the link went to is still in that field, and a guardian's only while the member is under 18."""
    address = member.addresses.get(session.address_field)
    if address is None or (session.address_field != "own" and not member.under_18()):
        return False
    expected = address_tag(request.app.state.settings.SESSION_SECRET, address)
    return hmac.compare_digest(expected, session.address_tag or "")


def could_impersonate(request: Request, member: Member) -> bool:
    settings = request.app.state.settings
    # A member has roles of the one kind or the other, by where the app's people come from.
    return settings.ALLOW_IMPERSONATION and any(
        role in member.group_roles or member.has_role(role) for role in settings.IMPERSONATOR_ROLES
    )


async def _may_impersonate(request: Request, session: CurrentSession, members: Members) -> bool:
    """Judges who is really signed in, not who they have become. An impersonator always signed in through
    ScoutID, since that is checked before they can start.
    """
    if session.method != "scoutid" and session.impersonator is None:
        return False
    real = members.get(session.impersonator or session.member_no)
    return real is not None and could_impersonate(request, real)


MayImpersonate = Annotated[bool, Depends(_may_impersonate)]


def _without_registration(request: Request, member_no: int, holder: RoleHolder) -> Member | None:
    """Someone who gets in by their role on the project alone. They have answered nothing and have none of the
    event's roles, so every module's rules leave them with only their own.
    """
    if holder.born is None:
        return None  # as a participant without one: leaving them out is safer than guessing their age
    return Member(
        member_no=member_no,
        first_name=holder.first_name,
        last_name=holder.last_name,
        troop_id=None,
        troop_roles={},
        group_roles=frozenset(),
        born=date.fromisoformat(holder.born),
        answers=dict.fromkeys(request.app.state.people.questions),
    )


async def _viewer(
    request: Request, session: CurrentSession, members: Members, may_impersonate: MayImpersonate
) -> SignedInMember:
    """The signed-in person, or who they have become. Looked up on every request so that lost access is
    lost at once, which includes the right to be someone else and the address a link went to.
    """
    if session.impersonator is not None and not may_impersonate:
        raise HTTPException(401, "not_signed_in")
    member = members.get(session.member_no)
    holder = session.role_holder
    # Not while being someone else, and not after the app was given another project.
    if session.impersonator is not None or (
        holder and holder.project_id != request.app.state.settings.SCOUTNET_PROJECT_ID
    ):
        holder = None
    if member is None and holder:
        member = _without_registration(request, session.member_no, holder)
    if member is None:
        raise HTTPException(403, "not_a_member")
    if session.address_field is not None and not address_still_valid(request, member, session):
        raise HTTPException(401, "not_signed_in")
    return signed_in(member, session.method, session.address_field, holder.roles if holder else ())


Viewer = Annotated[SignedInMember, Depends(_viewer)]


# ---- The access log: who read or changed what about whom, and how they had signed in ----


class AccessLogger:
    """Writes the access log, unless `ACCESS_LOG` is turned off."""

    def __init__(self, on: bool):
        self.on = on

    async def record(
        self,
        db: AsyncConnection,
        *,
        viewer: SignedInMember,
        action: Literal["read", "change", "impersonate"],
        module: str,
        subjects: Iterable[int],
    ) -> None:
        """Record an access on the same connection as the access itself. Each app decides which ones to record.

        Sharing the connection means sharing the transaction, so if this fails, the access fails too.
        """
        if not self.on:
            return
        async with db.cursor() as cursor:
            await cursor.executemany(
                """
                INSERT INTO access_log (actor, action, module, subject, signed_in_with, address_field)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                [
                    (viewer.member_no, action, module, subject, viewer.signed_in_with, viewer.address_field)
                    for subject in subjects
                ],
            )


def _access_log(request: Request) -> AccessLogger:
    return request.app.state.access_log


AccessLog = Annotated[AccessLogger, Depends(_access_log)]


# ---- ScoutID ----


def create_oauth(settings: Settings, **client_options) -> OAuth:
    oauth = OAuth()
    oauth.register(
        "scoutid",
        server_metadata_url=f"{settings.SCOUTID_ISSUER}/.well-known/openid-configuration",
        client_id=settings.SCOUTID_CLIENT_ID,
        client_secret=settings.SCOUTID_CLIENT_SECRET,
        client_kwargs={"scope": "openid profile", "code_challenge_method": "S256", **client_options},
    )
    return oauth


def page_after_sign_in(to: str) -> str:
    """The page someone wanted when they were asked to sign in, or the start page if `to` is not an address.
    Always put it after `PUBLIC_URL`, never alone: a browser reads `//example.org` as another site.
    """
    # A limit, because it is kept in the session cookie, which browsers drop when it grows past 4 kB.
    return to if re.fullmatch(r"/[!-~]{0,999}", to) else "/"


@scoutid_router.get("/login")
async def login(request: Request, to: str = "/"):
    request.session["to"] = page_after_sign_in(to)
    callback = f"{request.app.state.settings.PUBLIC_URL}/auth/callback"
    return await request.app.state.oauth.scoutid.authorize_redirect(request, callback)


@scoutid_router.get("/callback")
async def callback(request: Request):
    settings = request.app.state.settings
    wanted = f"{settings.PUBLIC_URL}{request.session.get('to', '/')}"
    try:
        token = await request.app.state.oauth.scoutid.authorize_access_token(request)
        claims = token["userinfo"]
        member_no = int(claims["scoutnet_member_no"])
    except (OAuthError, JoseError, KeyError, ValueError) as error:
        log.warning("Sign-in failed: %s", type(error).__name__)
        request.session.clear()
        return RedirectResponse(str(httpx2.URL(wanted).copy_merge_params({"login": "failed"})), 303)
    holder = role_holder(claims, settings.SCOUTNET_PROJECT_ID)
    start_session(request, Session(member_no, "scoutid", role_holder=holder))
    return RedirectResponse(wanted, 303)


@scoutid_router.post("/logout")
async def logout(request: Request):
    """Sign out here, and at ScoutID if that is how the person really signed in, because the next person at
    a shared computer must not get in. Reads the cookie directly, since an expired session must sign out too.
    """
    through_scoutid = request.session.get("method") == "scoutid" or request.session.get("impersonator") is not None
    request.session.clear()
    settings = request.app.state.settings
    home = f"{settings.PUBLIC_URL}/"
    if not through_scoutid:
        return RedirectResponse(home, 303)
    # Fetched on the first sign-out after a start, unless a sign-in fetched it first. If ScoutID cannot be
    # reached then, an error here would also lose the cleared cookie, and the person would stay signed in.
    try:
        metadata = await request.app.state.oauth.scoutid.load_server_metadata()
    except (httpx2.HTTPError, ValueError) as error:
        log.warning("Could not reach ScoutID to sign out there: %s", type(error).__name__)
        return RedirectResponse(home, 303)
    if "end_session_endpoint" not in metadata:
        return RedirectResponse(home, 303)
    query = urlencode({"client_id": settings.SCOUTID_CLIENT_ID, "post_logout_redirect_uri": home})
    return RedirectResponse(f"{metadata['end_session_endpoint']}?{query}", 303)


# ---- Impersonation: become another member, to see the app as they see it. Only for test installations ----
#
# The routes exist only where `ALLOW_IMPERSONATION` is set, which `Settings` refuses outside a test version,
# and answer only those with one of the `IMPERSONATOR_ROLES` in the group, or at the event.
# The session then holds the other member's number, so every access rule treats the two alike. It also
# remembers who is really signed in, which is the way back. The impersonator can choose to be the member as
# signed in by email, to see what is left without ScoutID. They must themselves have signed in through ScoutID.


async def _allowed_viewer(viewer: Viewer, may_impersonate: MayImpersonate) -> Member:
    if not may_impersonate:
        raise HTTPException(403, "not_allowed")
    return viewer


AllowedViewer = Annotated[Member, Depends(_allowed_viewer)]


class Target(BaseModel):
    member_no: int
    name: str
    troop: str | None
    # The troops where they hold a role, which tells leaders apart from scouts.
    roles_in: list[str]
    # At an event, which has no troops: their scout group, and the roles the app's people.py gives them.
    home_group: str | None
    roles: list[str]


class NewImpersonation(BaseModel):
    member_no: int
    signed_in_with: Method = "scoutid"


@impersonation_router.get("")
async def impersonation_targets(viewer: AllowedViewer, members: Members) -> list[Target]:
    """Everyone in the group, or at the event."""
    return [
        Target(
            member_no=member.member_no,
            name=member.name,
            troop=None if member.troop_id is None else members.troop_name(member.troop_id),
            roles_in=sorted(members.troop_name(troop) for troop in member.troop_roles),
            home_group=member.home_group,
            roles=sorted(member.roles),
        )
        for member in members.everyone()
    ]


# The body is JSON, which a form on another site cannot send.
@impersonation_router.post("", status_code=204)
async def impersonate(
    new: NewImpersonation,
    request: Request,
    session: CurrentSession,
    viewer: AllowedViewer,
    members: Members,
    database: Database,
    access_log: AccessLog,
) -> None:
    if members.get(new.member_no) is None:
        raise HTTPException(404)
    real = session.impersonator or viewer.member_no
    # What is done from here on is recorded as done by the other member. This is the record of who it was.
    # `may_impersonate` let them in, so the real member is in the list and signed in through ScoutID.
    async with database.connection() as db:
        by = signed_in(members.get(real), "scoutid")
        await access_log.record(db, viewer=by, action="impersonate", module="core", subjects=[new.member_no])
    # The same `signed_in_at`, so switching does not make the session last longer.
    start_session(
        request,
        Session(
            new.member_no,
            new.signed_in_with,
            impersonator=real,
            role_holder=session.role_holder,
            signed_in_at=session.signed_in_at,
        ),
    )


@impersonation_router.delete("", status_code=204)
async def stop_impersonating(request: Request, session: CurrentSession) -> None:
    """Does not ask for `viewer`, so that the way back works even if the other member has left the group."""
    if session.impersonator is not None:
        start_session(
            request,
            Session(
                session.impersonator, "scoutid", role_holder=session.role_holder, signed_in_at=session.signed_in_at
            ),
        )
