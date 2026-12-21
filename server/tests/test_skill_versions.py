import time
import pytest
from app import tool_history,tool_optimization as opt,tool_development as dev,skill_history,interactive_view
from app.store import encoded
from test_gateway import server,KEY,session
from test_tool_development import ARGS
from test_scheduled_tools import manual_queue


@pytest.mark.asyncio
async def test_retention(server):
    db=server.gateway.db
    paths=[await session(server),await session(server)]
    baseline=(await db.one("SELECT count(*) n FROM tool_snapshots WHERE owner_id='first'"))["n"]
    sk=dev.make('first',ARGS).skill
    sid=sk['id']
    vs=[]
    async with db.tx():
        for i in range(1,13):
            sk['files'][0]['content']=ARGS['source']+f'\n# {i}'
            t=next(tool_history.scripts('first',[sk]))
            vs.append(t.version)
            await skill_history.record(db,'first',i,[sk],'repair',{sid:'tool'})
            await tool_history.record(db,'first',i,[sk],'repair')
            await db.run("INSERT INTO tool_checks VALUES('first',?,?,'ai','verified',NULL,0)",(t.tool_id,t.version))
        await db.run("UPDATE tool_activations SET changed_at=changed_at-60*86400 WHERE owner_id='first'")
        for i,p in enumerate(paths):
            turn='card'+str(i)
            await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES(?,?,'completed',1,?)",(turn,p.split('/')[-1],turn))
            raw=encoded({'actions':[{'id':'demo','label':'Do','tool_id':t.tool_id,'version':vs[0]}]}).encode()
            await db.run("INSERT INTO reply_artifacts VALUES(?,0,'demo.marui.json',?)",(turn,raw))
            await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES(?,0,?)",(turn,interactive_view.MIME))
    cat={'issues':[],'tools':[{'kind':'script','id':t.tool_id,'skill_id':sid,'version':vs[-1]}]}
    for i in range(3):
        if i:
            resp=await server.post(paths[i-1]+'/close',headers=KEY)
            assert resp.is_success,resp.text
        async with db.tx():
            stats=await opt.version_storage(db,"first",cat)
            assert stats["kept"]==baseline+(7 if i<2 else 6)
            n=await opt.prune_versions(db,'first',cat,time.time())
            left=sorted(vs.index(r['version'])+1 for r in await db.all('SELECT version FROM tool_snapshots WHERE tool_id=?',(t.tool_id,)))
            assert n==stats["candidates"] and len(await skill_history.history(db,"first",sid))==12
            assert left==([1] if i<2 else [])+list(range(7,13))


@pytest.mark.asyncio
async def test_bound_queue_card_stale_input_and_revocation(server,monkeypatch,manual_queue):
    from app import skill_files, skill_versions
    from app.sheets_mcp_client import SheetsMcpError
    from test_scheduled_tools import prepare
    path,_,spec=await prepare(server,monkeypatch)
    db=server.gateway.db
    sid=path.split("/")[-1]
    tid=spec["tool"]["tool_id"]
    old=spec["tool"]["version"]
    runtime=db.tool_runtime
    async with db.tx():
        await db.run("UPDATE clients SET general_tool_approval_mode='auto' WHERE owner_id='first'")
        await db.run("INSERT INTO turns(turn_id,session_id,status,created_at,request_id) VALUES('oldcard',?,'completed',1,'oldcard')",(sid,))
        raw=encoded(dict(actions=[dict(id='demo',label='Go',tool_id=tid,version=old,
                    inputs=[dict(id="n",label="Number",kind="integer")])])).encode()
        await db.run("INSERT INTO reply_artifacts VALUES('oldcard',0,'demo.marui.json',?)",(raw,))
        await db.run("INSERT INTO reply_views(turn_id,position,mime) VALUES('oldcard',0,?)",(interactive_view.MIME,))
    job=await runtime.enqueue("first",sid,tid,old,{"n":2},"request-original")
    cat=await skill_files.load(db,"first")
    cat["skills"][0]["files"][0]["content"]+="\n# changed"
    result=await server.put("/v1/skills",headers=KEY,json=cat)
    assert result.is_success,result.text
    current=tool_history.target("first",result.json(),tid)
    assert current.version!=old
    async def resolve(jid):
        row=await db.one("SELECT * FROM tool_jobs WHERE job_id=?",(jid,))
        prior=await runtime.check(row)
        assert prior.version==old and "# changed" not in prior.files["scripts/demo.py"]
    await resolve(job["job_id"])
    async def wait(jid,*a,**kw):
        await resolve(jid)
        return {"total":3}
    monkeypatch.setattr(runtime,"wait",wait)
    response=await server.post(path+"/turns/oldcard/artifacts/0/actions/demo",headers=KEY,
                        json=dict(inputs={"n":"3"},request_id="b"*36))
    assert response.is_success and response.json()=={"total":3},response.text
    with pytest.raises(SheetsMcpError,match="tool_version_changed"):
        await runtime.enqueue("first",sid,tid,old,{"n":2},"request-stale")
    await db.run("UPDATE tool_rules SET rules='{}' WHERE owner_id='first'")
    with pytest.raises(SheetsMcpError):
        await resolve(job["job_id"])
    with pytest.raises(SheetsMcpError):
        await skill_versions.bound(db,"second",sid,tid,old,"general")


@pytest.mark.asyncio
async def test_paused_and_pending_followups_have_independent_pins(server,monkeypatch,manual_queue):
    from app import skill_versions
    from test_scheduled_tools import prepare,create,due
    path,_,spec=await prepare(server,monkeypatch)
    db=server.gateway.db
    key=await create(server,path,dict(spec,repeat="daily"))
    run=await due(server,key)
    primary=spec["tool"]
    follow=dict(tool_id="skill."+"a"*64,version="b"*64,arguments={})
    primary["review"]=dict(goal="확인",steps=[follow])
    pin=(follow["tool_id"],follow["version"])
    async with db.tx():
        await db.run("UPDATE schedules SET status='paused',spec=? WHERE schedule_id=?",(encoded(spec),key))
        assert pin in await skill_versions.references(db,"first")
        assert pin not in await skill_versions.references(db,"second")
        await db.run("UPDATE scheduled_tool_runs SET spec=? WHERE id=?",(encoded(spec),run["id"]))
        await db.run("UPDATE schedules SET status='completed' WHERE schedule_id=?",(key,))
        assert pin in await skill_versions.references(db,"first")
        await db.run("UPDATE scheduled_tool_runs SET state='completed',delivery='sent' WHERE id=?",(run["id"],))
        assert pin not in await skill_versions.references(db,"first")
