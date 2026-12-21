import pytest,asyncio,json
import test_gateway
from test_gateway import server,session,KEY,OTHER

@pytest.mark.asyncio
async def test_plan_commit_no_replay_and_shared(server,monkeypatch,tmp_path):
    backend=tmp_path/'fake.py'
    # intercept running backend before first session allocation
    original=test_gateway.FAKE.read_text()
    injection='''        if text=="plan-durable":
            send(id=rid,result=result)
            plan=json.dumps({"execution_plan":plan_turns.pop(thread),"deliverables":["보고"],"preview":"{{step:1}}",
                    "tasks":[{"service_id":"general","intent":"answer","source":text,"request":"write a short greeting","approach":"보고합니다.","after":[]}]})
            write_md(thread,turn,dict(scope="shared",path="AGENTS.md",append="\\n공통 지침 확인"),reply=plan)
            continue
'''
    backend.write_text(original.replace('        if text.startswith("fixture-document "):',injection+'        if text.startswith("fixture-document "):'))
    gw=server.gateway
    gw.codex.command[-1]=str(backend)
    first=await session(server)
    second=await session(server,instructions="다른 세션의 지침")
    instant='/v1/sessions/'+(await server.post('/v1/sessions/instant',headers=KEY)).json()['session_id']
    async def inspect(path):
        r=await server.post(path+'/chat',headers=KEY,json={"message":"check-key-instructions"})
        assert r.is_success
        return r.json()['message']['content']
    assert "공통 지침 확인" not in await inspect(second)
    answer=await server.post(first+'/chat',headers=KEY,json={'message':'plan-durable','plan_mode':True})
    assert answer.is_success,answer.text
    turn=answer.json()
    assert turn["plan"]["phase"]=="approval",turn
    assert '공통 지침 확인' in await inspect(instant)
    url=first+"/turns/"+turn["turn_id"]
    assert (await server.post(url+'/plan',headers=KEY,json={'action':'revise','revision':1,'note':'다시 계획'})).is_success
    async with asyncio.timeout(6):
        while (await server.get(url,headers=KEY)).json()['plan']['phase']!='approval':
            await asyncio.sleep(.04)
    assert (await server.post(url+'/plan',headers=KEY,json={'action':'cancel','revision':2})).is_success
    assert (await server.delete('/v1/sessions/instant/history',headers=KEY)).is_success
    assert (await inspect(instant)).count('공통 지침 확인')==1
    assert (await inspect(second)).startswith('다른 세션의 지침')
    assert (await inspect(second)).count('공통 지침 확인')==1
    assert (await inspect(await session(server))).count('공통 지침 확인')==1
    assert (await gw.db.one("select count(*) n from markdown_versions"))['n']==1
    assert '공통 지침 확인' not in str((await server.get('/v1/settings',headers=OTHER)).json())
