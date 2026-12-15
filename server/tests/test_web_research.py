import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

from app import web_research
from app.service import Gateway


@pytest.mark.asyncio
async def test_official_page_passage_and_source_date(monkeypatch):
    async def sample(url):
        return (str(url), "text/html", '<title>Handbook</title><meta property="article:published_time" '
                'content="2026-01-01"><script>discard_this</script><p>Available since release 3.</p>')
    monkeypatch.setattr(web_research, "download", sample)
    result = await web_research.research(web_research.OPEN, {"url":"https://example.org/guide","find":"release"})
    assert result["published"] == "2026-01-01"
    assert result["title"] == "Handbook"
    assert result["url"] == "https://example.org/guide"
    assert result["text"] == "Available since release 3."


@pytest.mark.asyncio
async def test_legacy_general_web_access_is_closed():
    for name, args in [("general_web_open", {}), ("general_web_search", {}),
                       ("general_fact_lookup", {"service": "gateway", "connector": "public_web", "tool": "general_web_open"})]:
        ok, result = await Gateway.call_general_tool(None, {}, asyncio.Event(), name, args)
        assert not ok and "web_search_service_required" in result


@pytest.mark.asyncio
async def test_research_continues_past_eight_calls_per_tool(monkeypatch):
    from app.skill_bridge import SkillBridge
    from app.sheets_mcp_client import SheetsMcpError

    db = SimpleNamespace(lock=asyncio.Lock(), tx=asyncio.Lock,
                         one=AsyncMock(return_value={"skill_ids": '["test"]'}), run=AsyncMock())
    bridge = SkillBridge(db, None, {}, {}, "owner", "reg", {"turn_id": "turn"},
                         {"source_session_id": "session", "source_turn_id": "part"}, None)
    ops = bridge.bind("test", [web_research.SEARCH, web_research.OPEN])

    async def sample(url):
        if url.host == "www.bing.com":
            return str(url), "application/rss+xml", "<rss><channel/></rss>"
        return str(url), "text/html", "<title>Review</title><p>Sample review</p>"

    monkeypatch.setattr(web_research, "download", sample)
    for i in range(10):
        await ops(web_research.SEARCH, {"query": f"review {i}"})
        await ops(web_research.OPEN, {"url": f"https://example.org/{i}"})
    assert db.run.await_count == 10
    assert db.run.await_args.args[1][0] == "part"
    db.one.return_value = {"skill_ids": "[]"}
    with pytest.raises(SheetsMcpError):
        await ops(web_research.SEARCH, {"query": "test"})


@pytest.mark.parametrize("url", ["http://example.org", "https://localhost", "https://user:pass@example.org",
                                  "https://example.org:9000/doc", "https://127.0.0.1/"])
def test_public_document_urls(url):
    with pytest.raises(ValueError):
        web_research.public_url(url)


@pytest.mark.asyncio
@pytest.mark.parametrize("status,body,expected", [
    (200, b'{"web":{"results":[{"url":"https://example.org/","description":"ok"}]}}', "Brave API"),
    (200, b'{"web":{"results":[]}}', "Brave API"),
    (200, b'not json', "Bing RSS"), (302, b'', "Bing RSS"),
    (401, b'', "Bing RSS"), (429, b'', "Bing RSS"), (503, b'', "Bing RSS"),
])
async def test_brave_provider_and_fallback(monkeypatch, tmp_path, status, body, expected):
    from contextlib import asynccontextmanager

    key = tmp_path / "brave-key.log"
    monkeypatch.setattr(web_research, "BRAVE_KEY", key)
    bing = AsyncMock(return_value=("", "application/rss+xml", "<rss><channel/></rss>"))
    monkeypatch.setattr(web_research, "download", bing)
    args = {"query": "test", "country": "KR", "search_lang": "ko", "freshness": "pw", "count": 3, "offset": 1}
    key.write_text("")
    assert (await web_research.search(args))["fallback_reason"] == "key_unavailable"
    bing.reset_mock()
    key.write_text("test-only-key\n")

    async def chunks(size):
        yield body

    @asynccontextmanager
    async def request(self, url, **kwargs):
        assert url == "https://api.search.brave.com/res/v1/web/search"
        assert kwargs["allow_redirects"] is False
        assert kwargs["headers"]["X-Subscription-Token"] == "test-only-key"
        assert kwargs["params"]["search_lang"] == "ko" and kwargs["params"]["offset"] == 1
        yield SimpleNamespace(status=status, content=SimpleNamespace(iter_chunked=chunks))

    monkeypatch.setattr(web_research.aiohttp.ClientSession, "get", request)
    result = await web_research.search(args)
    assert result["provider"] == expected
    assert "test-only-key" not in str(result)
    if expected == "Bing RSS":
        bing.assert_awaited_once()
        assert str(bing.await_args.args[0]) == "https://www.bing.com/search?q=test&format=rss"
    else:
        bing.assert_not_awaited()
        if b"example.org" in body:
            assert result["candidates"][0]["snippet"] == "ok"


@pytest.mark.asyncio
async def test_brave_timeout_and_validation(monkeypatch, tmp_path):
    key = tmp_path / "brave-key.log"
    key.write_text("test")
    monkeypatch.setattr(web_research, "BRAVE_KEY", key)
    brave = AsyncMock(side_effect=TimeoutError)
    monkeypatch.setattr(web_research, "brave_search", brave)
    monkeypatch.setattr(web_research, "download", AsyncMock(return_value=("", "", "<rss><channel/></rss>")))
    for invalid in [{"count": 21}, {"offset": -1}, {"freshness": "bad"}]:
        with pytest.raises(ValueError):
            await web_research.search({"query": "test", **invalid})
    brave.assert_not_called()
    assert (await web_research.search({"query": "test"}))["provider"] == "Bing RSS"


def test_provider_footer():
    from app.chat_plan import with_search_providers
    rows = [{"web_providers": '{"Brave API":1}'}, {"web_providers": '{"Bing RSS":1}'}]
    assert with_search_providers("답변", rows).endswith("검색 경로 · Brave API, Bing RSS")
    assert with_search_providers("답변", []) == "답변"
    assert with_search_providers('{"ok":1}', rows) == '{"ok":1}'
