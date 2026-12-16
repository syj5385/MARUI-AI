import json
import pytest
from app import tool_capabilities as caps, tool_controller as tc, extension_runtime as sdk
from app import tool_development as dev, development
from app.general_context import SHARED_RULES
from app.sheets_mcp_client import SheetsMcpError


def test_protocol_selection_and_isolation(monkeypatch):
    monkeypatch.setitem(caps.ADAPTERS,"gateway.fixture",{"transport":"direct"})
    for ops, expected in [([],False),(["gateway.runtime"],False),(["gateway.fixture"],"direct"),(["gateway.network","gateway.progress"],"direct")]:
        assert caps.network_mode(ops)==expected
    for op in ("gateway.http","gateway.media","gateway.file.read","gateway.state.get","terminal.run","gateway.ai.infer"):
        with pytest.raises(SheetsMcpError):
            caps.network_mode(["gateway.network",op])
    for profile,direct,network in [(tc.TOOL,False,"none"),(tc.DEVELOPMENT,False,"none"),
                                    (tc.NETWORK,False,"none"),(tc.NETWORK,True,"demo-tool-egress")]:
        limits=tc.limits("name","demo",profile,direct=direct)
        assert limits[limits.index("--network")+1]==network
        assert "--read-only" in limits and "--cap-drop" in limits and "--publish" not in limits
    for text in (dev.SPEC["description"],dev.guidance([dev.SPEC]),development.AGENT," ".join(SHARED_RULES)):
        assert "gateway.network" in text
    assert "gateway.network" in caps.GENERAL


def test_direct_offline_contract(monkeypatch):
    import os
    monkeypatch.setattr(os,"getuid",lambda:65534)
    exists=os.path.exists
    monkeypatch.setattr(os.path,"exists",lambda p:False if p in ("/var/run/docker.sock","/state/gateway") else exists(p))
    sample=dict(transport="direct",contract="Test UDP codec",source="""import socket
def adapt(arguments,exchange):
    if exchange is not None:
        return exchange(arguments)
    raise ValueError()
""",tests=[dict(arguments={"n":i},request={"n":i},response={"sum":i},expected={"sum":i}) for i in (1,2)])
    parsed=sdk.parse(json.dumps(sample))
    scope={}
    exec(sdk.HARNESS,scope)
    assert scope["run"](parsed)=={"check":"passed","count":2}
    assert scope["run"](dict(parsed,transport="none"))["check"]=="imports"
    del sample["tests"][0]["response"]
    with pytest.raises(ValueError):
        sdk.parse(json.dumps(sample))
