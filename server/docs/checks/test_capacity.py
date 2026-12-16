import pytest
from app.tool_controller import free_slot, TOOL, DEVELOPMENT, MiB, CAP

def choose(profiles, new, **changes):
    params = dict(memory=8192*MiB, available=4096*MiB, disk=4096*MiB)
    params.update(changes)
    reserved = {'job'+str(i):p for i,p in enumerate(profiles)}
    return free_slot('job',set(reserved),reserved,new,**params)

@pytest.mark.parametrize('index',range(CAP))
def test_five_including_dev(index):
    active=[]
    for i in range(CAP):
        profile=DEVELOPMENT if i==index else TOOL
        assert choose(active, profile)=='job'+str(i)
        active.append(profile)
        if i>=index:
            assert choose(active, DEVELOPMENT) is None
    assert choose(active, TOOL) is None
    assert choose([TOOL]*CAP,DEVELOPMENT) is None

@pytest.mark.parametrize('field,limit', [('memory',2304),('available',1152),('disk',1280)])
def test_budget(field,limit):
    assert choose([TOOL]*4, DEVELOPMENT, **{field:limit*MiB})=='job4'
    assert choose([TOOL]*4, DEVELOPMENT, **{field:limit*MiB-1}) is None

def test_cleanup_and_busy():
    params=dict(memory=8192*MiB, available=4096*MiB, disk=4096*MiB)
    assert free_slot('job',{'job2'}, {}, TOOL, **params) is None
    assert free_slot('job',set(), {'job2':DEVELOPMENT}, DEVELOPMENT, **params) is None
    assert free_slot('job',set(), {}, DEVELOPMENT, **params)=='job0'
    assert choose([TOOL]*4,TOOL, memory=1536*MiB)=='job4'
    assert choose([DEVELOPMENT]+[TOOL]*3,TOOL,memory=1536*MiB) is None
