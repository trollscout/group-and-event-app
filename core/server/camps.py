"""The group's camps, and who takes part in them.

A camp's name, dates and source are kept in our database. The participants are not: they are read from the
source, a Google sheet or a project in Scoutnet, and kept in memory for a while like the member list. So nobody
is added or removed here. Whoever manages the source decides who is on the list, and which roles may see what
about them is for each module to decide.
"""

import json
import re
import time
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Annotated, Any, Literal
from urllib.parse import quote

import httpx2
from fastapi import Depends, HTTPException, Request
from joserfc import jwt
from joserfc.jwk import RSAKey
from psycopg import AsyncConnection
from pydantic import BaseModel, Field, StringConstraints, field_validator, model_validator

from .config import Settings
from .members import KeptReading, Member, MemberList, NothingToRead, ReadingError, today
from .storage import Encrypter

GOOGLE_TOKEN = "https://oauth2.googleapis.com/token"  # noqa: S105
GOOGLE_SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
ONLY_READ_SHEETS = "https://www.googleapis.com/auth/spreadsheets.readonly"

Line = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]


# ---- What is kept about a camp ----


class SheetSource(BaseModel):
    kind: Literal["sheet"]
    sheet_id: Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{20,}$")]
    # The sheet's tab, and the heading of its column with member numbers or personal numbers.
    tab: Line
    column: Line

    @field_validator("sheet_id", mode="before")
    @classmethod
    def _from_address(cls, value: object) -> object:
        """The whole address of the sheet will do, since that is what people have."""
        found = re.search(r"/spreadsheets/d/([A-Za-z0-9_-]+)", value) if isinstance(value, str) else None
        return found[1] if found else value


class ProjectSource(BaseModel):
    kind: Literal["project"]
    project_id: int = Field(gt=0)


Source = Annotated[SheetSource | ProjectSource, Field(discriminator="kind")]


class NewCamp(BaseModel):
    name: Line
    starts_on: date
    ends_on: date
    source: Source
    # The project's API key for its participants. Left out when a camp is changed, it stays as it is.
    key: Line | None = None

    @model_validator(mode="after")
    def _dates(self):
        if self.starts_on > self.ends_on:
            raise ValueError("the camp ends before it starts")
        # The end decides how long answers can be read, so a mistyped year must not leave them open for long.
        if not today() <= self.ends_on <= today() + timedelta(days=2 * 365):
            raise ValueError("the camp must end today or later, and within two years")
        return self


@dataclass(frozen=True)
class Camp:
    camp_id: int
    name: str
    starts_on: date
    ends_on: date
    source: SheetSource | ProjectSource
    key_encrypted: bytes | None = field(repr=False)


# ---- Reading the participants. Each reader gives their numbers, by where in the source they are ----


async def _get(http: httpx2.AsyncClient, address: str, **options) -> Any:
    response = await http.get(address, timeout=30, **options)
    if response.status_code in (401, 403):
        raise ReadingError("refused")
    if response.status_code == 404:
        raise ReadingError("not_found")
    response.raise_for_status()
    return response.json()


class ProjectReader(KeptReading[dict[int, str]]):
    """Those who take part in a project in Scoutnet and have not cancelled, by member number."""

    what = "a camp's participants from Scoutnet"

    def __init__(self, http: httpx2.AsyncClient, url: str, project_id: int, key: str):
        super().__init__()
        self._http = http
        self._url = f"{url}/api/project/get/participants"
        self._auth = (str(project_id), key)

    async def _fetch(self) -> dict[int, str]:
        payload = await _get(self._http, self._url, auth=self._auth)
        # Scoutnet writes an empty object as [], or null.
        everyone = (payload["participants"] or {}).items()
        return {int(number): number for number, fields in everyone if not fields.get("cancelled")}


def _column_letters(index: int) -> str:
    """0 is A, 25 is Z and 26 is AA."""
    letters = ""
    index += 1
    while index:
        index, letter = divmod(index - 1, 26)
        letters = chr(ord("A") + letter) + letters
    return letters


class SheetReader(KeptReading[dict[int, str]]):
    """The numbers in one column of a Google sheet, by row. No other column is read, only its heading."""

    what = "a camp's participants from Google"

    def __init__(self, http: httpx2.AsyncClient, account: dict[str, str], source: SheetSource):
        super().__init__()
        self._http = http
        self._account = account
        self._sheet = f"{GOOGLE_SHEETS}/{source.sheet_id}"
        # Quoted as in a formula, where a quote in the name is written twice.
        self._tab = "'" + source.tab.replace("'", "''") + "'"
        self._heading = source.column

    async def _fetch(self) -> dict[int, str]:
        token = await self._token()
        titles = await _get(
            self._http,
            self._sheet,
            params={"fields": "sheets.properties.title"},
            headers={"Authorization": f"Bearer {token}"},
        )
        tabs = ["'" + tab["properties"]["title"].replace("'", "''") + "'" for tab in titles["sheets"]]
        if self._tab not in tabs:
            raise ReadingError("no_such_tab")
        headings = next(iter(await self._values(token, "1:1")), [])
        found = [i for i, heading in enumerate(headings) if str(heading).strip() == self._heading]
        if len(found) != 1:
            raise ReadingError("no_such_column" if not found else "several_columns")
        column = _column_letters(found[0])
        rows = await self._values(token, f"{column}2:{column}")
        # An empty cell comes as an empty list.
        numbers = {row: str(cells[0]).strip() for row, cells in enumerate(rows, start=2) if cells}
        return {row: number for row, number in numbers.items() if number}

    async def _values(self, token: str, cells: str) -> list[list[Any]]:
        answer = await _get(
            self._http,
            f"{self._sheet}/values/{quote(f'{self._tab}!{cells}', safe='')}",
            # As typed. A long number would otherwise come as the sheet shows it, such as 2,01505E+11.
            params={"valueRenderOption": "UNFORMATTED_VALUE"},
            headers={"Authorization": f"Bearer {token}"},
        )
        return answer.get("values", [])

    async def _token(self) -> str:
        """Sign in as the service account, by a claim signed with its key."""
        now = int(time.time())
        claims = {
            "iss": self._account["client_email"],
            "scope": ONLY_READ_SHEETS,
            "aud": GOOGLE_TOKEN,
            "iat": now,
            "exp": now + 300,
        }
        signed = jwt.encode({"alg": "RS256"}, claims, RSAKey.import_key(self._account["private_key"]))
        response = await self._http.post(
            GOOGLE_TOKEN,
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": signed},
            timeout=30,
        )
        if response.status_code in (400, 401):
            raise ReadingError("google_account")
        response.raise_for_status()
        return response.json()["access_token"]


