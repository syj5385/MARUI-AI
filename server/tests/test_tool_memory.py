import asyncio
import json
import pytest
from app import tool_memory, document_files, tool_capabilities
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import server, session, KEY
from test_tool_execution import demo

URL = "/v1/admin/keys/first/memory-grants"
PATH = "knowledge/운동기록.md"
BODY = '---\ndescription: "Exercise diary"\n---\n# Training\n'
OPS = list(tool_capabilities.MEMORY)


async def installed(db):
    from app import skill_files, tool_history
    script, = tool_history.scripts("first", (await skill_files.load(db, "first"))["skills"])
    return dict(tool_id=script.tool_id, version=script.version)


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
    return dict(owner_id="first", session_id=sid, channel="general", request_id="initial",
                **await installed(client.gateway.db))


@pytest.mark.asyncio
async def test_memory_card(server):
    job = await install(server)
    db = server.gateway.db

    async def call(name, args, **edits):
        return await tool_memory.apply(db, job | edits, "gateway.memory."+name, args)

    assert (await server.get(URL, headers=KEY)).status_code == 404
    for path in ["AGENTS.md", "knowledge/../other.md", "knowledge/AGENTS.md", "instructions/x.md"]:
        with pytest.raises(SheetsMcpError):
            await call("read", dict(path=path))
    assert not any(i.get("revision") for i in (await call("list", {}))["items"])
    target = dict(path=PATH)
    with pytest.raises(SheetsMcpError, match="invalid_document_metadata"):
        await call("create", target | dict(content="no header"))
    created = await call("create", target | dict(content=BODY))
    assert created["status"] == "created"
    assert dict(path=PATH, revision=created["revision"]) in (await call("list", {}))["items"]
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
                  dict(request_id="scheduled:demo"), dict(request_id="phone:demo"), dict(session_id="other")]:
        with pytest.raises(SheetsMcpError, match="memory_access_denied"):
            await call("read", target, **edits)


@pytest.fixture
def worker(monkeypatch):
    from ledger_runner import ledger_controller
    ledger_controller(monkeypatch)


@pytest.mark.asyncio
@pytest.mark.parametrize("create", [False, True])
async def test_completion_button(worker, server, create):
    from app import interactive_view
    from test_tool_execution import save, LIB
    job = await install(server, create)
    db = server.gateway.db
    sid = job["session_id"]
    config = (await server.get(LIB, headers=KEY)).json()["configuration"]
    assert (await save(server, config, {job["tool_id"]:{"links":["general"]}})).is_success
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
        await tool_memory.document_ops.apply(db, "first", [dict(action="create", path=PATH, content=BODY)], "settings", "fixture")
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('card1',?,'completed',1,'card1')",(sid,))
        raw = json.dumps(dict(actions=[dict(id="save", label="완료", tool_id=job["tool_id"],
            version=job["version"], inputs=[dict(id="n",label="Steps",kind="integer")])])).encode()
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
async def test_folder_and_delete(server):
    job = await install(server)
    db = server.gateway.db
    root = db.general_context.scope("first")
    path = "meetings/2026/12/31.md"
    async def call(op, request_id, **args):
        return await tool_memory.apply(db, job | dict(request_id=request_id), "gateway.memory."+op, args)

    for folder in ["/", "../", "workspace/", "instructions/", "Preferences/", "memory/", "skills/", ".hidden/"]:
        with pytest.raises(SheetsMcpError):
            await call("mkdir", "bad", path=folder)
    assert (await call("mkdir", "a", path="meetings/empty"))["status"] == "created"
    assert (await call("mkdir", "a", path="meetings/empty/"))["status"] == "unchanged"
    assert not list((root/"meetings/empty").iterdir())
    for bad in ["meetings/../other/a.md", "meetings/AGENTS.md",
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


@pytest.mark.asyncio
async def test_edited_skill(server):
    job = await install(server)
    db = server.gateway.db
    from app import skill_files
    async with db.tx():
        data = await skill_files.load(db, "first")
        data["skills"][0]["files"][-1]["content"] += "\n# New version"
        await skill_files.save(db, "first", data["revision"] + 1, data["skills"])
    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await tool_memory.apply(db, job, "gateway.memory.list", {})
    job.update(await installed(db))
    assert "items" in await tool_memory.apply(db, job, "gateway.memory.list", {})


@pytest.mark.asyncio
async def test_card_update_and_delete(worker, server):
    from app import interactive_view
    from test_tool_execution import save, LIB
    sid = (await session(server)).split("/")[-1]
    db = server.gateway.db
    skill = demo()
    entry = json.loads(skill["files"][0]["content"])["echo"]
    entry["operations"] = ["gateway.memory."+action for action in ["read","update","delete"]]
    entry["mocks"] = {"gateway.memory.read":{"revision":"sample"}, "gateway.memory.update":{"status":"updated"},
                      "gateway.memory.delete":{"status":"deleted"}}
    skill["files"][0]["content"] = json.dumps(dict(echo=entry))
    skill["files"][1]["content"] = """def run(args, operation):
    n = args['arguments']['n']
    path = 'meetings/test.md'
    old = operation('gateway.memory.read', path=path)
    if n in (7,8):
        saved = operation('gateway.memory.delete',path=path,expected_revision=old['revision'])
    else:
        saved = operation('gateway.memory.update',path=path,expected_revision=old['revision'],content=str(n))
    return {'total':n, 'status':saved['status']}
"""
    assert (await server.put("/v1/skills",headers=KEY,json=dict(revision=0,skills=[skill]))).is_success
    tool = await installed(db)
    config = (await server.get(LIB,headers=KEY)).json()["configuration"]
    assert (await save(server,config,{tool["tool_id"]:{"links":["general"]}})).is_success
    path = "meetings/test.md"
    root = db.general_context.scope("first")
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
        await tool_memory.document_ops.apply(db,"first",[dict(action="create",path=path,content="0")],"settings","fixture")
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('approval',?,'completed',1,'approval')",(sid,))
        actions=[dict(id="save"+str(n),label="완료",tool_id=tool["tool_id"],version=tool["version"],
                      inputs=[dict(id="n",label="Number",kind="integer")]) for n in range(1,9)]
        await db.run("INSERT INTO reply_artifacts VALUES('approval',0,'demo.marui.json',?)",(json.dumps(dict(actions=actions)).encode(),))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('approval',0,?)",(interactive_view.MIME,))
    base = "/v1/sessions/"+sid
    async def submit(n):
        r = await server.post(base+"/turns/approval/artifacts/0/actions/save"+str(n),headers=KEY,
                              json=dict(inputs={"n":str(n)},request_id=str(n)*36))
        assert r.is_success, r.text
        return r.json()

    assert (await submit(1))["status"] == "updated"
    assert (root/path).read_text() == "1"
    assert (await submit(7))["status"] == "deleted"
    assert not (root/path).exists()
