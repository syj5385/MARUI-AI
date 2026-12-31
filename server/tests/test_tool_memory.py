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


async def allow_once(runtime, job, review):
    return "이번만 허용"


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
async def test_memory_card(server, monkeypatch):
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
    with pytest.raises(SheetsMcpError, match="memory_approval_required"):
        await call("update", target | dict(content=BODY, expected_revision=read["revision"]), request_id="edit")
    monkeypatch.setattr(tool_memory.memory_policy, "ask", allow_once)
    await call("update", target | dict(content=BODY, expected_revision=read["revision"]), request_id="edit")
    assert document_files.read(db.general_context.scope("first"), PATH) == BODY
    assert len(await db.all("SELECT * FROM markdown_versions WHERE path=?", (PATH,))) == 3
    for edits in [dict(version="changed"), dict(channel="service"), dict(owner_id="second"),
                  dict(request_id="scheduled:demo"), dict(request_id="phone:demo"), dict(session_id="other")]:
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
async def test_folder_grant_and_delete(server, monkeypatch):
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
    monkeypatch.setattr(tool_memory.memory_policy, "ask", allow_once)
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


async def trust(server, *, trusted=True, update=False):
    state = (await server.get(URL, headers=KEY)).json()
    skill, = state["skills"]
    body = dict(revision=state["revision"], grants=state["grants"],
                policy=dict(skill_id=skill["skill_id"], stamp=skill["stamp"], trusted=trusted, update=update))
    assert (await server.put(URL, headers=OTHER, json=body)).status_code == 403
    response = await server.put(URL, headers=KEY, json=body)
    assert response.is_success, response.text
    return response.json()["skills"][0]


@pytest.mark.asyncio
async def test_skill_trust_and_reset(server, monkeypatch):
    from app import skill_files
    _, job = await install(server)
    db = server.gateway.db
    await trust(server)
    async def call(action, marker, **kwargs):
        return await tool_memory.apply(db, job | dict(request_id=marker), "gateway.memory."+action, kwargs)
    assert await call("list", "a", path="meetings/") == {"items":[]}
    await call("mkdir", "b", path="meetings/empty/")
    path = "meetings/new.md"
    await call("create", "c", path=path, content="one")
    await call("append", "d", path=path, content=" two")
    doc = await call("read", "e", path=path)
    assert doc["content"] == "one two"
    assert any(item["path"] == path for item in (await call("list","list"))["items"])
    for bad in ["AGENTS.md", "instructions/a.md", "workspace/x.md", "memory/day.md", "meetings/../secret.md"]:
        with pytest.raises(SheetsMcpError):
            await call("create", "bad", path=bad, content="bad")
    with pytest.raises(SheetsMcpError, match="memory_approval_required"):
        await call("update", "f", path=path, expected_revision=doc["revision"], content="changed")
    await trust(server, update=True)
    changed = await call("update", "f", path=path, expected_revision=doc["revision"], content="changed")
    with pytest.raises(SheetsMcpError, match="memory_approval_required"):
        await call("delete", "g", path=path, expected_revision=changed["revision"])
    async with db.tx():
        data = await skill_files.load(db, "first")
        original = data["skills"][0]["content"]
        for index, text in enumerate(["new instructions", original], 1):
            data["skills"][0]["content"] = text
            await skill_files.save(db, "first", data["revision"]+index, data["skills"])
    policy = (await server.get(URL,headers=KEY)).json()["skills"][0]
    assert policy["review"] and not policy["trusted"] and not policy["update"]
    with pytest.raises(SheetsMcpError, match="memory_approval_required"):
        await call("list", "recheck")
    await trust(server, trusted=False)
    with pytest.raises(SheetsMcpError, match="memory_access_denied"):
        await call("read", "revoked", path=path)


@pytest.mark.asyncio
async def test_card_consent(worker, server):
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
    await trust(server)
    tool, = (await server.get(URL,headers=KEY)).json()["tools"]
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

    async def answer(n, choice, reason):
        receipt = await submit(n)
        assert receipt.get("background"), receipt
        jobs = base+"/tool-jobs"
        job, = (await server.get(jobs+"?memory_only=true",headers=KEY)).json()["jobs"]
        assert job["job_id"] == receipt["job_id"]
        q = job["question"]
        assert q["kind"]=="memory_consent" and q["choices"]==["이번만 허용","항상 승인","취소"]
        assert path in q["question"] and reason in q["question"]
        url = jobs+"/"+job["job_id"]+"/answer"
        body = dict(id=q["id"],choice=choice)
        assert (await server.post(url,headers=OTHER,json=body)).status_code == 404
        assert (await server.post(url,headers=KEY,json=body)).is_success
        assert (await server.post(url,headers=KEY,json=body)).status_code in (404,409)
        async with asyncio.timeout(5):
            while True:
                task = await db.one("SELECT finished,error FROM tool_jobs WHERE job_id=?", (job["job_id"],))
                if task["finished"]:
                    return task["error"]
                await asyncio.sleep(.05)
    assert await answer(1,"취소","수정") == "memory_approval_denied"
    assert document_files.read(root,path)=="0"
    assert not await answer(2,"이번만 허용","수정")
    assert document_files.read(root,path)=="2"
    assert not await answer(3,"항상 승인","수정")
    assert (await submit(4))["status"] == "updated"
    assert document_files.read(root,path)=="4"
    assert not await answer(8,"항상 승인","삭제")
    assert document_files.read(root,path) is None
    skill, = (await server.get(URL,headers=KEY)).json()["skills"]
    assert skill["update"] and skill["delete"]
    async with db.tx():
        await tool_memory.document_ops.apply(db,"first",[dict(action="create",path=path,content="new")],"settings","fixture")
    assert (await submit(7))["status"] == "deleted"
    from app import skill_files
    async with db.tx():
        await tool_memory.document_ops.apply(db,"first",[dict(action="create",path=path,content="again")],"settings","fixture")
        catalog = await skill_files.load(db,"first")
        catalog["skills"][0]["content"] += " changed"
        await skill_files.save(db,"first",catalog["revision"]+1,catalog["skills"])
    result = await submit(5)
    assert result["background"]
    route = base + "/tool-jobs"
    async def decide(reason, choice):
        async with asyncio.timeout(5):
            while True:
                data = (await server.get(route+"?memory_only=true",headers=KEY)).json()
                if data["jobs"] and reason in data["jobs"][0]["question"]["question"]:
                    question = data["jobs"][0]["question"]
                    break
                await asyncio.sleep(.05)
        response = await server.post(route+"/"+result["job_id"]+"/answer",headers=KEY,
                                     json=dict(id=question["id"],choice=choice))
        assert response.is_success, response.text
    await decide("스킬 변경 후","항상 승인")
    await decide("기억문서 수정 승인","이번만 허용")
    async with asyncio.timeout(5):
        while document_files.read(root,path)!="5":
            await asyncio.sleep(.05)
    policy, = (await server.get(URL,headers=KEY)).json()["skills"]
    assert policy["trusted"] and not policy["update"] and not policy["delete"]
    # A decision issued against old settings must not re-enable access after revocation.
    result = await submit(6)
    assert result["background"]
    await trust(server, trusted=False)
    await decide("기억문서 수정 승인","항상 승인")
    async with asyncio.timeout(5):
        while True:
            task = await db.one("SELECT finished,error FROM tool_jobs WHERE job_id=?", (result["job_id"],))
            if task["finished"]:
                assert task["error"] == "approval_changed"
                break
            await asyncio.sleep(.05)
    assert document_files.read(root,path)=="5"