# ---- What modules use ----


@dataclass(frozen=True)
class Participants:
    # Sorted by name, and each once however many times they signed up.
    members: list[Member]
    # Those who are nobody in Scoutnet's lists: rows in a sheet, or member numbers in a project. Not a sheet's
    # numbers, since they can be personal numbers.
    unknown: list[int]


class CampRegister:
    def __init__(self, http: httpx2.AsyncClient, settings: Settings, encryption: Encrypter):
        self._http = http
        self._scoutnet = settings.SCOUTNET_URL
        self._encryption = encryption
        file = settings.GOOGLE_SERVICE_ACCOUNT_FILE
        self._account = json.loads(file.read_text()) if file else None
        self._readers: dict[int, tuple[Camp, KeptReading[dict[int, str]]]] = {}

    @property
    def google_address(self) -> str | None:
        """The address to share a sheet with, or None if sheets cannot be read."""
        return self._account["client_email"] if self._account else None

    async def all(self, db: AsyncConnection) -> list[Camp]:
        rows = await db.execute(
            "SELECT id, name, starts_on, ends_on, source, key_encrypted FROM camp ORDER BY starts_on, name"
        )
        return [self._camp(*row) for row in await rows.fetchall()]

    async def get(self, db: AsyncConnection, camp_id: int) -> Camp | None:
        return next((camp for camp in await self.all(db) if camp.camp_id == camp_id), None)

    @staticmethod
    def _camp(camp_id, name, starts_on, ends_on, source, key) -> Camp:
        kinds = {"sheet": SheetSource, "project": ProjectSource}
        return Camp(camp_id, name, starts_on, ends_on, kinds[source["kind"]](**source), key and bytes(key))

    async def save(self, db: AsyncConnection, new: NewCamp, old: Camp | None = None) -> int:
        """Add a camp, or change `old`. Raises `ReadingError` if the source cannot be used as it is."""
        key = None
        if new.source.kind == "sheet" and not self._account:
            raise ReadingError("google_account")
        if new.source.kind == "project":
            if new.key:
                key = self._encryption.encrypt(new.key)
            elif old and old.source == new.source:
                key = old.key_encrypted
            else:
                # A key belongs to one project, so another project needs its own.
                raise ReadingError("key_needed")
        values = (new.name, new.starts_on, new.ends_on, new.source.model_dump_json(), key)
        if old:
            await db.execute(
                """
                UPDATE camp SET name = %s, starts_on = %s, ends_on = %s, source = %s, key_encrypted = %s
                WHERE id = %s
                """,
                (*values, old.camp_id),
            )
            # Read again at once, since a camp is often saved again because something was wrong at the source.
            self._readers.pop(old.camp_id, None)
            return old.camp_id
        row = await db.execute(
            """
            INSERT INTO camp (name, starts_on, ends_on, source, key_encrypted) VALUES (%s, %s, %s, %s, %s)
            RETURNING id
            """,
            values,
        )
        return (await row.fetchone())[0]

    async def remove(self, db: AsyncConnection, camp: Camp) -> None:
        await db.execute("DELETE FROM camp WHERE id = %s", (camp.camp_id,))
        self._readers.pop(camp.camp_id, None)

    async def participants(self, camp: Camp, members: MemberList) -> Participants:
        """Ask only once the viewer is known to be allowed to see them. Answers 503 and why, if the source
        cannot be read and there is no reading from the last day."""
        kept_for, reader = self._readers.get(camp.camp_id, (None, None))
        if reader is None or (kept_for.source, kept_for.key_encrypted) != (camp.source, camp.key_encrypted):
            reader = self._reader(camp)
            self._readers[camp.camp_id] = (camp, reader)
        try:
            numbers = await reader.current()
        except NothingToRead:
            raise HTTPException(503, reader.problem) from None
        found = {place: members.by_number(number) for place, number in numbers.items()}
        taking_part = {member.member_no for member in found.values() if member}
        return Participants(
            members=[member for member in members.everyone() if member.member_no in taking_part],
            unknown=[place for place, member in found.items() if member is None],
        )

    def _reader(self, camp: Camp) -> KeptReading[dict[int, str]]:
        if isinstance(camp.source, ProjectSource):
            key = self._encryption.decrypt(camp.key_encrypted)
            return ProjectReader(self._http, self._scoutnet, camp.source.project_id, key)
        if not self._account:
            raise HTTPException(503, "google_account")
        return SheetReader(self._http, self._account, camp.source)


def _camps(request: Request) -> CampRegister:
    return request.app.state.camps


# What a route asks for to get the camps.
Camps = Annotated[CampRegister, Depends(_camps)]
