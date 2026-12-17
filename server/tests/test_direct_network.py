import json
import pytest
from app import tool_capabilities as caps, tool_controller as tc
from app import tool_development as dev, development
from app.general_context import SHARED_RULES
from app.sheets_mcp_client import SheetsMcpError


def test_protocol_selection_and_isolation(monkeypatch):
    assert caps.network_mode(sorted(caps.GENERAL))=="direct"
    for op in ("gateway.http","gateway.media"):
        with pytest.raises(SheetsMcpError):
            caps.network_mode(["gateway.network",op])
    with pytest.raises(SheetsMcpError):
        caps.network_mode(["gateway.network","gateway.state.put"],service=True)
    for direct,network in [(False,"none"),(True,"demo-tool-egress")]:
        limits=tc.limits("name","demo",tc.NETWORK,direct=direct)
        assert limits[limits.index("--network")+1]==network
        assert "--read-only" in limits and "--cap-drop" in limits and "--publish" not in limits


@pytest.mark.asyncio
async def test_tool_module_discovery_is_separate_from_wheels():
    from app import sdk_packages
    class Controller:
        http=True
        async def api(self,method,path):
            assert (method,path)==("GET","/packages?tool=1")
            return {"items":[],"tool_modules":["av","PIL"]}
    assert await sdk_packages.tool_inventory(None)=={"tool_modules":[],"packages":[]}
    assert await sdk_packages.tool_inventory(Controller())=={"tool_modules":["av","PIL"],"packages":[]}
    for text in (dev.SPEC["description"],dev.guidance([dev.SPEC]),development.AGENT," ".join(SHARED_RULES)):
        assert "tool_modules" in text and "request_capability" not in text
