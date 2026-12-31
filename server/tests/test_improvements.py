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
    assert row == b.json() and set(row) == {"id", "title", "content", "created_at"}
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


async def test_shared_edit_delete_and_limits(server):
    body = entry("가"*1000) | {"title": "제"*50}
    for invalid in [{"title": " "}, {"title": "제"*51}, {"content": "가"*1001}]:
        assert (await server.post(URL, headers=KEY, json=body | invalid)).status_code == 422
    row = (await server.post(URL, headers=KEY, json=body)).json()
    assert row["title"] == body["title"]
    target = URL + "/" + str(row["id"])
    edit = {"title": "공동 편집", "content": "새 본문"}
    assert (await server.put(target, json=edit)).status_code == 401
    assert (await server.delete(target)).status_code == 401
    assert (await server.put(target, headers=OTHER, json=edit | {"title":""})).status_code == 422
    assert (await server.put(target, headers=OTHER, json=edit)).json() == row | edit
    assert (await server.get(URL, headers=KEY)).json()["items"] == [row | edit]
    origin = {"Origin": "https://test"}
    web = {"X-Chat-Client": "web"}
    await server.post("https://test/v1/browser/login", headers=OTHER | origin)
    assert (await server.delete("https://test"+target, headers=web)).status_code == 403
    assert (await server.delete("https://test"+target, headers=web | origin)).is_success
    assert (await server.put(target, headers=KEY, json=edit)).status_code == 404
    assert (await server.get(URL, headers=KEY)).json()["items"] == []


async def test_legacy_rows_gain_title_once(tmp_path):
    from app.store import Store
    from test_general_core import seed

    db = Store(tmp_path / "legacy")
    await db.open()
    try:
        async with db.tx():
            await seed(db)
            await db.run("ALTER TABLE improvements DROP COLUMN title")
            await db.run("INSERT INTO improvements(owner_id,request_id,content,created_at) VALUES('one','legacy',?,1)",
                         ("제목\n" + "가"*80,))
    finally:
        await db.close()
    for _ in range(2):
        await db.open()
        try:
            row = await db.one("SELECT * FROM improvements WHERE request_id='legacy'")
            assert row["title"] == "제목 " + "가"*47
            assert row["content"] == "제목\n" + "가"*80
        finally:
            await db.close()
