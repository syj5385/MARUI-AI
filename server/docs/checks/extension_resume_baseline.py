"""Regression for the original SDK resume gap. See progress notes for pre-change results."""
import json

import pytest

from app import tool_capabilities, tool_testing
from test_gateway import KEY, server
from test_tool_development import ARGS, context


@pytest.mark.asyncio
@pytest.mark.parametrize('channel',['general', 'instant'])
@pytest.mark.parametrize('automatic',[False,True])
async def test_install_after_capability_review(server, monkeypatch, channel, automatic):
    flow=await context(server,channel)
    async with flow.db.tx():
        await flow.db.run("INSERT OR REPLACE INTO tool_development_settings VALUES('first', 3, ?)", (int(automatic),))
    with monkeypatch.context() as m:
        m.delitem(tool_capabilities.SDK,'gateway.runtime')
        ticket=await flow.handle(dict(action='request_capability', capability='gateway.runtime',
                                      name=ARGS['name'], reason='Read sandbox limits'))
        response=await server.post('/v1/admin/tool-requests/'+ticket['id']+'/reviewed',headers=KEY)
        assert response.is_success
    candidate=dict(ARGS,action='resume',request_id=ticket['id'], operations=['gateway.runtime'],
                   mocks={'gateway.runtime':{'memory_mib':256}},
                   source="def run(job,operation): return {'sum':operation('gateway.runtime')['memory_mib']}",
                   tests=[{'input':{'n':1},'expected':{'sum':256}}])
    events=[]
    async def approve(*a,**kwargs):
        events.append('approve')
        return True
    async def verify(*args):
        events.append('verify')
    monkeypatch.setattr(flow.gateway.approvals,'request',approve)
    monkeypatch.setattr(tool_testing,'verify',verify)
    await flow.handle({'action':'search'})
    ok, raw=await flow.call(candidate)
    result=json.loads(raw)
    assert ok and result["verified"] and result["proposal_id"]
    assert events==['approve','verify']
    state=(await flow.handle({'action':'requests'}))['requests'][0]['status']
    receipts=(await flow.handle({'action':'proposals'}))['proposals']
    assert (state,len(receipts)) == ('verified',1)
    assert not await flow.db.one('SELECT 1 FROM tool_jobs')
