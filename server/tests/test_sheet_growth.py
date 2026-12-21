from app.cards import CardBridge
from app.service_tools import load_connectors


def test_declared_growth_only_on_card_confirm():
    assert "sheets_ensure_row" in load_connectors(None)["google-sheets"].allowed_tools
    op = "mcp.google-sheets.sheets_ensure_row"
    bridge = CardBridge(None, None, {}, None, "owner", "registration", {}, {"source_session_id":"src"}, None)
    for bridge.read_only, bridge.confirming in [(True, False), (False, False), (False, True)]:
        assert (op in bridge.bind("skill", [op]).permissions) == bridge.confirming
        assert op not in bridge.bind("skill", []).permissions
