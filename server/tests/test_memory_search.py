import json
import pytest

from app import topic_search
from app.general_context import GeneralContextStore
from test_document_metadata import create_owner
from test_gateway import server, KEY, OTHER
from test_memory_edit import editor

BASE = "/v1/settings/memory"
FILE = "회의록/2026/notes.md"


async def switch(server, auth, path, enabled):
    response = await server.put(BASE+"/search-folders", headers=auth, json=dict(path=path, enabled=enabled))
    assert response.is_success, response.text
    return {r["path"]: r for r in response.json()["search_folders"]}


@pytest.mark.asyncio
async def test_nested_exclusion(server):
    call, _, root = await editor(server)
    ctx = server.gateway.db.general_context
    for owner in ["first", "second"]:
        ctx.ensure_documents(owner)
        ctx.write_markdown(owner, FILE, "# Meeting\nAgenda")
    ctx.write_markdown("first", "회의록별/notes.md", "# Another")
    assert (await call("mkdir", "drafts"))["status"] == "created"
    info = (await server.get(BASE+"/documents", headers=KEY)).json()
    assert {f["path"] for f in info["search_folders"]} >= {"회의록/", "회의록/2026/", "drafts/"}
    assert all(f["enabled"] for f in info["search_folders"])
    assert any(e["file"] == FILE for e in ctx.subject_index("first"))
    assert (await call("read_many", paths=[FILE]))["files"][0]["content"].endswith("Agenda")
    await switch(server, KEY, "회의록/2026/", False)
    folders = await switch(server, KEY, "회의록/", False)
    assert folders["회의록/2026/"]["inherited"]
    assert not folders["회의록별/"]["inherited"]
    ctx.write_markdown("first", "회의록/2027/new.md", "# Agenda")
    assert not (await call("search", query="Agenda"))["files"]
    assert all(not f["path"].startswith("회의록/") for f in (await call("list"))["files"])
    assert "Agenda" in (await call("read", FILE))["content"]
    assert FILE in (await server.get(BASE+"/documents", headers=KEY)).json()["paths"]
    assert any(e["file"] == FILE for e in ctx.subject_index("second"))
    assert not any(e["file"] == FILE for e in GeneralContextStore(ctx.root.parent).subject_index("first"))
    assert (await server.put(BASE+"/search-folders", headers=OTHER, json={"path":"drafts/","enabled":False})).status_code == 422
    for path in ("../", "memory/", "/", "AGENTS.md", FILE, "workspace/"):
        assert (await server.put(BASE+"/search-folders", headers=KEY, json=dict(path=path, enabled=False))).status_code == 422
    folders = await switch(server, KEY, "회의록/", True)
    assert not folders["회의록/2026/"]["enabled"] and not folders["회의록/2026/"]["inherited"]
    assert folders["회의록/2027/"]["enabled"]
    await switch(server, KEY, "회의록/2026/", True)
    assert len((await call("search", query="Agenda"))["files"]) == 2


@pytest.mark.asyncio
async def test_new_key_candidates_and_stale_selection(server, monkeypatch):
    db, owner, auth = await create_owner(server)
    ctx = db.general_context
    ctx.write_markdown(owner, FILE, "# Agenda\nconfidential_marker")
    ctx.write_markdown(owner, "memory/2026-01-01.md", "# Journal")
    entries = ctx.subject_index(owner)
    assert {"file":FILE, "metadata":{"description":"Agenda"}} in entries
    assert "confidential_marker" not in str(entries) and "Journal" not in str(entries)
    turn = dict(owner_id=owner, input=json.dumps("agenda"), selected_topics=[FILE], _topic_candidates=entries)
    assert FILE in (await server.gateway.general_context_for_turn(turn,use_tools=True))[3]["outlines"]
    await switch(server, auth, "회의록/", False)
    assert (await server.gateway.general_context_for_turn(turn,use_tools=True))[3] is None
    assert FILE not in str(turn["document_context"])
    assert FILE not in str(ctx.selection_catalog(owner))
    assert not ctx.lookup(owner, [FILE])["files"]
    for i in range(38):
        ctx.write_markdown(owner, f"projects/{i}.md", "# Example")
    monkeypatch.setattr(topic_search, "embed", lambda texts: [bytes(4)]*len(texts))
    await switch(server, auth, "회의록/", True)
    assert FILE in [e["file"] for e in ctx.subject_index(owner, query="confidential_marker")]
    await switch(server, auth, "회의록/", False)
    assert FILE not in [e["file"] for e in ctx.subject_index(owner, query="confidential_marker")]


@pytest.mark.asyncio
async def test_legacy_large_custom_catalog(server, monkeypatch):
    ctx = server.gateway.db.general_context
    ctx.ensure_documents("first")
    for i in range(40):
        ctx.write_markdown("first", f"aaa/{i}.md", "# Routine")
    ctx.write_markdown("first", FILE, "# Event\nitemXY9876")
    monkeypatch.setattr(topic_search, "embed", lambda texts: [bytes(4)]*len(texts))
    assert FILE in [r["file"] for r in ctx.selection_catalog("first", query="itemXY9876")]
    await switch(server, KEY, "회의록/", False)
    assert FILE not in [r["file"] for r in ctx.selection_catalog("first", query="itemXY9876")]
