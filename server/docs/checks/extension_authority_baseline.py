"""Check the current review API using the project's temporary ASGI test server."""
import pytest
from test_gateway import KEY, OTHER, server, set_password

BASE = "https://test"
REVIEW = BASE + "/v1/admin/tool-requests"
CHAT = BASE + "/v1/tool-library/requests"
WEB = {"Origin": BASE, "X-Chat-Client": "web"}


@pytest.mark.asyncio
@pytest.mark.parametrize("key, expected", [(KEY, 200), (OTHER, 403)])
async def test_review_authentication_channels(server, key, expected):
    assert (await server.get(REVIEW, headers=key)).status_code == expected
    assert (await server.post(BASE + "/v1/browser/login", headers=key | WEB)).status_code == 200
    assert (await server.get(CHAT, headers=WEB)).status_code == 200
    assert (await server.get(REVIEW, headers=WEB)).status_code == 401
    assert (await server.post(REVIEW + "/missing/reviewed", headers=WEB)).status_code == 401
    password = "temporary-test-only"
    await set_password(server.gateway.db, password)
    assert (await server.post(BASE + "/v1/admin/login", headers=WEB, json={"password":password})).status_code == 200
    assert (await server.get(REVIEW, headers=WEB)).status_code == 200
    assert (await server.post(REVIEW + "/missing/reviewed", headers=WEB)).status_code == 409
    assert (await server.post(REVIEW + "/missing/reviewed")).status_code == 403
    assert (await server.get(REVIEW, headers=OTHER)).status_code == 403
    assert (await server.post(BASE + "/v1/admin/logout", headers=WEB)).is_success
    assert (await server.get(REVIEW, headers=WEB)).status_code == 401
    assert (await server.get(CHAT, headers=WEB)).status_code == 200
