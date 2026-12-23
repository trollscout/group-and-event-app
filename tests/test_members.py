import httpx2
import pytest
from pydantic import ValidationError

from core.server.config import Settings
from core.server.members import (
    FRESH_SECONDS,
    MAX_AGE_SECONDS,
    MembersUnavailable,
    ScoutnetReader,
    parse_members,
)
from tests.fakes.people import member_list


def test_troop_roles_are_kept_as_scoutnet_gives_them():
    members = parse_members(member_list(), "1")
    assert members.get(9002).troop_roles == {102: {"2"}, 103: {"4"}}
    assert members.get(9006).troop_roles == {103: {"5"}}
    assert members.get(9011).troop_roles == {}


def test_troop_holds_those_who_belong_to_it():
    members = parse_members(member_list(), "1")
    assert [m.member_no for m in members.in_troop(101)] == [9011, 9012, 9013, 9001, 9003]
    # Ravi belongs to Vargflocken and holds a role in Bävrarna.
    assert [m.member_no for m in members.in_troop(103)] == [9006, 9031, 9004]


def test_group_roles_count_only_in_this_group():
    members = parse_members(member_list(), "1")
    assert members.get(9005).group_roles == {"it_manager"}
    assert members.get(9003).group_roles == set()


def test_empty_list_is_written_as_an_array():
    assert parse_members({"data": []}, "1").get(9001) is None


class Scoutnet:
    """A Scoutnet that can be switched off, and a clock that can be moved."""

    def __init__(self, monkeypatch, cache_file=None, *, waiting_list=False):
        self.up, self.waiting_up, self.reads, self.now = True, True, 0, 1000.0
        monkeypatch.setattr("core.server.members.time.monotonic", lambda: self.now)
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self._answer))
        self.reader = ScoutnetReader(http, "http://scoutnet", "1", "key", cache_file, waiting_list=waiting_list)

    def _answer(self, request):
        self.reads += 1
        waiting = request.url.params.get("waiting") == "1"
        up = self.up and (self.waiting_up or not waiting)
        return httpx2.Response(200, json=member_list(waiting=waiting)) if up else httpx2.Response(401)


async def test_list_is_read_once_until_it_is_old(monkeypatch):
    scoutnet = Scoutnet(monkeypatch)
    await scoutnet.reader.current()
    await scoutnet.reader.current()
    assert scoutnet.reads == 1
    scoutnet.now += FRESH_SECONDS
    await scoutnet.reader.current()
    assert scoutnet.reads == 2


async def test_old_list_is_used_while_scoutnet_is_down_but_not_forever(monkeypatch):
    scoutnet = Scoutnet(monkeypatch)
    await scoutnet.reader.current()
    scoutnet.up = False
    scoutnet.now += FRESH_SECONDS
    assert (await scoutnet.reader.current()).get(9001)
    scoutnet.now += MAX_AGE_SECONDS
    with pytest.raises(MembersUnavailable):
        await scoutnet.reader.current()


async def test_scoutnet_down_from_the_start(monkeypatch):
    scoutnet = Scoutnet(monkeypatch)
    scoutnet.up = False
    with pytest.raises(MembersUnavailable):
        await scoutnet.reader.current()


async def test_cache_file_is_kept_private_and_used_instead_of_scoutnet(monkeypatch, tmp_path):
    cache_file = tmp_path / "cache" / "members.json"
    await Scoutnet(monkeypatch, cache_file).reader.current()
    assert cache_file.stat().st_mode & 0o777 == 0o600
    scoutnet = Scoutnet(monkeypatch, cache_file)
    scoutnet.up = False
    assert (await scoutnet.reader.current()).get(9001)
    assert scoutnet.reads == 0


async def test_a_list_that_cannot_be_kept_is_still_used(monkeypatch, tmp_path):
    (tmp_path / "cache").write_text("a file where the folder should be")
    scoutnet = Scoutnet(monkeypatch, tmp_path / "cache" / "members.json")
    scoutnet.now += MAX_AGE_SECONDS
    assert (await scoutnet.reader.current()).get(9001)
    await scoutnet.reader.current()
    assert scoutnet.reads == 1


