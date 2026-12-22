"""General and Instant file delivery, original input and lifecycle."""
import base64
import io
import json
from types import SimpleNamespace
import zipfile

import pytest

from app import artifacts, chat_uploads, tool_io, tool_runtime
from app.attachments import Attachment
from app.sheets_mcp_client import SheetsMcpError
from test_gateway import KEY, OTHER, server, session
from test_upload_formats import document


async def path_for(client, instant):
    if instant:
        r = await client.post("/v1/sessions/instant",headers=KEY)
        return "/v1/sessions/"+r.json()["session_id"]
    return await session(client)


@pytest.mark.asyncio
@pytest.mark.parametrize("instant",[False,True])
async def test_binary_chat_and_explicit_cleanup(server,instant):
    path = await path_for(server,instant)
    sid = path.split("/")[-1]
    db = server.gateway.db
    doc = document()
    raw = base64.b64decode(doc.pop("data"))
    content = b"x"*140000
    items = [dict(doc,binary_size=len(raw)),dict(kind="text",name="a.txt",binary_size=len(content))]
    items += [dict(kind="text",name="a.txt",text="short") for _ in range(7)]
    items += [dict(kind="image",name="a.jpg",frames=["/9j//9k="])]
    meta = json.dumps(dict(message="test-download",attachments=items)).encode()+b"\n"
    blob = raw+content
    async def send(data,headers=KEY):
        async def chunks():
            yield meta[:21]
            yield meta[21:]+data[:8]
            yield data[8:]
        return await server.post(path+"/chat",content=chunks(),headers=headers|{
            "Content-Type":"application/vnd.marui.chat","Idempotency-Key":"chunk-id"})
    assert (await send(blob,{})).status_code==401
    assert (await send(blob,OTHER)).status_code==404
    assert (await send(blob[:-1])).status_code==422
    assert (await send(blob+b"!")).status_code==422
    r=await send(blob)
    assert r.is_success,r.text[:200]
    tid=r.json()["turn_id"]
    assert (await send(blob)).json()["turn_id"]==tid
    assert (await send(blob[:-1]+b"b")).status_code==409
    url=r.json()["message"]["attachments"][0]["url"]
    assert (await server.get(url,headers=KEY)).is_success
    assert (await server.get(url,headers=OTHER)).status_code==404
    job=dict(owner_id="first",session_id=sid,turn_id=tid,channel="instant" if instant else "general")
    cb=SimpleNamespace(turn=job)
    async def original(**args):
        part=await tool_io.operate(db.tool_runtime,job,cb,"gateway.file.input",dict(offset=0,**args))
        return base64.b64decode(part["content"])
    assert await original(name=doc["name"])==raw
    assert await original(name="a.txt",index=1)==content
    assert await original(name="a.txt",index=2)==b"short"
    for bad in (dict(name="a.txt"),dict(name="a.txt",index=0),dict(name="a.jpg"),dict(name="a.txt",index=-1)):
        with pytest.raises(SheetsMcpError):
            await original(**bad)
    if instant:
        close=await server.delete("/v1/sessions/instant/history",headers=KEY)
    else:
        close=await server.post(path+"/close",headers=KEY)
    assert close.is_success, close.text
    for table in ("reply_images","reply_views","reply_artifacts","chat_uploads"):
        assert not await db.one(f"SELECT 1 FROM {table} WHERE turn_id=?",(tid,))
    if not instant:
        value=json.loads((await db.one("SELECT input FROM turns WHERE turn_id=?",(tid,)))["input"])
        assert value==dict(message="test-download",attachments=[])
    assert (await server.get(url,headers=KEY)).status_code==404
    with pytest.raises(SheetsMcpError):
        await original(name=doc["name"])


@pytest.mark.asyncio
async def test_fifty_mib_recall_and_limits(server):
    path=await session(server)
    async def body():
        yield json.dumps({"message":"hi","attachments":[dict(kind="text",name="x.txt",binary_size=50<<20)]}).encode()+b"\n"
        piece=b"x"*(1<<20)
        for _ in range(50):
            yield piece
    r=await server.post(path+"/chat",headers=KEY|{"Content-Type":"application/vnd.marui.chat"},content=body())
    assert r.is_success,r.text[:160]
    db=server.gateway.db
    turn=dict(session_id=path.split("/")[-1],owner_id="first",turn_id=r.json()["turn_id"])
    value=await chat_uploads.read(db,turn,{"ref":turn["turn_id"]+"/upload/0","offset":(50<<20)-3})
    assert value["text"]=="xxx"
    eleven=[dict(kind="text",name="x.txt",text="a")]*11
    assert (await server.post(path+"/chat",headers=KEY,json=dict(message="x",attachments=eleven))).is_success
    five=[dict(kind="image",name="photo.jpg",frames=["/9j//9k="])]*5
    assert (await server.post(path+"/chat",headers=KEY,json=dict(message="x",attachments=five))).is_success
    with pytest.raises(chat_uploads.UploadError):
        chat_uploads.prepare([Attachment(**eleven[0])]*5,service=True)


