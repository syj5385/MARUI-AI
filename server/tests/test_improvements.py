import asyncio
from uuid import uuid4

import pytest

from test_gateway import KEY, OTHER, server

pytestmark = pytest.mark.asyncio
URL = "/v1/improvements"


def entry(content="  개선 의견\n두 번째 줄  "):
    return {"content": content, "request_id": str(uuid4())}


async def test_shared_without_identity_and_retry(server):
    assert (await server.get(URL)).status_code == 401
    assert (await server.post(URL, json=entry())).status_code == 401
    body = entry()
    a, b = await asyncio.gather(*(server.post(URL, headers=OTHER, json=body) for _ in range(2)))
    assert a.status_code == b.status_code == 200
    row = a.json()
    assert row == b.json() and set(row) == {"id", "content", "created_at"}
    assert row["content"] == body["content"].strip()
    assert (await server.get(URL, headers=KEY)).json()["items"] == [row]
    body["content"] = "다른 의견"
    assert (await server.post(URL, headers=OTHER, json=body)).status_code == 409
    other = (await server.post(URL, headers=KEY, json=body)).json()
    assert (await server.get(URL, headers=OTHER)).json()["items"] == [other, row]
    db = server.gateway.db
    async with db.tx():
        await db.run("DELETE FROM clients WHERE owner_id='second'")
    assert (await server.get(URL, headers=OTHER)).status_code == 401
    assert (await server.get(URL, headers=KEY)).json()["items"] == [other]


async def test_browser_auth_and_validation(server):
    url = "https://test" + URL
    origin = {"Origin": "https://test"}
    web = {"X-Chat-Client": "web"}
    login = await server.post("https://test/v1/browser/login", headers=OTHER | origin)
    assert login.is_success
    assert (await server.get(url)).status_code == 401
    assert (await server.post(url, headers=web, json=entry())).status_code == 403
    for data in [entry(" \n "), entry("x"*1001), entry() | {"owner_id": "first"}]:
        assert (await server.post(url, headers=web | origin, json=data)).status_code == 422
    assert (await server.get(url, headers=web)).json()["items"] == []
    row = await server.post(url, headers=web | origin, json=entry("<b>원문</b>"))
    assert row.is_success
    assert (await server.get(URL, headers=KEY)).json()["items"][0]["content"] == "<b>원문</b>"


async def test_pagination_while_new_items_arrive(server):
    for i in range(31):
        assert (await server.post(URL, headers=KEY, json=entry(str(i)))).is_success
    page = (await server.get(URL, headers=OTHER)).json()
    assert [i["content"] for i in page["items"]] == list(map(str, range(30, 0, -1)))
    await server.post(URL, headers=OTHER, json=entry())
    page = (await server.get(URL, headers=OTHER, params={"before": page["next_before"]})).json()
    assert page["next_before"] is None and [i["content"] for i in page["items"]] == ["0"]
