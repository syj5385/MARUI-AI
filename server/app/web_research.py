"""Read-only public web research for managed skill operations."""
import asyncio
import ipaddress
import json
import os
from urllib.request import proxy_bypass_environment
import re
import socket
import tempfile
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from xml.etree import ElementTree

import aiohttp
from yarl import URL

BRAVE_KEY = Path("/run/web-search-keys/brave-key.log")
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"
SEARCH = "web.search"
OPEN = "web.open"
BODY_LIMIT = 2_000_000
TEXT_LIMIT = 9000


def public_url(value):
    url = URL(value)
    host = url.raw_host or ""
    if (len(value) > 2048 or url.scheme != "https" or url.port != 443 or url.raw_user is not None or url.raw_password is not None
            or not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]+", host, re.I)):
        raise ValueError("public_https_document_required")
    return url.with_fragment(None)


class PublicResolver(aiohttp.abc.AbstractResolver):
    async def resolve(self, host, port=0, family=socket.AF_INET):
        # The connector uses precisely these checked addresses, including on redirects.
        rows = await asyncio.get_running_loop().getaddrinfo(host, port, family=socket.AF_INET,
                                                           type=socket.SOCK_STREAM)
        addresses = {row[4][0] for row in rows}
        if not addresses or any(not ipaddress.ip_address(ip).is_global or
                                ipaddress.ip_address(ip).is_multicast for ip in addresses):
            raise ValueError("non_public_address")
        return [dict(hostname=host, host=ip, port=port, family=socket.AF_INET,
                     proto=socket.IPPROTO_TCP, flags=socket.AI_NUMERICHOST) for ip in addresses]

    async def close(self):
        pass


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.hidden = None
        self.in_title = False
        self.title = []
        self.text = []
        self.published = None

    def handle_starttag(self, tag, attrs):
        if self.hidden:
            return
        if tag in {"script", "style", "noscript", "svg", "template"}:
            self.hidden = tag
        elif tag == "title":
            self.in_title = True
        elif tag == "meta":
            meta = dict(attrs)
            if (meta.get("property") or meta.get("name")) in {"article:published_time", "datePublished"}:
                self.published = (meta.get("content") or "")[:80]

    def handle_endtag(self, tag):
        if tag == self.hidden:
            self.hidden = None
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if not self.hidden and data.strip():
            (self.title if self.in_title else self.text).append(data.strip())


async def connection_target(target, proxy):
    if not proxy:
        return target, {}
    # Pin CONNECT to a checked address on every hop, even for local proxy bypass.
    # TLS SNI and HTTP Host still identify the original public website.
    rows = await PublicResolver().resolve(target.raw_host, 443)
    options = {"server_hostname": target.raw_host, "headers": {"Host": target.raw_host}}
    if not proxy_bypass_environment(target.raw_host):
        options["proxy"] = proxy
    return target.with_host(rows[0]["host"]), options


async def download(url):
    timeout = aiohttp.ClientTimeout(total=14, connect=5)
    proxy = os.getenv("MARUI_OUTBOUND_PROXY")
    connector = aiohttp.TCPConnector(resolver=None if proxy else PublicResolver(),
                                     force_close=bool(proxy), family=socket.AF_INET)
    async with aiohttp.ClientSession(connector=connector, timeout=timeout, cookie_jar=aiohttp.DummyCookieJar(),
                                     auto_decompress=False, headers={"Accept-Encoding": "identity",
                                     "User-Agent": "LLMServer-Research/1.0"}) as session:
        for _ in range(5):
            target = public_url(str(url))
            address, options = await connection_target(target, proxy)
            async with session.get(address, allow_redirects=False, **options) as response:
                if response.status in {301, 302, 303, 307, 308} and response.headers.get("Location"):
                    url = target.join(URL(response.headers["Location"]))
                    continue
                response.raise_for_status()
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise ValueError("unsupported_document_encoding")
                data = bytearray()
                async for chunk in response.content.iter_chunked(32768):
                    if len(data) + len(chunk) > BODY_LIMIT:
                        raise ValueError("document_too_large")
                    data.extend(chunk)
                return str(target), response.content_type, data.decode(response.charset or "utf-8", errors="replace")
        raise ValueError("too_many_redirects")


def argument(args, key, limit):
    value = args.get(key)
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError("invalid_web_argument")
    return value.strip()


def save_brave_key(value):
    # Only replace this fixed server file, never a path supplied by the client.
    tmp = tempfile.NamedTemporaryFile(dir=BRAVE_KEY.parent, delete=False)
    path = Path(tmp.name)
    try:
        with tmp:
            if value:
                tmp.write(value.encode("ascii") + b"\n")
        path.replace(BRAVE_KEY)
    finally:
        path.unlink(missing_ok=True)


