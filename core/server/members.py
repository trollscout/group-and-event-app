"""Who is in the group, read from Scoutnet's member list and kept in memory.

Scoutnet decides who holds which role. Nothing about members is stored in our database, so a role
removed in Scoutnet is gone here within `FRESH_SECONDS`. The roles are passed on as Scoutnet gives them:
what a role lets someone do is for each module to decide.
"""

import asyncio
import contextlib
import json
import logging
import re
import time
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Annotated, Any, Literal

import httpx2
from fastapi import Depends, HTTPException, Request

log = logging.getLogger(__name__)

FRESH_SECONDS = 15 * 60
RETRY_SECONDS = 60
# Scoutnet being down must not lock leaders out during a hike, but old roles cannot live on forever.
MAX_AGE_SECONDS = 24 * 60 * 60


# Where in Scoutnet an email address is written. Scoutnet calls the guardians "mum" and "dad".
AddressField = Literal["guardian_1", "guardian_2", "own"]
ADDRESS_FIELDS: dict[AddressField, str] = {
    "guardian_1": "contact_email_mum",
    "guardian_2": "contact_email_dad",
    "own": "email",
}


def _birth_date(personal_number: str) -> date:
    """Raises ValueError if the number holds no date."""
    year, month, day = int(personal_number[:4]), int(personal_number[4:6]), int(personal_number[6:8])
    # A coordination number (samordningsnummer) adds 60 to the day.
    return date(year, month, day - 60 if day > 60 else day)


def _is_personal_number(digits: str) -> bool:
    try:
        return len(digits) == 12 and _birth_date(digits) is not None
    except ValueError:
        return False


def today() -> date:
    """In UTC, which is at most two hours off from Sweden. On a birthday that hardly matters."""
    return datetime.now(UTC).date()


@dataclass(frozen=True)
class Member:
    member_no: int
    first_name: str
    last_name: str
    troop_id: int | None
    # Scoutnet's role ids, such as "2" for avdelningsledare, by the troop they are held in. A leader often
    # holds roles in a troop other than `troop_id`.
    troop_roles: dict[int, frozenset[str]]
    # Scoutnet's keys, such as "it_manager", for roles in the group itself.
    group_roles: frozenset[str]
    # Twelve digits, YYYYMMDDNNNN. Scoutnet requires one of every member and lets no two share it, so a
    # member who comes back gets their old member number. Kept out of repr, as are the addresses, so that a
    # logged member does not leak them.
    personal_number: str = field(repr=False)
    # Lowercased, and only the fields that hold an address.
    addresses: dict[AddressField, str] = field(default_factory=dict, repr=False)

    @property
    def name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @property
    def born(self) -> date:
        return _birth_date(self.personal_number)

    def under_18(self) -> bool:
        try:
            eighteen = self.born.replace(year=self.born.year + 18)
        except ValueError:  # born on 29 February
            eighteen = date(self.born.year + 18, 3, 1)
        return today() < eighteen


class MemberList:
    """One reading of the member list."""

    def __init__(self, members: Iterable[Member], troop_names: dict[int, str]):
        self._by_no = {member.member_no: member for member in members}
        self._troop_names = troop_names

    def get(self, member_no: int) -> Member | None:
        return self._by_no.get(member_no)

    def everyone(self) -> list[Member]:
        return sorted(self._by_no.values(), key=lambda m: (m.first_name, m.last_name))

    def troop_name(self, troop_id: int) -> str:
        return self._troop_names.get(troop_id, f"Avdelning {troop_id}")

    def by_number(self, number: str) -> Member | None:
        """The member a number typed by a person means: a member number, or a personal number with or without
        century. Without century, two members born a hundred years apart could share it, and then it means none.
        """
        digits = re.sub(r"[\s+-]", "", number)
        if not digits.isdigit():
            return None
        if len(digits) <= 8:
            return self.get(int(digits))
        if len(digits) in (10, 12):
            found = [m for m in self._by_no.values() if m.personal_number.endswith(digits)]
            return found[0] if len(found) == 1 else None
        return None

    def in_troop(self, troop_id: int) -> list[Member]:
        """The members who belong to a troop, sorted by name. Those who only hold a role in it are not here."""
        return [member for member in self.everyone() if member.troop_id == troop_id]


class ReadingError(ValueError):
    """What was read is not usable. The message is a code, which is safe to log and to show."""


class NothingToRead(Exception):
    """The service does not answer and there is no recent enough reading to fall back on."""


def _value(fields: dict[str, Any], name: str) -> str:
    return str((fields.get(name) or {}).get("value") or "").strip()