@pytest.mark.asyncio
async def test_plan_final_bundle(server):
    path=await session(server)
    async def post():
        return (await server.post(path+"/chat",headers=KEY,json=dict(message="hi"))).json()["turn_id"]
    first,second,parent=await post(),await post(),await post()
    db=server.gateway.db
    async with db.tx():
        for src in (first,second):
            for i in range(3):
                await db.run("INSERT INTO reply_artifacts VALUES(?,?,?,?)",(src,i,f"a{i}.txt",src.encode()))
            await artifacts.copy_artifacts(db,src,parent,append=True,general_plan_step=True)
        await db.run("INSERT INTO reply_artifacts VALUES(?,6,'index.html',?)",(parent,b"html"))
        await db.run("INSERT INTO reply_views(turn_id,position,mime,width) VALUES(?,6,'text/html','medium')",(parent,))
        await artifacts.finalize_plan(db,parent)
        files=await db.all("SELECT name,data FROM reply_artifacts WHERE turn_id=? ORDER BY position",(parent,))
    assert [r["name"] for r in files]==["attachments.zip","index.html"]
    with zipfile.ZipFile(io.BytesIO(files[0]["data"])) as archive:
        assert len(archive.namelist())==6 and archive.read("a1 (2).txt")==second.encode()


def test_purpose_and_duplicates():
    items=[dict(name="a.txt",content=str(i),purpose="delivery" if i else "cache") for i in range(6)]
    card=dict(name="card.marui.json",content="{}",purpose="permanent")
    assert [name for name,_ in tool_runtime.attachments(dict(_attachments=items[:2]))]==["a.txt","a (2).txt"]
    files=tool_runtime.delivery(dict(_attachments=items+[card]))
    assert [(n,p) for n,_,p in files]==[("card.marui.json","permanent"),("attachments.zip","unknown")]
    assert artifacts.valid_name("a"*180) and not artifacts.valid_name("a"*181)
    assert not artifacts.valid_name("a"*161,chat=False)
    assert not artifacts.valid_name(".secret")
    assert len(artifacts.collect([("form.html",b"x")]+[(str(i),b"") for i in range(5)],{"form.html"}))==6


@pytest.mark.asyncio
@pytest.mark.parametrize("instant",[False,True])
async def test_preview_and_downloads(server,instant):
    path=await path_for(server,instant)
    async def send(mode):
        r=await server.post(path+"/chat",headers=KEY,json={"message":"test-bundle-"+mode})
        assert r.is_success,r.text[:160]
        return r.json()["message"]
    five=(await send("5"))["attachments"]
    assert len(five)==6 and five[0]["preview"]=="ui"
    view,archive=(await send("6"))["attachments"]
    assert view["preview"]=="ui" and archive["name"]=="attachments.zip"
    with zipfile.ZipFile(io.BytesIO((await server.get(archive["url"],headers=KEY)).content)) as z:
        assert len(z.namelist())==6 and "view.html" not in z.namelist()
    result=await send("duplicate")
    assert "첨부 실패" in result["content"]
    assert [item["name"] for item in result["attachments"]]==["a.txt","a (2).txt"]
    assert (await server.get(result["attachments"][1]["url"],headers=KEY)).content==b"b"


@pytest.mark.asyncio
async def test_result_bytes_and_recall(server):
    path=await session(server)
    async def post():
        return (await server.post(path+"/chat",headers=KEY,json=dict(message="hi"))).json()["turn_id"]
    tid=await post()
    db=server.gateway.db
    blob=b"z"*(11<<20)
    async with db.tx():
        await db.run("INSERT INTO reply_artifacts VALUES(?,0,'large.txt',?)",(tid,blob))
    url=path+"/turns/"+tid+"/artifacts/0"
    r=await server.get(url,headers=KEY)
    assert r.content==blob and int(r.headers["content-length"])==len(blob)
    assert (await server.get(url,headers=OTHER)).status_code==404
    turn=dict(session_id=path.split("/")[-1],owner_id="first",turn_id=await post())
    assert (await chat_uploads.read(db,turn,dict(ref=tid+"/0",offset=len(blob)-2)))["text"]=="zz"


