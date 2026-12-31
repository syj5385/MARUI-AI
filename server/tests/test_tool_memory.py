import asyncio
import json
import pytest
from app import tool_memory, document_files, tool_capabilities
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server, session, KEY, OTHER
from test_tool_execution import demo

URL = "/v1/admin/keys/first/memory-grants"
PATH = "knowledge/운동기록.md"
BODY = '---\ndescription: "Exercise diary"\n---\n# Training\n'
OPS = list(tool_capabilities.MEMORY)


async def install(client, create=False):
    sid = (await session(client)).split("/")[-1]
    skill = demo()
    skill["files"][1]["content"] = """def run(args, operation):
    args = args['arguments']
    saved = operation('gateway.memory.append', path='knowledge/운동기록.md', content=str(args['n'])+' steps\\n')
    return {'total': args['n'], 'saved': saved['status']}
"""
    if create:
        skill["files"][1]["content"] = """def run(args, operation):
    n = args["arguments"]["n"]
    saved = operation("gateway.memory.create", path=f"meetings/2026/{n}.md", content=f"# Meeting {n}")
    return {"total":n, "saved":saved["status"]}
"""
    manifest = json.loads(skill["files"][0]["content"])
    manifest["echo"]["operations"] = OPS
    manifest["echo"]["mocks"] = {"gateway.memory.append":{"status":"updated"}}
    if create:
        manifest["echo"]["operations"] = ["gateway.memory.create"]
        manifest["echo"]["mocks"] = {"gateway.memory.create":{"status":"created"}}
    skill["files"][0]["content"] = json.dumps(manifest)
    response = await client.put("/v1/skills", headers=KEY, json={"revision":0,"skills":[skill]})
    assert response.is_success, response.text
    tool, = (await client.get(URL, headers=KEY)).json()["tools"]
    grant = dict(tool_id=tool["tool_id"], version=tool["version"], operations=[op for op in OPS if op != "gateway.memory.mkdir"], path=PATH)
    return grant, dict(owner_id="first", session_id=sid, channel="general", request_id="initial",
                       tool_id=tool["tool_id"], version=tool["version"])


@pytest.mark.asyncio
async def test_memory_card(server):
    grant, job = await install(server)
    db = server.gateway.db

    async def call(name, args, **edits):
        return await tool_memory.apply(db, job | edits, "gateway.memory."+name, args)

    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await call("list", {})
    assert (await server.put(URL, headers=OTHER, json=dict(revision=0, grants=[grant]))).status_code == 403
    for path in ["AGENTS.md", "knowledge/../other.md", "knowledge/AGENTS.md", "instructions/x.md"]:
        assert (await server.put(URL, headers=KEY, json=dict(revision=0, grants=[grant | dict(path=path)]))).status_code == 422
    save = dict(revision=0, grants=[grant])
    assert (await server.put(URL, headers=KEY, json=save)).is_success
    assert (await server.put(URL, headers=KEY, json=save)).status_code == 409
    assert await call("list", {}) == {"items":[]}
    target = dict(path=PATH)
    with pytest.raises(SheetsMcpError, match="invalid_document_metadata"):
        await call("create", target | dict(content="no header"))
    created = await call("create", target | dict(content=BODY))
    assert created["status"] == "created"
    assert (await call("list", {}))["items"] == [dict(path=PATH, revision=created["revision"])]
    with pytest.raises(SheetsMcpError, match="document_exists"):
        await call("create", target | dict(content=BODY), request_id="other")
    append = target | dict(content="- Walk\n")
    results = await asyncio.gather(*(call("append", append, request_id=f"card:abc:{i}") for i in range(2)))
    assert sum(bool(r.get("replayed")) for r in results) == 1
    read = await call("read", target)
    assert read["content"] == BODY + "- Walk\n"
    with pytest.raises(SheetsMcpError, match="memory_already_submitted"):
        await call("append", target | dict(content="changed"), request_id="card:abc:3")
    with pytest.raises(SheetsMcpError, match="memory_version_conflict"):
        await call("update", target | dict(content=BODY, expected_revision=created["revision"]), request_id="edit")
    await call("update", target | dict(content=BODY, expected_revision=read["revision"]), request_id="edit")
    assert document_files.read(db.general_context.scope("first"), PATH) == BODY
    assert len(await db.all("SELECT * FROM markdown_versions WHERE path=?", (PATH,))) == 3
    for edits in [dict(version="changed"), dict(channel="service"), dict(owner_id="second"),
                  dict(request_id="scheduled:demo"), dict(session_id="other")]:
        with pytest.raises(SheetsMcpError, match="memory_access_denied"):
            await call("read", target, **edits)
    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await call("read", dict(path="knowledge/other.md"))
    assert (await server.put(URL, headers=KEY, json=dict(revision=1, grants=[grant | dict(operations=["gateway.memory.read"])]))).is_success
    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await call("append", append, request_id="next")


@pytest.fixture
def worker(monkeypatch):
    from ledger_runner import ledger_controller
    ledger_controller(monkeypatch)


