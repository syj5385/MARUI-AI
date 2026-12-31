import json
import pytest
from test_gateway import KEY, OTHER, session, server

pytestmark = pytest.mark.asyncio


async def add(db,path,start,count,parent=None,status="completed"):
    async with db.tx():
        for i in range(start,start+count):
            await db.run("""INSERT INTO turns(turn_id,session_id,status,request_id,input,output,created_at,intent_parent)
                VALUES(?,?,?,?,?,?,?,?)""",(f"turn_{i:032x}",path.split("/")[-1],status,str(i),
                json.dumps(str(i)),str(i),i,f"turn_{parent:032x}" if parent is not None else None))


async def read(client,path,cursor=None,mode="turns"):
    params={"include_incomplete":"true","limit":30,"recent":mode}
    if cursor: params["cursor"]=cursor
    res=await client.get(path+"/history",headers=KEY,params=params)
    assert res.status_code==200,res.text
    body=res.json()
    return [int(t["input"]["content"]) for t in body["data"]],body["next_cursor"]


async def test_recent_history_stable_pages_and_scope(server):
    db=server.gateway.db
    path=await session(server)
    await add(db,path,1,65)
    first,cursor=await read(server,path)
    assert first==list(range(36,66))
    await add(db,path,66,2)
    other=await session(server)
    args={"recent":"turns","cursor":cursor,"include_incomplete":"true"}
    assert (await server.get(other+"/history",headers=KEY,params=args)).status_code==400
    assert (await server.get(path+"/history",headers=OTHER,params=args)).status_code in (403,404)
    assert (await server.get(path+"/history",headers=KEY,params=dict(args,cursor="bad"))).status_code==400
    second,older=await read(server,path,cursor)
    assert second==list(range(6,36))
    assert await read(server,path,older)==([1,2,3,4,5],None)
    old=(await server.get(path+"/history?limit=30",headers=KEY)).json()
    assert old["next_offset"]==30 and old["data"][0]["input"]["content"]=="1"


async def test_topics_keep_whole_long_threads_and_pending_roots(server):
    db=server.gateway.db
    path=await session(server,chat_style="intent")
    await add(db,path,1,64)
    await add(db,path,65,110,parent=1)
    await add(db,path,175,1,parent=2,status="running")
    first,cursor=await read(server,path,mode="topics")
    assert first==[*range(37,65),1,*range(65,175),2]
    await add(db,path,176,1,parent=3)
    second,cursor=await read(server,path,cursor,"topics")
    assert second==list(range(7,37))
    assert await read(server,path,cursor,"topics")==([3,4,5,6],None)


async def test_history_filters_and_empty(server):
    db=server.gateway.db
    path=await session(server)
    assert await read(server,path)==([],None)
    await add(db,path,1,32)
    await add(db,path,33,1,status="failed")
    async with db.tx():
        await db.run("UPDATE turns SET archived=1 WHERE request_id='1'")
        await db.run("UPDATE turns SET superseded_by_turn_id=? WHERE request_id='2'",(f"turn_{4:032x}",))
    first,cursor=await read(server,path)
    assert first==list(range(4,34))
    assert await read(server,path,cursor)==([3],None)


async def test_secure_continuations_and_context_are_preserved(server):
    path=await session(server,chat_style="intent")
    sid=path.split("/")[-1]
    db=server.gateway.db
    await add(db,path,1,34)
    async with db.tx():
        await db.run("UPDATE sessions SET context_start=10 WHERE session_id=?",(sid,))
        for source in (1,33):
            child=33 if source==1 else 34
            await db.run("INSERT INTO vault_cards VALUES(?,?,?,?,?,?,?,?,1)",
                         (str(source),"first",sid,f"turn_{source:032x}","tool","v","target","r"))
            await db.run("INSERT INTO vault_resumes VALUES(?,?,?,?)",
                         (str(source),f"turn_{child:032x}","r","i"))
    url=path+"/history?recent=topics&limit=30"
    data=(await server.get(url,headers=KEY)).json()
    assert len(data["data"])==32
    root,first,second=data["data"][-3:]
    assert root["input"]["content"]=="1"
    assert first["intent_parent"]==second["intent_parent"]==root["turn_id"]
    assert first["input"] is None and second["input"] is None
    older=(await server.get(url+"&cursor="+data["next_cursor"],headers=KEY)).json()
    assert [t["input"]["content"] for t in older["data"]]==["2","3"]
    assert (await db.one("SELECT context_start FROM sessions WHERE session_id=?",(sid,)))["context_start"]==10
    assert (await db.one("SELECT count(*) n FROM turns WHERE session_id=?",(sid,)))["n"]==34