@pytest.mark.asyncio
async def test_explorer_attachment_limit_is_scoped(server,tmp_path,monkeypatch):
    from test_runner_files import setup
    root,call,listing=await setup(server,tmp_path,monkeypatch)
    (root/"example.txt").write_bytes(b"1"*(17<<20))
    item=(await listing())["example.txt"]
    sid=(await session(server)).split("/")[-1]
    assert len(base64.b64decode((await call("read",item=item,session=sid))["content"]))==17<<20
    await call("read",409,item=item)
    await call("read",403,item=item,session="wrong")


@pytest.mark.asyncio
@pytest.mark.parametrize("instant", [False, True])
async def test_total_budget_and_opaque_files(server, instant):
    path = await path_for(server, instant)
    general = "/v1/settings/general"
    edit = general + "/attachment-limit"
    async def limit(headers):
        return (await server.get(general, headers=headers)).json()["attachment_limit_mib"]
    assert await limit(KEY) == 500
    for v in (0, 501, True, 1.5):
        assert (await server.put(edit, headers=KEY, json={"attachment_limit_mib":v})).status_code == 422
    assert (await server.put(edit, headers=KEY, json={"attachment_limit_mib":1})).is_success
    assert await limit(KEY) == 1 and await limit(OTHER) == 500
    frame = base64.b64decode("/9j//9k=")
    files = [dict(kind="image",name="a.jpg",source_size=100,frame_sizes=[len(frame)]) for i in range(6)]
    files += [dict(kind="file",name="raw.dat",binary_size=2) for i in range(6)]
    files += [dict(kind="file",name="README",binary_size=0)]
    files += [dict(kind="text",name="utf8.txt",text="테스트")]
    binary = frame*6 + b"\x00\xff"*6
    size = (1<<20) - 600 - 12 - len("테스트".encode())
    async def send(n):
        items = files + [dict(kind="file",name="x.unknown",binary_size=n)]
        content = json.dumps(dict(message="hi",attachments=items)).encode()+b"\n"+binary+b"a"*n
        return await server.post(path+"/chat",content=content,headers=KEY|{"Content-Type":"application/vnd.marui.chat"})
    r = await send(size+1)
    assert r.status_code==422 and r.json()["error"]["code"]=="chat_attachment_total"
    r = await send(size)
    assert r.is_success, r.text[:200]
    tid = r.json()["turn_id"]
    sid = path.split("/")[-1]
    db = server.gateway.db
    job = dict(owner_id="first", session_id=sid, turn_id=tid, channel="instant" if instant else "general")
    part = await tool_io.operate(db.tool_runtime,job,SimpleNamespace(turn=job),"gateway.file.input",
                                 dict(name="raw.dat",offset=0,index=6))
    assert base64.b64decode(part["content"])==b"\x00\xff"
    assert (await server.get(path+"/turns/"+tid+"/images/user/5",headers=KEY)).content==frame
    assert (await chat_uploads.read(db, job, {"ref":tid+"/upload/13"}))["text"]=="테스트"
    assert (await chat_uploads.read(db, job, {"ref":tid+"/upload/6"}))["error"]=="not_utf8_text"
    assert (await server.put(edit, headers=KEY, json={"attachment_limit_mib":500})).is_success
    r = await send(51<<20)
    assert r.is_success, r.text[:200]
    assert (await db.one("SELECT max(length(data)) AS size FROM chat_uploads WHERE turn_id=?", (r.json()["turn_id"],)))["size"] == 51<<20


@pytest.mark.asyncio
async def test_web_budget_and_unreadable_file(server):
    path = await session(server)
    browser = {"Origin":"https://test", "X-Chat-Client":"web"}
    assert (await server.post("https://test/v1/browser/login", headers=KEY | browser)).is_success
    url = "https://test/v1/settings/general"
    assert (await server.put(url+"/attachment-limit",headers=browser,json={"attachment_limit_mib":3})).is_success
    r = await server.put(url,headers=browser,json={"service_cache_enabled":False})
    assert r.json()["attachment_limit_mib"] == 3
    bad = dict(kind="document",name="bad.pdf",data=base64.b64encode(b"\0not a PDF").decode())
    r = await server.post("https://test"+path+"/chat", headers=browser,
                          json=dict(message="hi",attachments=[bad],keep_original=True))
    assert r.is_success
    saved = await server.gateway.db.one("SELECT data,kind FROM chat_uploads WHERE turn_id=?",(r.json()["turn_id"],))
    assert saved == dict(data=b"\0not a PDF",kind="file")
