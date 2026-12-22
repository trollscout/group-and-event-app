"""Seeing the app as someone else gives exactly what they may read, no more and no less."""

import pytest


@pytest.fixture
def settings(settings):
    return settings.model_copy(
        update={"MODULES": ["food_health"], "ALLOW_IMPERSONATION": True, "IMPERSONATOR_ROLES": ["it_manager"]}
    )


async def become(client, member_no: int) -> None:
    assert (await client.post("/api/impersonation", json={"member_no": member_no})).status_code == 204


async def test_access_follows_who_one_has_become(browser):
    client = await browser(9005)  # Ines, it_manager, who leads no troop
    assert (await client.get("/api/food_health/troops/101")).status_code == 404
    await become(client, 9001)  # Lina, who leads Bävrarna
    assert (await client.get("/api/food_health/troops/101")).status_code == 200
    await become(client, 9011)  # Alva, a scout there
    assert (await client.get("/api/food_health/troops/101")).status_code == 404
    await client.delete("/api/impersonation")
    assert (await client.get("/api/food_health/troops/101")).status_code == 404


async def test_as_someone_signed_in_by_email_a_leader_sees_only_their_own(browser):
    client = await browser(9005)
    assert (
        await client.post("/api/impersonation", json={"member_no": 9001, "signed_in_with": "email"})
    ).status_code == 204
    assert (await client.get("/api/food_health/troops/101")).status_code == 404
    assert (await client.get("/api/food_health/members/9001")).status_code == 200