async def test_waiting_list_is_not_asked_for_unless_turned_on(monkeypatch):
    scoutnet = Scoutnet(monkeypatch)
    assert (await scoutnet.reader.current()).get(9051) is None
    assert scoutnet.reads == 1


async def test_those_on_the_waiting_list_have_no_troop_and_no_roles(monkeypatch):
    members = await Scoutnet(monkeypatch, waiting_list=True).reader.current()
    hugo = members.get(9051)
    assert (hugo.troop_id, hugo.troop_roles, hugo.group_roles) == (None, {}, frozenset())
    assert members.get(9011).troop_id == 101


async def test_both_lists_are_kept_when_only_the_waiting_list_fails(monkeypatch):
    scoutnet = Scoutnet(monkeypatch, waiting_list=True)
    before = await scoutnet.reader.current()
    scoutnet.waiting_up = False
    scoutnet.now += FRESH_SECONDS
    # The very same reading, not a new list of members beside the old waiting list.
    assert await scoutnet.reader.current() is before
    assert scoutnet.reads == 3


def test_waiting_gives_no_troop_and_no_roles_even_if_scoutnet_says_so():
    """Lina's record, which has both, as if she were only waiting."""
    lina = member_list()["data"]["9001"]
    members = parse_members({"data": [], "waiting": {"9001": lina}}, "1")
    assert (members.get(9001).troop_id, members.get(9001).troop_roles) == (None, {})
    assert members.in_troop(101) == []


def test_someone_in_both_lists_is_the_member():
    payload = member_list() | {"waiting": {"9011": member_list(waiting=True)["data"]["9051"]}}
    assert parse_members(payload, "1").get(9011).troop_id == 101


def test_an_empty_waiting_list_is_written_as_an_array():
    assert parse_members(member_list() | {"waiting": []}, "1").get(9011)


async def test_cache_file_follows_the_waiting_list_setting(monkeypatch, tmp_path):
    cache_file = tmp_path / "members.json"
    # Each turn of the setting reads Scoutnet again, and the same setting once more uses the file.
    for waiting_list, reads in ((False, 1), (True, 2), (True, 0), (False, 1)):
        scoutnet = Scoutnet(monkeypatch, cache_file, waiting_list=waiting_list)
        members = await scoutnet.reader.current()
        assert (members.get(9051) is not None, scoutnet.reads) == (waiting_list, reads)


def test_birth_date_comes_from_the_personal_number():
    payload = member_list()
    del payload["data"]["9011"]["date_of_birth"]
    assert str(parse_members(payload, "1").get(9011).born) == "2015-05-17"


def test_coordination_number_gives_the_birth_date():
    payload = member_list()
    payload["data"]["9011"]["ssno"]["value"] = "20150577-7890"
    assert str(parse_members(payload, "1").get(9011).born) == "2015-05-17"


def test_member_without_a_valid_personal_number_is_left_out():
    payload = member_list()
    del payload["data"]["9011"]["ssno"]
    payload["data"]["9012"]["ssno"]["value"] = "20151399-1234"
    members = parse_members(payload, "1")
    assert members.get(9011) is None
    assert members.get(9012) is None
    assert members.get(9013) is not None


def test_typed_number_finds_the_member():
    members = parse_members(member_list(), "1")
    alva = members.get(9011).personal_number
    assert members.by_number("9011").member_no == 9011
    assert members.by_number(f"{alva[:8]}-{alva[8:]}").member_no == 9011
    assert members.by_number(alva[2:]).member_no == 9011
    assert members.by_number("12345") is None
    assert members.by_number("abc") is None


def test_cache_file_is_refused_with_real_information(settings):
    with pytest.raises(ValidationError, match="SCOUTNET_CACHE_FILE needs"):
        Settings(_env_file=None, **settings.model_dump() | {"DEMO": False, "SCOUTNET_CACHE_FILE": "members.json"})
