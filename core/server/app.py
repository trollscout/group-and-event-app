"""Puts the core and the chosen modules together into one application.

The folder it is started in is the app: its modules are in modules/ and its built front-end in dist/. Its logo, if
it has one, is logo.png or the like.
Run as `python -m core.server.app`, it prints the API description for every module there is, and with --core
for the core alone.
"""

import json
import logging
import sys
from contextlib import asynccontextmanager
from importlib import import_module
from pathlib import Path
from typing import Literal

import httpx2
from fastapi import APIRouter, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel
from starlette.middleware.sessions import SessionMiddleware

from . import MenuEntry, Module, auth, email_login, forms
from .auth import (
    AccessLogger,
    CurrentSession,
    MayImpersonate,
    Method,
    SignedInMember,
    Viewer,
    could_impersonate,
    signed_in,
)
from .config import Settings
from .members import AddressField, MemberList, Members, ScoutnetReader
from .project import ProjectReader, load_people
from .storage import CORE_MIGRATIONS, Encrypter, connect, migrate

log = logging.getLogger(__name__)

APP_FOLDER = Path.cwd()
WEB_BUILD = APP_FOLDER / "dist"
MODULES_FOLDER = APP_FOLDER / "modules"
LOGO_TYPES = (".png", ".svg", ".jpg", ".jpeg", ".webp")

core_api = APIRouter(prefix="/api", tags=["core"])

# The fonts come from Scouterna's CDN, which is there for scout groups' own sites and apps. Nothing else
# is loaded from elsewhere.
FONTS = "https://cdn.scouterna.net"
CONTENT_SECURITY_POLICY = (
    f"default-src 'self'; style-src 'self' {FONTS}; font-src {FONTS}; img-src 'self' data:; "
    "frame-ancestors 'none'; object-src 'none'"
)


def available_modules() -> list[str]:
    return sorted(path.parent.name for path in MODULES_FOLDER.glob("*/server.py"))


def load_module(name: str) -> Module:
    """Import `modules/<name>/server.py`, which must define `module`."""
    if name not in available_modules():
        raise ValueError(f"There is no module named {name!r}. Available: {', '.join(available_modules())}")
    return import_module(f"modules.{name}.server").module


def find_logo(folder: Path) -> Path | None:
    """The group's logo, such as `logo.png`. The suffix gives the type it is served as."""
    found = [file for file in sorted(folder.glob("logo.*")) if file.suffix.lower() in LOGO_TYPES]
    if len(found) > 1:
        raise ValueError(f"The app can have only one logo, not {', '.join(file.name for file in found)}")
    return found[0] if found else None


class Installation(BaseModel):
    group_name: str
    logo: bool
    modules: list[str]
    # Whether the members are a scout group's or those registered on an event's project.
    people_from: Literal["group", "project"]
    demo: bool
    email_login: bool
    # Whom to ask for help with signing in.
    contact_email: str | None


class Me(BaseModel):
    member_no: int
    name: str
    impersonated: bool
    may_impersonate: bool
    signed_in_with: Method
    address_field: AddressField | None
    # Signed in by email, and ScoutID would show more, such as a troop they lead.
    more_with_scoutid: bool


class ShownModule(MenuEntry):
    name: str


@core_api.get("/installation")
async def installation(request: Request) -> Installation:
    """What this installation is. Open to everyone, because the sign-in page needs it."""
    settings = request.app.state.settings
    return Installation(
        group_name=settings.GROUP_NAME,
        logo=request.app.state.logo is not None,
        modules=settings.MODULES,
        people_from="project" if settings.from_project else "group",
        demo=settings.DEMO,
        email_login=settings.EMAIL_LOGIN,
        contact_email=settings.CONTACT_EMAIL or None,
    )


@core_api.get("/logo", include_in_schema=False)
async def logo(request: Request) -> FileResponse:
    """The group's logo. Open to everyone, because the sign-in page shows it."""
    if not (file := request.app.state.logo):
        raise HTTPException(404)
    # Asked for again on each page, but answered from the browser's copy while the file is unchanged.
    return FileResponse(file, headers={"Cache-Control": "no-cache"})


