import pytest
from app import tool_capabilities as caps, tool_development as dev, extension_runtime as sdk
from app.sheets_mcp_client import SheetsMcpError
from test_tool_development import ARGS
from test_gateway import KEY,server


@pytest.mark.parametrize("name",["gateway.http","gateway.media"])
def test_retired_transport(name):
    assert name not in caps.SDK and name not in caps.GENERAL
    with pytest.raises(SheetsMcpError,match="retired_transport"):
        caps.network_mode([name])
    with pytest.raises(SheetsMcpError,match="retired_transport"):
        dev.make("first",ARGS|{"operations":[name],"mocks":{name:{}}})


@pytest.mark.asyncio
async def test_no_relay_registration(server):
    for path in ("/v1/admin/keys/first/secure-targets","/v1/tool-library/grants"):
        assert (await server.get(path,headers=KEY)).status_code in (404,405)
    from test_extension_agent import SAMPLE
    import json
    with pytest.raises(ValueError):sdk.parse(json.dumps(dict(SAMPLE,transport="registered_https")))