def parse_members(payload: dict[str, Any], group_id: str) -> MemberList:
    """Read Scoutnet's `/api/group/memberlist` answer for the group `group_id`.

    `payload` can also hold a `waiting`, put there by `ScoutnetReader`: those on the waiting list, who have no
    troop and no roles yet.
    """
    members, troop_names, left_out = [], {}, 0
    # Scoutnet writes an empty object as [], both for the whole list and for a member's roles.
    # Troops and roles give access, so nobody gets any by waiting, whatever Scoutnet might write there.
    waiting = {
        number: fields | {"unit": None, "roles": None} for number, fields in (payload.get("waiting") or {}).items()
    }
    for number, fields in (waiting | (payload["data"] or {})).items():
        unit = fields.get("unit") or {}
        troop_id = int(unit["raw_value"]) if unit.get("raw_value") else None
        if troop_id is not None:
            troop_names[troop_id] = unit.get("value") or f"Avdelning {troop_id}"
        roles = (fields.get("roles") or {}).get("value") or {}
        troop_roles = roles.get("troop") or {}
        # Only this group's, since someone can be a member here and have a role in another group.
        group_roles = (roles.get("group") or {}).get(group_id) or {}
        personal_number = re.sub(r"\D", "", _value(fields, "ssno"))
        if not _is_personal_number(personal_number):
            # Scoutnet should never allow this. Leaving the member out is safer than guessing their age.
            left_out += 1
            continue
        addresses = {name: _value(fields, key).lower() for name, key in ADDRESS_FIELDS.items()}
        members.append(
            Member(
                member_no=int(number),
                first_name=(fields.get("first_name") or {}).get("value") or "",
                last_name=(fields.get("last_name") or {}).get("value") or "",
                troop_id=troop_id,
                troop_roles={int(troop): frozenset(held) for troop, held in troop_roles.items()},
                group_roles=frozenset(role["role_key"] for role in group_roles.values()),
                personal_number=personal_number,
                addresses={name: address for name, address in addresses.items() if "@" in address},
            )
        )
    if left_out:
        log.error("%s members were left out, since they have no valid personal number", left_out)
    return MemberList(members, troop_names)


class KeptReading[T]:
    """Something read from another service and kept in memory, read again when it is no longer fresh."""

    # What is read and from where, for the log.
    what: str

    def __init__(self):
        self._kept_reading: T | None = None
        # Why the last try failed, as a code, or None if it did not.
        self.problem: str | None = None
        self._read_at = 0.0
        self._next_read = 0.0
        self._lock = asyncio.Lock()

    async def _fetch(self) -> T:
        raise NotImplementedError

    async def current(self) -> T:
        # Known: the lock is held while the service is asked, so if it is slow every request waits, up to the
        # 30 s timeout, once every FRESH_SECONDS, although there is a reading to use. Keep serving the old one
        # while one task reads the new one, if this turns out to be a problem.
        async with self._lock:
            if time.monotonic() >= self._next_read:
                await self._read()
            if self._kept_reading is None or time.monotonic() - self._read_at > MAX_AGE_SECONDS:
                raise NothingToRead
            return self._kept_reading

    async def _read(self) -> None:
        try:
            self._kept_reading = await self._fetch()
        # Known to be broad: an odd answer must not stop the app, but a bug in how it is read is then hidden
        # too, and shows only as this line in the log.
        except (httpx2.HTTPError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            # Otherwise only the type, because the message can quote the answer and that is personal data.
            self.problem = str(error) if isinstance(error, ReadingError) else "unavailable"
            log.error("Could not read %s: %s", self.what, f"{type(error).__name__} {self.problem}")
            self._next_read = time.monotonic() + RETRY_SECONDS
        else:
            self.problem = None
            self._read_at = time.monotonic()
            self._next_read = self._read_at + FRESH_SECONDS


class ScoutnetReader(KeptReading[MemberList]):
    """The member list.

    With a `cache_file`, the list is read from Scoutnet once and kept in that file, so that development does
    not ask Scoutnet at every start. Delete the file to read the list again.
    """

    what = "the member list from Scoutnet"

    def __init__(
        self,
        http: httpx2.AsyncClient,
        url: str,
        group_id: str,
        key: str,
        cache_file: Path | None = None,
        *,
        waiting_list: bool = False,
    ):
        super().__init__()
        self._http = http
        self._url = f"{url}/api/group/memberlist"
        self._group_id = group_id
        self._auth = (group_id, key)
        self._cache_file = cache_file
        self._waiting_list = waiting_list

    async def _fetch(self) -> MemberList:
        payload = self._kept()
        if payload is not None:
            return parse_members(payload, self._group_id)
        payload = await self._ask_scoutnet()
        members = parse_members(payload, self._group_id)
        if self._cache_file:
            self._keep(self._cache_file, json.dumps(payload))
        return members

    async def _ask_scoutnet(self) -> dict[str, Any]:
        """If either list fails, both count as unread, so that nobody seems to have left the group."""
        # The waiting list first: someone who gets their place in between is then in both lists, not in neither.
        waiting = {"waiting": (await self._get({"waiting": 1}))["data"]} if self._waiting_list else {}
        return await self._get() | waiting

    async def _get(self, params: dict[str, int] | None = None) -> dict[str, Any]:
        response = await self._http.get(self._url, params=params, auth=self._auth, timeout=30)
        response.raise_for_status()
        return response.json()

    def _kept(self) -> dict[str, Any] | None:
        """What the cache file holds, unless it was written with the waiting list setting the other way."""
        if not self._cache_file or not self._cache_file.exists():
            return None
        payload = json.loads(self._cache_file.read_text())
        return payload if ("waiting" in payload) == self._waiting_list else None

    @staticmethod
    def _keep(cache_file: Path, text: str) -> None:
        """The file holds every member's personal data, so only its owner may read it.

        A list that could not be kept is still a good list, so a failure here is only logged. The file is written
        beside its place and then moved there, so that a failed write never leaves half a list to be read later.
        """
        part = cache_file.with_name(f"{cache_file.name}.part")
        try:
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            part.unlink(missing_ok=True)
            part.touch(mode=0o600)
            part.write_text(text)
            part.replace(cache_file)
        except OSError as error:
            log.error("Could not keep the member list in the cache file: %s", type(error).__name__)
            with contextlib.suppress(OSError):
                part.unlink(missing_ok=True)


async def _current_members(request: Request) -> MemberList:
    try:
        return await request.app.state.scoutnet.current()
    except NothingToRead:
        raise HTTPException(503, "members_unavailable") from None


# What a route asks for to get the member list.
Members = Annotated[MemberList, Depends(_current_members)]
