package kr.marui.chat;

import static kr.marui.chat.CardTest.find;
import static kr.marui.chat.ConversationTest.await;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.SettingsParityTest.text;
import static kr.marui.chat.SettingsParityTest.views;

import static org.junit.Assert.*;

import android.app.Dialog;
import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class VaultLinksTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    ViewGroup list;

    static class Server extends SettingsParityTest.Server {
        int reads;
        boolean stale;

        @Override
        JSONObject request(String url, String method, Object payload, String key) throws Exception {
            if (url.equals(VaultSettings.PATH)) {
                if (method.equals("GET")) reads++;
                else if (stale) throw new Failure(409, obj("code", "vault_changed"), 0);
            }
            return super.request(url, method, payload, key);
        }
    }

    Server server;

    ViewGroup top() {
        Dialog dialog = a.dialogs.get(a.dialogs.size() - 1);
        assertTrue(
                (dialog.getWindow().getAttributes().flags & WindowManager.LayoutParams.FLAG_SECURE)
                        != 0);
        return dialog.findViewById(R.id.page);
    }

    @Before
    public void start() throws Exception {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        a.api = server = new Server();
        a.connected = true;
        a.account = a.getSharedPreferences("fixture", 0);
        server.vault =
                new JSONObject(
                        """
{"revision":"snapshot","tools":[{"id":"files","name":"정산 파일 열기","version":"version012345",
"target":"file_id","fields":[{"id":"pin","label":"암호","kind":"password","purpose":"문서 잠금 해제"}],
"scopes":[{"id":"chat","name":"일반 · Instant"},{"id":"service:one","name":"정산 서비스"}]}],
"items":[{"id":"main","label":"가계부","fields":[{"id":"pin","kind":"password","label":"문서 암호"}]},
{"id":"alt","label":"업무용","fields":[{"id":"pass","kind":"password","label":"업무용 암호"}]},
{"id":"invalid","label":"기타","fields":[{"id":"id","kind":"username","label":"아이디"}]}],
"links":[
{"tool_id":"files","scope":"chat","target":"가계부.xlsx","item":"main","mode":"conditional","review":false,"revision":"r1","conditions":{"field":"action","equals":"read","channel":"general"}},
{"tool_id":"files","scope":"service:one","target":"정산.pdf","item":"alt","mode":"auto","review":true,"revision":"r2","mapping":{"pin":"pass"}},
{"tool_id":"files","scope":"chat","target":"영수증.pdf","item":"main","mode":"ask","review":false,"revision":"r3"},
{"tool_id":"files","scope":"chat","target":"경비.xlsx","item":"main","mode":"auto","review":false,"revision":"r4"},
{"tool_id":"old","scope":"chat","target":"이전 문서","item":"main","mode":"ask","review":true,"revision":"r5"}],
"schedules":[{"id":"s1","tool_id":"files","target":"가계부.xlsx","blocked":0,"title":"저녁 결산"},
{"id":"s2","tool_id":"files","target":"가계부.xlsx","blocked":1,"title":"월말 정산"}]}
""");
        new Tools(a.primary).vault();
        ViewGroup menu = a.dialogs.get(0).findViewById(R.id.body);
        views(menu, R.id.setting).get(1).performClick();
        list = top();
        await(() -> views(list, R.id.grant).size() == 5);
        RenderTest.capture(list, "vault-links");
    }

    @After
    public void finish() {
        controller.close();
    }

    ViewGroup edit(int i) throws Exception {
        views(list, R.id.editItem).get(i).performClick();
        ViewGroup page = top();
        await(page::isAttachedToWindow);
        return page;
    }

    Dropdown select(String label) {
        for (View v : views(top(), R.id.dropdown))
            if (label.contentEquals(v.getContentDescription())) return (Dropdown) v;
        throw new AssertionError(label);
    }

    EditText field(String label) {
        for (View v : views(top(), R.id.field))
            if (label.contentEquals(v.getContentDescription())) return (EditText) v;
        throw new AssertionError(label);
    }

    JSONObject saved(String action) throws Exception {
        await(() -> server.reads == 2 && top() == list && views(list, R.id.grant).size() == 5);
        assertEquals(1, server.saved.size());
        JSONObject body = server.saved.get(0);
        assertEquals(action, str(body, "action"));
        assertEquals("snapshot", str(body, "revision"));
        return body;
    }

    @Test
    public void searchPermissionsAndDetach() throws Exception {
        String info = text(list);
        for (String status :
                new String[] {
                    "조건부 승인 · 일반 · action = read", "재승인 필요", "수동 승인", "자동 승인", "연결 사용 불가"
                }) assertTrue(info.contains(status));
        assertEquals(View.GONE, views(list, R.id.editItem).get(4).getVisibility());
        views(list, R.id.choice).get(1).performClick();
        assertFalse(find(list, "승인 방식 변경").isEnabled());
        field("연결 검색 · 도구, 대상 ID 또는 계정").setText("업무용");
        assertEquals(1, views(list, R.id.grant).size());
        assertFalse(find(list, "연결 해제").isEnabled());
        field("연결 검색 · 도구, 대상 ID 또는 계정").setText("");
        views(list, R.id.choice).get(0).performClick();
        views(list, R.id.choice).get(4).performClick();
        assertFalse(find(list, "승인 방식 변경").isEnabled());
        find(list, "연결 해제").performClick();
        assertTrue(text(top()).contains("저녁 결산"));
        assertTrue(server.saved.isEmpty());
        find(top(), "연결 해제").performClick();
        assertEquals("[\"r1\",\"r5\"]", arr(saved("detach"), "links").toString());
    }

    @Test
    public void policyOnlyAndEditConditions() throws Exception {
        ViewGroup dialog = edit(0);
        RenderTest.capture(dialog, "vault-link-editor");
        assertEquals("조건부 승인", select("비밀값 사용").getSelectedItem());
        assertEquals("일반", select("허용 범위").getSelectedItem());
        dialog.<ScrollView>findViewById(R.id.scroll).fullScroll(View.FOCUS_DOWN);
        RenderTest.capture(dialog, "vault-policy");
        field("허용할 값").setText("view");
        select("허용 범위").setSelection(3);
        find(dialog, "변경 저장").performClick();
        JSONObject payload = saved("policy");
        assertEquals("r1", arr(payload, "links").getString(0));
        assertEquals("view", str(child(payload, "conditions"), "equals"));
        assertEquals("schedule", str(child(payload, "conditions"), "channel"));
        assertFalse(payload.has("values"));
    }

    @Test
    public void batchOnlyUsableLinks() throws Exception {
        views(list, R.id.choice).get(0).performClick();
        views(list, R.id.choice).get(2).performClick();
        find(list, "승인 방식 변경").performClick();
        await(() -> top().isAttachedToWindow());
        select("비밀값 사용").setSelection(2);
        find(top(), "적용").performClick();
        JSONObject payload = saved("policy");
        assertEquals("auto", str(payload, "mode"));
        assertEquals(0, child(payload, "conditions").length());
        assertEquals("[\"r1\",\"r3\"]", arr(payload, "links").toString());
    }

    @Test
    public void reapproveWithStoredMapping() throws Exception {
        edit(1);
        assertEquals("업무용 암호 · pass", select("암호 (pin)에 사용할 필드").getSelectedItem());
        assertEquals("정산 서비스", select("사용 범위").getSelectedItem());
        find(top(), "저장 및 재승인").performClick();
        JSONObject payload = saved("bind");
        assertEquals("r2", str(payload, "edit_link"));
        assertEquals("pass", str(child(payload, "mapping"), "pin"));
        assertEquals("service:one", str(payload, "scope"));
        assertEquals("version012345", str(payload, "version"));
        assertTrue(payload.optBoolean("confirm"));
        assertFalse(payload.has("values"));
    }

    @Test
    public void accountChangeConfirmsScheduleImpact() throws Exception {
        ViewGroup edit = edit(0);
        select("보관함 항목").setSelection(3);
        assertTrue(text(edit).contains("맞는 필드가 없습니다"));
        find(edit, "변경 저장").performClick();
        assertTrue(server.saved.isEmpty());
        select("보관함 항목").setSelection(2);
        find(edit, "변경 저장").performClick();
        assertTrue(server.saved.isEmpty());
        select("암호 (pin)에 사용할 필드").setSelection(1);
        CheckBox first = (CheckBox) views(edit, R.id.choice).get(0),
                second = (CheckBox) views(edit, R.id.choice).get(1);
        assertTrue(first.isChecked());
        assertFalse(second.isChecked());
        first.performClick();
        second.performClick();
        find(edit, "변경 저장").performClick();
        assertTrue(text(top()).contains("1건 적용 · 1건 제외"));
        assertTrue(server.saved.isEmpty());
        find(top(), "취소").performClick();
        await(() -> top() == edit);
        find(edit, "변경 저장").performClick();
        find(top(), "변경 확인").performClick();
        JSONObject payload = saved("bind");
        assertEquals("alt", str(payload, "item"));
        assertEquals("pass", str(child(payload, "mapping"), "pin"));
        assertEquals("[\"s2\"]", arr(payload, "schedules").toString());
        assertFalse(payload.has("values"));
    }

    @Test
    public void moveDoesNotCarryOldSchedule() throws Exception {
        edit(0);
        select("사용 범위").setSelection(1);
        field("대상 ID · file_id").setText("새 문서.pdf");
        assertTrue(text(top()).contains("기존 예약 보류 · 저녁 결산"));
        find(top(), "변경 저장").performClick();
        JSONObject payload = saved("bind");
        assertEquals("service:one", str(payload, "scope"));
        assertEquals("새 문서.pdf", str(payload, "target"));
        assertEquals("r1", str(payload, "edit_link"));
        assertEquals(0, arr(payload, "schedules").length());
    }

    @Test
    public void newAccountAndBind() throws Exception {
        list.findViewById(R.id.newItem).performClick();
        top().findViewById(R.id.setting).performClick();
        await(() -> top().findViewById(R.id.mapping) != null);
        field("대상 ID · file_id").setText("계약서.pdf");
        field("계정 별칭").setText("문서용");
        EditText secret = field("암호 (필수) · 문서 잠금 해제");
        assertFalse(secret.isSaveEnabled());
        find(top(), "저장 및 연결").performClick();
        assertTrue(server.saved.isEmpty());
        secret.setText("fixture");
        find(top(), "저장 및 연결").performClick();
        assertEquals(0, secret.length());
        JSONObject payload = saved("bind");
        assertTrue(payload.has("edit_link") && payload.isNull("edit_link"));
        assertEquals("fixture", str(child(payload, "values"), "pin"));
        assertEquals("ask", str(payload, "mode"));
        assertFalse(payload.has("item"));
    }

    @Test
    public void conflictRequiresRefreshAndNoReplay() throws Exception {
        server.stale = true;
        edit(0);
        find(top(), "변경 저장").performClick();
        await(() -> find(top(), "목록 새로고침") != null);
        assertNull(find(top(), "변경 저장"));
        find(top(), "목록 새로고침").performClick();
        await(() -> server.reads == 2);
        assertTrue(server.saved.isEmpty());
    }
}