@pytest.mark.asyncio
@pytest.mark.parametrize("create", [False, True])
async def test_completion_button(worker, server, create):
    from app import interactive_view
    from test_tool_execution import save, LIB
    grant, job = await install(server, create)
    db = server.gateway.db
    sid = job["session_id"]
    if create:
        grant.update(path="meetings/", operations=["gateway.memory.create"])
    else:
        grant["operations"] = ["gateway.memory.append"]
    assert (await server.put(URL, headers=KEY, json=dict(revision=0, grants=[grant]))).is_success
    config = (await server.get(LIB, headers=KEY)).json()["configuration"]
    assert (await save(server, config, {grant["tool_id"]:{"links":["general"]}})).is_success
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
        await tool_memory.document_ops.apply(db, "first", [dict(action="create", path=PATH, content=BODY)], "settings", "fixture")
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('card1',?,'completed',1,'card1')",(sid,))
        raw = json.dumps(dict(actions=[dict(id="save", label="완료", tool_id=grant["tool_id"],
            version=grant["version"], inputs=[dict(id="n",label="Steps",kind="integer")])])).encode()
        await db.run("INSERT INTO reply_artifacts VALUES('card1',0,'demo.marui.json',?)",(raw,))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('card1',0,?)",(interactive_view.MIME,))
    for marker in ("a", "b"):
        response = await server.post(f"/v1/sessions/{sid}/turns/card1/artifacts/0/actions/save",
            headers=KEY, json=dict(inputs={"n":"3"}, request_id=marker*36))
        assert response.is_success and response.json().get("saved") == ("created" if create else "updated"), response.text
    if create:
        assert document_files.read(db.general_context.scope("first"), "meetings/2026/3.md") == "# Meeting 3"
    else:
        assert document_files.read(db.general_context.scope("first"), PATH) == BODY + "3 steps\n"


@pytest.mark.asyncio
async def test_folder_grant_and_delete(server):
    base, job = await install(server)
    db = server.gateway.db
    root = db.general_context.scope("first")
    path = "meetings/2026/12/31.md"
    grant = base | dict(path="meetings/", operations=[op for op in OPS if op != "gateway.memory.delete"])

    async def save(revision, grant):
        return await server.put(URL, headers=KEY, json=dict(revision=revision, grants=[grant]))

    async def call(op, request_id, **args):
        return await tool_memory.apply(db, job | dict(request_id=request_id), "gateway.memory."+op, args)

    for folder in ["/", "../", "workspace/", "instructions/", "Preferences/", "memory/", "skills/", ".hidden/"]:
        assert (await save(0, grant | dict(path=folder))).status_code == 422
    assert (await save(0, grant)).is_success
    assert (await call("mkdir", "a", path="meetings/empty"))["status"] == "created"
    assert (await call("mkdir", "a", path="meetings/empty/"))["status"] == "unchanged"
    assert not list((root/"meetings/empty").iterdir())
    for bad in ["meetings-private/a.md", "meetings/../other/a.md", "meetings/AGENTS.md",
                "meetings/.config/a.md", "meetings//a.md", "meetings/System.md"]:
        with pytest.raises(SheetsMcpError):
            await call("create", "bad", path=bad, content="example")
    (root/"meetings/link").symlink_to(root)
    with pytest.raises(SheetsMcpError):
        await call("create", "bad", path="meetings/link/a.md", content="example")
    one = await call("create", "b", path=path, content="# Minutes")
    await call("create", "c", path="meetings/2027/01.md", content="# Next")
    assert (root/path).read_text() == "# Minutes"
    assert (await call("read", "d", path=path))["content"] == "# Minutes"
    names = [i["path"] for i in (await call("list", "e", path="meetings/"))["items"]]
    assert path in names and "meetings/empty/" in names and "meetings/link/" not in names
    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await call("delete", "f", path=path, expected_revision=one["revision"])
    assert (await save(1, grant | dict(operations=OPS))).is_success
    two = await call("append", "g", path=path, content=" updated")
    with pytest.raises(SheetsMcpError, match="memory_version_conflict"):
        await call("delete", "h", path=path, expected_revision=one["revision"])
    with pytest.raises(SheetsMcpError):
        await call("delete", "h", path=path)
    deleted = await call("delete", "card:delete:1", path=path, expected_revision=two["revision"])
    assert deleted["status"] == "deleted" and not (root/path).exists()
    assert (await db.one("SELECT original FROM markdown_versions WHERE path=? ORDER BY id DESC", (path,)))["original"] == "# Minutes updated"
    await call("create", "recreate", path=path, content="Another")
    assert (await call("delete", "card:delete:2", path=path, expected_revision=two["revision"]))["replayed"]
    assert (root/path).read_text() == "Another"


@pytest.mark.asyncio
async def test_chat_folder(server):
    from test_memory_edit import editor
    call, _, root = await editor(server, "meetings 폴더에 회의록을 만들어 줘.")
    assert (await call("mkdir", "meetings/empty/"))["status"] == "created"
    assert (root/"meetings/empty").is_dir()
    assert {"path":"meetings/empty/", "kind":"folder"} in (await call("list"))["files"]
    assert "meetings/empty/" in (await server.get("/v1/settings/memory/documents", headers=KEY)).json()["paths"]
    assert "error" in await call("mkdir", "../outside")
    assert (await call("create", "meetings/notes.md", content="Minutes"))["status"] == "updated"
    doc = await call("read", "meetings/notes.md")
    assert (await call("delete", "meetings/notes.md", expected_revision=doc["revision"]))["status"] == "updated"