def search_params(args):
    query = argument(args, "query", 400)
    params = {"q": query, "text_decorations": "false", "count": 8}
    for key, pattern in (("country", "[A-Z]{2}"), ("search_lang", "[a-z]{2,3}(-[a-z]{2,4})?"),
                         ("freshness", "pd|pw|pm|py")):
        if key in args:
            value = argument(args, key, 12)
            if not re.fullmatch(pattern, value):
                raise ValueError("invalid_web_argument")
            params[key] = value
    for key, low, high in (("count", 1, 20), ("offset", 0, 9)):
        if key in args:
            if type(args[key]) is not int or not low <= args[key] <= high:
                raise ValueError("invalid_web_argument")
            params[key] = args[key]
    return params


async def brave_search(params, token):
    # Never pass credentials through the redirect-following public document reader.
    timeout = aiohttp.ClientTimeout(total=14, connect=5)
    headers = {"Accept": "application/json", "X-Subscription-Token": token}
    async with aiohttp.ClientSession(timeout=timeout, cookie_jar=aiohttp.DummyCookieJar(),
                                     trust_env=bool(os.getenv("MARUI_OUTBOUND_PROXY"))) as session:
        async with session.get(BRAVE_URL, params=params, headers=headers, allow_redirects=False) as response:
            if response.status != 200:
                raise ValueError("brave_unavailable")
            data = bytearray()
            async for chunk in response.content.iter_chunked(32768):
                if len(data) + len(chunk) > BODY_LIMIT:
                    raise ValueError("search_response_too_large")
                data.extend(chunk)
    payload = json.loads(data)
    web = payload.get("web") if isinstance(payload, dict) else None
    if web is None and isinstance(payload, dict) and isinstance(payload.get("query"), dict) and payload["query"].get("more_results_available") is False:
        return []
    if not isinstance(web, dict) or not isinstance(web.get("results"), list):
        raise ValueError("invalid_search_response")
    entries = []
    for item in web["results"]:
        if not isinstance(item, dict) or not isinstance(item.get("url"), str):
            continue
        try:
            link = public_url(item["url"])
        except ValueError:
            continue
        entries.append({"title": str(item.get("title") or "")[:240], "url": str(link),
                        "snippet": str(item.get("description") or "")[:500]})
    return entries[:params["count"]]


async def search(args):
    params = search_params(args)
    try:
        token = BRAVE_KEY.read_text(encoding="utf-8-sig").strip()
    except (OSError, UnicodeError):
        token = ""
    reason = "key_unavailable"
    if token and re.fullmatch(r"[!-~]{1,1024}", token):
        try:
            entries = await brave_search(params, token)
            return {"provider": "Brave API", "candidates": entries}
        except (aiohttp.ClientError, OSError, TimeoutError, ValueError, RecursionError):
            reason = "brave_unavailable"
    query, count = params["q"], params["count"]
    url = URL("https://www.bing.com/search").with_query(q=query, format="rss")
    _, _, raw = await download(url)
    if "<!ENTITY" in raw.upper():
        raise ValueError("invalid_search_response")
    try:
        root = ElementTree.fromstring(raw)
    except ElementTree.ParseError as exc:
        raise ValueError("invalid_search_response") from exc
    entries = []
    for item in root.findall("./channel/item"):
        try:
            link = public_url(item.findtext("link") or "")
        except ValueError:
            continue
        entries.append({"title": (item.findtext("title") or "")[:240], "url": str(link),
                        "snippet": (item.findtext("description") or "")[:500]})
    if root.find("./channel") is None:
        raise ValueError("invalid_search_response")
    return {"provider": "Bing RSS", "fallback_reason": reason, "candidates": entries[:count]}


async def research(name, args):
    if not isinstance(args, dict):
        raise ValueError("invalid_web_arguments")
    if name == SEARCH:
        return await search(args)
    if name != OPEN:
        raise ValueError("unknown_web_tool")
    target = public_url(argument(args, "url", 2048))
    url, mime, raw = await download(target)
    published = None
    title = target.host
    if mime in {"text/html", "application/xhtml+xml"}:
        doc = Document()
        doc.feed(raw)
        doc.close()
        title = " ".join(doc.title)[:300] or title
        text = " ".join(doc.text)
        published = doc.published
    elif mime in {"text/plain", "text/markdown", "application/json"}:
        text = raw
    else:
        raise ValueError("unsupported_document_type")
    text = " ".join(text.split())
    if not text:
        raise ValueError("empty_document")
    start = 0
    if "find" in args:
        needle = argument(args, "find", 160)
        pos = text.lower().find(needle.lower())
        if pos < 0:
            raise ValueError("passage_not_found")
        start = max(0, pos - 700)
    return {"url": url, "title": title, "published": published,
            "retrieved_at": datetime.now(timezone.utc).isoformat(), "text": text[start:start + TEXT_LIMIT],
            "truncated": start > 0 or len(text) > TEXT_LIMIT}