@core_api.get("/me")
async def me(
    request: Request, session: CurrentSession, viewer: Viewer, may_impersonate: MayImpersonate, members: Members
) -> Me:
    more = False
    if viewer.signed_in_with == "email":
        # The same member with their roles, as they would be after signing in through ScoutID.
        with_roles = signed_in(members.get(viewer.member_no), "scoutid")
        modules = request.app.state.modules
        more = (
            could_impersonate(request, with_roles)
            or await _menu(request, with_roles, members) != await _menu(request, viewer, members)
            or any(m.reaches_others and m.reaches_others(with_roles, members) for m in modules)
        )
    return Me(
        member_no=viewer.member_no,
        name=viewer.name,
        impersonated=session.impersonator is not None,
        may_impersonate=may_impersonate,
        signed_in_with=viewer.signed_in_with,
        address_field=viewer.address_field,
        more_with_scoutid=more,
    )


@core_api.get("/menu")
async def menu(request: Request, viewer: Viewer, members: Members) -> list[ShownModule]:
    """The modules this person sees, each with its one menu entry. Each module decides for itself."""
    return await _menu(request, viewer, members)


async def _menu(request: Request, viewer: SignedInMember, members: MemberList) -> list[ShownModule]:
    shown = []
    for module in request.app.state.modules:
        entry = await module.menu(viewer, members)
        if entry is not None:
            shown.append(ShownModule(name=module.name, **entry.model_dump()))
    return shown


def create_api(modules: list[Module], *, allow_impersonation: bool, allow_email_login: bool, **options) -> FastAPI:
    """The routes alone, which is all that is needed to describe the API."""
    app = FastAPI(
        title="group-and-event-app",
        openapi_url="/api/openapi.json",
        docs_url="/api/docs",
        redoc_url=None,
        **options,
    )
    app.state.modules = modules
    app.include_router(auth.scoutid_router)
    app.include_router(core_api)
    if allow_impersonation:
        app.include_router(auth.impersonation_router)
    if allow_email_login:
        app.include_router(email_login.router)
    for module in modules:
        app.include_router(module.router, prefix=f"/api/{module.name}", tags=[module.name])

    describe = app.openapi

    def openapi() -> dict:
        # Forms are the core's, so the front-end gets their types even when no module has a form.
        if app.openapi_schema is None:
            schemas = describe().setdefault("components", {}).setdefault("schemas", {})
            for name, schema in forms.openapi_schemas().items():
                schemas.setdefault(name, schema)
        return app.openapi_schema

    app.openapi = openapi
    return app


