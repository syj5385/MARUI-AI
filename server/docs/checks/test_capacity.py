import pytest
from app.tool_controller import free_slot, TOOL, DEVELOPMENT, MiB, CAP, NETWORK

def choose(profiles, new, **changes):
    params = dict(memory=8192*MiB, available=4096*MiB, disk=4096*MiB)
    params.update(changes)
    reserved = {'job'+str(i):p for i,p in enumerate(profiles)}
    return free_slot('job',set(reserved),reserved,new,**params)

@pytest.mark.parametrize('index',range(CAP-1))
def test_five_including_dev(index):
    active=[]
    for i in range(CAP-1):
        profile=DEVELOPMENT if i==index else TOOL
        assert choose(active, profile)=='job'+str(i)
        active.append(profile)
        if i>=index:
            assert choose(active, DEVELOPMENT) is None
    assert choose(active, TOOL) is None
    assert choose(active, NETWORK)=="job4"
    assert choose(active+[NETWORK], NETWORK) is None
    assert choose([TOOL]*CAP,DEVELOPMENT) is None

@pytest.mark.parametrize('field,limit', [('memory',2048),('available',1152),('disk',1216)])
def test_budget(field,limit):
    assert choose([TOOL]*3, DEVELOPMENT, **{field:limit*MiB})=='job3'
    assert choose([TOOL]*3, DEVELOPMENT, **{field:limit*MiB-1}) is None

def test_cleanup_and_busy():
    params=dict(memory=8192*MiB, available=4096*MiB, disk=4096*MiB)
    assert free_slot('job',{'job2'}, {}, TOOL, **params) is None
    assert free_slot('job',set(), {'job2':DEVELOPMENT}, DEVELOPMENT, **params) is None
    assert free_slot('job',set(), {}, DEVELOPMENT, **params)=='job0'
    assert choose([TOOL]*4,TOOL, memory=1536*MiB) is None
    assert choose([DEVELOPMENT]+[TOOL]*3,TOOL,memory=1536*MiB) is None
