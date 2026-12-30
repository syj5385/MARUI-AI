"""Synthetic suite budgets and recovery in the chat authoring path."""
import json
from unittest.mock import AsyncMock

import pytest

from app import tool_development as dev, tool_testing
from app.sheets_mcp_client import SheetsMcpError
from app.tool_controller import canonical
from test_gateway import server
from test_tool_development import ARGS, context


def suite(size):
    tests = [{"input": {"n": 2}, "expected": {"sum": 4, "note": "한글"}}]
    tests[0]["expected"]["note"] += "a" * (size - len(canonical(tests)))
    assert len(canonical(tests)) == size
    return tests


def test_limit_contract_and_inclusive_edges():
    for spec in (dev.SPEC, dev.TURN_SPEC):
        assert tool_testing.TEST_LIMIT_GUIDE in spec["description"]
        assert tool_testing.TEST_LIMIT_GUIDE in spec["inputSchema"]["properties"]["tests"]["description"]
    assert tool_testing.TEST_LIMIT_GUIDE in dev.TEST_CONTRACT
    for tests in (ARGS["tests"] * 10, suite(8192)):
        assert tool_testing.verification_cases(dict(ARGS, tests=tests)) == tests
    for tests, reason in ((ARGS["tests"] * 11, "too_many_tests"), (suite(8193), "tests_too_large")):
        with pytest.raises(SheetsMcpError) as err:
            tool_testing.verification_cases(dict(ARGS, tests=tests))
        assert err.value.detail["reason"] == reason
    for tests in ([], "bad"):
        with pytest.raises(SheetsMcpError, match="invalid_tool_tests"):
            tool_testing.cases(dict(ARGS, tests=tests))


@pytest.mark.asyncio
@pytest.mark.parametrize("action", ["build", "submit"])
@pytest.mark.parametrize("count", [True, False])
async def test_oversize_stops_before_repair_or_execution(server, monkeypatch, action, count):
    flow = await context(server, "general")
    await flow.handle({"action": "search"})
    repair, verify = AsyncMock(), AsyncMock()
    monkeypatch.setattr(dev.auxiliary, "auxiliary", repair)
    monkeypatch.setattr(tool_testing, "verify", verify)
    tests = ARGS["tests"] * 11 if count else suite(8193)
    # A missing definition must not trigger another model before a hard limit.
    args = dict(ARGS, action=action, tests=tests)
    if action == "build":
        args.pop("source")
    ok, raw = await flow.call(args)
    result = json.loads(raw)
    assert not ok and result["error"] == "invalid_tool_tests"
    detail = result["detail"]
    assert detail["stage"] == "test_limits" and detail["path"] == "tests"
    assert detail["reason"] == ("too_many_tests" if count else "tests_too_large")
    assert detail["unit"] == ("cases" if count else "bytes")
    assert (detail["actual"], detail["maximum"]) == ((11, 10) if count else (8193, 8192))
    assert (detail["count"], detail["bytes"]) == (len(tests), len(canonical(tests)))
    assert detail["executed"] is False and detail["auto_repair"] is False
    assert detail["development"]["attempts"] == 0
    assert "8192" in result["reason"] and "한글" not in raw and "assertions" not in result["next"]
    if action == "submit":
        assert result["status"] == "rejected" and result["proposal_id"]
    repair.assert_not_awaited()
    verify.assert_not_awaited()
    assert not await flow.db.one("SELECT 1 FROM tool_checks")


@pytest.mark.asyncio
async def test_repairable_fixture_still_uses_model(server, monkeypatch):
    flow = await context(server, "general")
    repair = AsyncMock(return_value=json.dumps(ARGS["tests"]))
    monkeypatch.setattr(dev.auxiliary, "auxiliary", repair)
    check = dict(definition=0, fixtures=0, changes=[])
    args = dict(ARGS, tests=[{"input": {"n": "bad"}, "expected": {"sum": 4}}])
    item = await dev.fix_fixtures(flow, args, 3, check, allow_fixtures=True)
    assert item.entry["tests"] == ARGS["tests"]
    assert check["fixtures"] == 1
    repair.assert_awaited_once()