def create_app(settings: Settings | None = None, transport: httpx2.AsyncBaseTransport | None = None) -> FastAPI:
    """The whole application. Tests pass a `transport` that answers for ScoutID and Scoutnet."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # httpx2 logs whole URLs at INFO, and those carry sign-in codes.
    logging.getLogger("httpx2").setLevel(logging.WARNING)
    settings = settings or Settings()
    if settings.ALLOW_IMPERSONATION:
        roles = ", ".join(settings.IMPERSONATOR_ROLES)
        log.warning("ALLOW_IMPERSONATION is set: %s can become any member. Never use real information.", roles)
    if settings.DEMO and settings.EMAIL_LOGIN and not settings.DEMO_MAIL_TO:
        log.warning(
            "DEMO is on and DEMO_MAIL_TO is empty: every sign-in mail is dropped. Turn DEMO off for real use."
        )
    if settings.SCOUTNET_CACHE_FILE:
        log.warning("SCOUTNET_CACHE_FILE is set: the member list is read from %s", settings.SCOUTNET_CACHE_FILE)
    modules = [load_module(name) for name in settings.MODULES]
    people = load_people() if settings.from_project else None
    forms_in_use = {module.name: forms.load_form(module.form) for module in modules if module.form}

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with (
            connect(settings.DATABASE_URL, settings.DATABASE_SCHEMA) as database,
            httpx2.AsyncClient(transport=transport) as http,
        ):
            async with database.connection() as db:
                folders = {"core": CORE_MIGRATIONS} | {m.name: m.migrations for m in modules if m.migrations}
                await migrate(db, folders, settings.DATABASE_SCHEMA)
            app.state.database = database
            if people:
                app.state.scoutnet = ProjectReader(http, settings, people)
            else:
                app.state.scoutnet = ScoutnetReader(
                    http,
                    settings.SCOUTNET_URL,
                    settings.SCOUTNET_GROUP_ID,
                    settings.SCOUTNET_MEMBERLIST_KEY,
                    settings.SCOUTNET_CACHE_FILE,
                    waiting_list=settings.SCOUTNET_WAITING_LIST,
                )
            yield

    app = create_api(
        modules,
        allow_impersonation=settings.ALLOW_IMPERSONATION,
        allow_email_login=settings.EMAIL_LOGIN,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.people = people
    app.state.forms = forms_in_use
    app.state.logo = find_logo(APP_FOLDER)
    app.state.mailer = email_login.Mailer(settings)
    app.state.mail_limits = email_login.MailLimits()
    app.state.encryption = Encrypter(settings.ENCRYPTION_KEYS)
    app.state.access_log = AccessLogger(settings.ACCESS_LOG)
    app.state.oauth = auth.create_oauth(settings, **({"transport": transport} if transport else {}))

    @app.middleware("http")
    async def protect(request: Request, call_next):
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        # Scouterna's Traefik redirects to https but does not send this, so the app does. Not on local http,
        # where the browser would then refuse plain http on localhost for a year.
        if settings.secure_cookies:
            response.headers["Strict-Transport-Security"] = "max-age=31536000"
        if request.url.path.startswith(("/api/", "/auth/")):
            response.headers.setdefault("Cache-Control", "no-store")
        # The API description page loads its scripts from elsewhere.
        if request.url.path != "/api/docs":
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
        return response

    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.SESSION_SECRET,
        max_age=auth.SESSION_SECONDS,
        same_site="lax",
        https_only=settings.secure_cookies,
    )

    # Fails while the database is down. Use it to decide whether the app gets traffic (readiness), not
    # whether to restart it (liveness): a restart does not bring the database back.
    @app.get("/healthz", include_in_schema=False)
    async def healthz(request: Request) -> dict[str, str]:
        async with request.app.state.database.connection(timeout=5) as db:
            await db.execute("SELECT 1")
        return {"status": "ok"}

    if WEB_BUILD.exists():
        _serve_web(app)
    return app


KEEP_FOR_EVER = "public, max-age=31536000, immutable"


def _serve_web(app: FastAPI) -> None:
    """Serve the built front-end, answering every address it owns with its start page.

    Vite puts the scripts and styles under assets/, with a name that changes whenever the content does. They
    can be kept for ever. The start page names the current ones, so it is asked for again every time.
    """
    files = {f"/{file.relative_to(WEB_BUILD)}": file for file in WEB_BUILD.rglob("*") if file.is_file()}

    @app.get("/{path:path}", include_in_schema=False)
    async def web(request: Request, path: str) -> FileResponse:
        if path.startswith(("api/", "auth/")):
            raise HTTPException(404)
        if path.startswith("assets/"):
            # A page from before a deploy can ask for a file that is gone. The start page in its place would
            # fail as a confusing script error.
            if f"/{path}" not in files:
                raise HTTPException(404)
            return FileResponse(files[f"/{path}"], headers={"Cache-Control": KEEP_FOR_EVER})
        return FileResponse(files.get(f"/{path}", WEB_BUILD / "index.html"), headers={"Cache-Control": "no-cache"})


if __name__ == "__main__":
    names = [] if "--core" in sys.argv else available_modules()
    api = create_api([load_module(name) for name in names], allow_impersonation=True, allow_email_login=True)
    print(json.dumps(api.openapi(), indent=2, ensure_ascii=False))
