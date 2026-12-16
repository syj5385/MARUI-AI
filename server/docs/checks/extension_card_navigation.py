"""Existing history and automation APIs only. No new extension or deployment handlers."""
import time

import pytest
from app.scheduled_tools import note
from test_gateway import KEY, OTHER, server, session


@pytest.mark.asyncio
@pytest.mark.parametrize('instant', [False, True])
async def test_reopen_original_notice_across_pages(server, instant):
    other_session = await session(server)
    if instant:
        result = await server.post('/v1/sessions/instant', headers=KEY)
        path = '/v1/sessions/' + result.json()['session_id']
    else:
        path = await session(server)
    sid = path.split('/')[-1]
    db = server.gateway.db
    now = time.time() - 60
    limit = 30 if instant else 100
    async with db.tx():
        ids = [await note(db, sid, 'tool_maintenance', 'pending', now + i / 10)
               for i in range(limit+2)]
        # General pages start at the oldest turn. Instant paginates backwards.
        original = ids[0] if instant else ids[-1]
        await db.run('UPDATE automation_messages SET seen=1 WHERE turn_id=?', (original,))
    history = path + '/history?limit=' + str(limit)
    if instant:
        history += '&before=9007199254740991'
    page = (await server.get(history, headers=KEY)).json()['data']
    assert len(page) == limit and original not in {item['turn_id'] for item in page}
    suffix = '/turns/' + original
    assert (await server.get(path + suffix, headers=OTHER)).status_code == 404
    assert (await server.get(other_session + suffix, headers=KEY)).status_code == 404
    async with db.tx():
        await db.run('UPDATE turns SET output=? WHERE turn_id=?', ('updated', original))
        await db.run('UPDATE automation_messages SET ready=? WHERE turn_id=?', (now+30, original))
    for _ in range(2):
        item = (await server.get(path + suffix, headers=KEY)).json()
        assert item['turn_id'] == original and item['message']['content'] == 'updated'
    route = '/v1/sessions/automation/messages?sid=' + sid + '&after=' + str(now + 20)
    async with db.tx():
        await db.run('UPDATE automation_messages SET seen=1 WHERE ready<=?', (now+20,))
    changed = (await server.get(route, headers=KEY)).json()['data']
    assert [row['turn_id'] for row in changed] == [original]
    assert not (await server.get(route, headers=OTHER)).json()['data']
    assert (await db.one('SELECT COUNT(*) AS n FROM turns WHERE session_id=?', (sid,)))['n'] == limit+2
    async with db.tx():
        await db.run('DELETE FROM turns WHERE turn_id=?', (original,))
    assert (await server.get(path + suffix, headers=KEY)).status_code == 404
