"""Stand-ins for ScoutID, Scoutnet and Google Sheets, so the tests run the same code as production.

Only the tests use them, and an app whose own example.py hands them over, as the demo's does. Any other running
app, in development too, always talks to the real services.
The fake ScoutID has no passwords: a test posts the member number it wants to be.
"""

import base64
import hashlib
import secrets
import time
from typing import Annotated
from urllib.parse import urlencode

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

from .people import member_list

ISSUER = "http://localhost:5173/fake-scoutid"

app = FastAPI()
key = RSAKey.generate_key(2048, {"kid": "fake", "use": "sig", "alg": "RS256"})
codes: dict[str, dict] = {}


@app.get("/api/group/memberlist")
def memberlist(waiting: bool = False) -> dict:
    return member_list(waiting=waiting)


# ---- Who takes part in a camp. A test changes what is in these ----

PROJECT, PROJECT_KEY = 4711, "made-up-key"
SHEET, TAB, COLUMN = "made-up-sheet-id-1234567890", "Formulärsvar 1", "Medlemsnummer"
GOOGLE_ACCOUNT = "health-app@made-up.example.org"
google_key = RSAKey.generate_key(2048)
# {member number: cancelled}
project: dict[int, bool] = {}
# Every row of the sheet, headings first.
sheet: list[list] = []


@app.get("/api/project/get/participants")
def project_participants(request: Request) -> dict:
    asked = base64.b64decode(request.headers["Authorization"].removeprefix("Basic ")).decode()
    if asked != f"{PROJECT}:{PROJECT_KEY}":
        raise HTTPException(401)
    # An empty object is written as [].
    return {"participants": {str(no): {"member_no": no, "cancelled": gone} for no, gone in project.items()} or []}


@app.post("/token")
def google_token(assertion: Annotated[str, Form()]) -> dict:
    claims = jwt.decode(assertion, google_key).claims
    assert claims["scope"].endswith("spreadsheets.readonly")
    if claims["iss"] != GOOGLE_ACCOUNT:
        raise HTTPException(400, "invalid_grant")
    return {"access_token": "google-token"}


def _google(request: Request, sheet_id: str) -> None:
    if request.headers.get("Authorization") != "Bearer google-token":
        raise HTTPException(401)
    if sheet_id != SHEET:
        raise HTTPException(404)


@app.get("/v4/spreadsheets/{sheet_id}")
def google_tabs(request: Request, sheet_id: str) -> dict:
    _google(request, sheet_id)
    return {"sheets": [{"properties": {"title": "Annat"}}, {"properties": {"title": TAB}}]}


@app.get("/v4/spreadsheets/{sheet_id}/values/{cells}")
def google_values(request: Request, sheet_id: str, cells: str) -> dict:
    """Answers only for the headings and for one whole column, which is all the app may ask for."""
    _google(request, sheet_id)
    tab, cells = cells.rsplit("!", 1)
    assert tab == f"'{TAB}'"
    if cells == "1:1":
        return {"values": sheet[:1]}
    first, last = cells.split(":")
    assert first == f"{last}2"
    assert len(last) == 1
    column = [row[ord(last) - ord("A") :][:1] for row in sheet[1:]]
    return {"values": [cell if cell != [""] else [] for cell in column]}


@app.get("/fake-scoutid/.well-known/openid-configuration")
def metadata() -> dict:
    return {
        "issuer": ISSUER,
        "authorization_endpoint": f"{ISSUER}/authorize",
        "token_endpoint": f"{ISSUER}/token",
        "jwks_uri": f"{ISSUER}/jwks",
        "end_session_endpoint": f"{ISSUER}/logout",
        "id_token_signing_alg_values_supported": ["RS256"],
        "token_endpoint_auth_methods_supported": ["client_secret_basic"],
    }


@app.get("/fake-scoutid/jwks")
def jwks() -> dict:
    return KeySet([key]).as_dict(private=False)


@app.post("/fake-scoutid/authorize")
def choose(
    member_no: Annotated[int, Form()],
    redirect_uri: Annotated[str, Form()],
    state: Annotated[str, Form()],
    nonce: Annotated[str, Form()],
    code_challenge: Annotated[str, Form()],
) -> RedirectResponse:
    code = secrets.token_urlsafe()
    codes[code] = {"member_no": member_no, "nonce": nonce, "challenge": code_challenge}
    return RedirectResponse(f"{redirect_uri}?{urlencode({'code': code, 'state': state})}", 303)


@app.post("/fake-scoutid/token")
def token(request: Request, code: Annotated[str, Form()], code_verifier: Annotated[str, Form()]) -> dict:
    chosen = codes.pop(code, None)
    digest = hashlib.sha256(code_verifier.encode()).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    if chosen is None or challenge != chosen["challenge"]:
        raise HTTPException(400, "invalid_grant")
    client = base64.b64decode(request.headers["Authorization"].removeprefix("Basic ")).decode()
    now = int(time.time())
    claims = {
        "iss": ISSUER,
        "aud": client.split(":")[0],
        "sub": f"fake-{chosen['member_no']}",
        "iat": now,
        "exp": now + 300,
        "nonce": chosen["nonce"],
        "scoutnet_member_no": str(chosen["member_no"]),
    }
    return {
        "access_token": "unused",
        "token_type": "Bearer",
        "expires_in": 300,
        "id_token": jwt.encode({"alg": "RS256", "kid": "fake"}, claims, key),
    }


@app.get("/fake-scoutid/logout")
def logout(post_logout_redirect_uri: str) -> RedirectResponse:
    return RedirectResponse(post_logout_redirect_uri, 303)
