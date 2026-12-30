
import pytest

from app import backend, keys, memory_language
from app.store import Store, digest
from test_gateway import KEY, OTHER, server, session

SETTINGS = "/v1/settings/general"
FIELD = "memory_write_language"


@pytest.mark.asyncio
async def test_key_setting_reaches_existing_general_and_second_turns(server, monkeypatch):
    assert (await server.get(SETTINGS, headers=KEY)).json()[FIELD] == "english"
    general = await session(server)
    second = await server.post("/v1/sessions", headers=KEY, json={})
    second_path = "/v1/sessions/" + second.json()["session_id"]
    policy = []
    original = backend.Connection.call

    async def capture(self, method, params=None):
        if method == "thread/inject_items":
            for item in params["items"]:
                policy.extend(block["text"] for block in item["content"]
                              if block["text"].startswith("Gateway memory save language for this request."))
        return await original(self, method, params)

    monkeypatch.setattr(backend.Connection, "call", capture)
    for number, value in enumerate(("english", "conversation", "english")):
        saved = await server.put(SETTINGS + "/memory-language", headers=KEY, json={FIELD: value})
        assert saved.json() == {FIELD: value}
        assert (await server.get(SETTINGS, headers=KEY)).json()[FIELD] == value
        assert (await server.get(SETTINGS, headers=OTHER)).json()[FIELD] == "english"
        for channel, path in enumerate((general, second_path)):
            policy.clear()
            index = 2 * number + channel
            reply = await server.post(path + "/chat", headers=KEY,
                                      json={"message":f"테스트 기억 저장 {index}", "plan_mode":False})
            assert reply.is_success, reply.text
            assert policy == [memory_language.guidance(value)]
            doc = await server.get(f"/v1/settings/memory/documents/knowledge/fixture-{index}.md", headers=KEY)
            assert doc.is_success, doc.text
            expected = "Prefers a table." if value == "english" else "표 형식을 선호한다."
            assert f"- {expected}" in doc.json()["content"]
    assert (await server.put(SETTINGS + "/memory-language", headers=KEY, json={FIELD: "invalid"})).status_code == 422


@pytest.mark.asyncio
async def test_rule_migrates_once_and_key_setting_survives_rotation_and_restart(tmp_path):
    store = Store(tmp_path)
    await store.open()
    original = "# 개인 지침\n\n- 나만의 문구\n"
    try:
        async with store.tx():
            for private in (None, "", "사용자 지정"):
                owner, _ = await keys.issue(store, "test", default_instructions=private)
                assert store.general_context.instructions(owner).count(memory_language.RULE) == 0
                assert await memory_language.get(store, owner) == "english"
            await store.run("INSERT INTO clients(owner_id,token_hash,role,created_at) VALUES(?,?,'user',0)",
                            ("old",digest("old")))
            context = store.general_context
            context.ensure_documents("old")
            context.write_instructions("old", original)
            context.write_markdown("old", "MEMORY.md", "기존 기억")
            await store.run("""INSERT INTO sessions(session_id,owner_id,model,instructions,status,created_at,
                updated_at,last_used_at,ttl_seconds) VALUES('old-session','old','test','세션 지침','active',0,0,0,60)""")
            await store.run("INSERT INTO memory_language_settings VALUES('old','conversation')")
    finally:
        await store.close()
    for _ in range(2):
        await store.open()
        try:
            assert await memory_language.get(store, "old") == "conversation"
            assert store.general_context.instructions("old").startswith(original)
            assert store.general_context.instructions("old").count(memory_language.RULE) == 0
            assert store.general_context.markdown("old", "MEMORY.md") == "기존 기억"
            assert (await store.one("SELECT instructions FROM sessions WHERE session_id='old-session'"))["instructions"] == "세션 지침"
            async with store.tx():
                await keys.rotate(store, "old")
        finally:
            await store.close()


def test_default_markdown_headings_and_user_values(tmp_path):
    from app.general_context import GeneralContextStore, journal_name

    ctx = GeneralContextStore(tmp_path)
    ctx.ensure_documents("example")
    ctx.write_markdown("example", "USER.md", "# User\n\n## User information to retain\n")
    ctx.remember_document("example", "USER.md", "Use the exact label `책상`.", None)
    profile = ctx.markdown("example", "USER.md")
    assert profile.count("## User information to retain") == 1
    assert "Use the exact label `책상`." in profile
    ctx.write_markdown("example", "MEMORY.md", "# Memory\n\n## Existing heading\n- Preserve this.\n")
    ctx.remember("example", "MEMORY", "Use metric units.")
    memory = ctx.markdown("example", "MEMORY.md")
    assert "## Existing heading\n- Preserve this." in memory
    assert "## Facts useful across conversations" in memory
    ctx.remember("example", journal_name(), "Checked the reports.")
    assert "## Today's progress" in ctx.markdown("example", journal_name())
