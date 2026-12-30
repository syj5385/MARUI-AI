package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

import java.io.*;
import java.util.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp")
public class NativeTest {
    @Test
    public void gatewayAddressAndLoginScope() {
        assertEquals("https://chat.example.com:5447", Gateway.normalizeOrigin(" Chat.Example.com/ "));
        assertEquals("https://chat.example.com", Gateway.normalizeOrigin("https://chat.example.com:443/"));
        assertEquals("https://192.168.0.10:8443", new Gateway("192.168.0.10:8443").origin);
        for (String bad : new String[]{"", "http://host", "https://host/keys", "a@host", "host?x",
                "host#fragment", "host:0", "host:65536", "https://host/../", "https://chat.example.com:"})
            assertNull(bad, Gateway.normalizeOrigin(bad));
        GatewayKeyStore.Login old = GatewayKeyStore.Login.decode("gw_test");
        assertEquals(Gateway.ORIGIN, old.origin);
        assertEquals(MobilePolicy.hash("gw_test"), old.scope());
        GatewayKeyStore.Login other = new GatewayKeyStore.Login("https://chat.example.com", old.key);
        assertEquals(other.origin, GatewayKeyStore.Login.decode(other.encode()).origin);
        assertNotEquals(old.scope(), other.scope());
    }

    @Test
    public void loginAndSessionShareTheEnteredServer() throws Exception {
        String base = "https://chat.example.com:8443";
        List<PreviewTest.Connection> requests = new ArrayList<>();
        Gateway api = new Gateway(base) {
            @Override javax.net.ssl.HttpsURLConnection openConnection(java.net.URL url) {
                PreviewTest.Connection conn = new PreviewTest.Connection(url) {
                    @Override public Map<String, List<String>> getHeaderFields() {
                        return Collections.singletonMap("Set-Cookie",
                                Collections.singletonList("__Host-llm-chat=test; Secure"));
                    }
                };
                conn.bytes = "{}".getBytes(java.nio.charset.StandardCharsets.UTF_8);
                requests.add(conn);
                return conn;
            }
        };
        api.login("gw_test");
        api.get(Gateway.S);
        assertEquals(base + "/v1/browser/login", requests.get(0).getURL().toString());
        assertEquals("Bearer gw_test", requests.get(0).getRequestProperty("Authorization"));
        assertEquals(base + Gateway.S, requests.get(1).getURL().toString());
        assertEquals("__Host-llm-chat=test", requests.get(1).getRequestProperty("Cookie"));
        for (PreviewTest.Connection conn : requests) {
            assertEquals(base, conn.getRequestProperty("Origin"));
            assertFalse(conn.getInstanceFollowRedirects());
        }
    }

    @Test
    public void stream() throws Exception {
        List<String> got = new ArrayList<>();
        String s =
                ": heartbeat\n\n"
                    + "id: 7\n"
                    + "event: message.delta\n"
                    + "data: 가\n\n"
                    + "id: 7\n"
                    + "event: message.delta\n"
                    + "data: 가\n\n"
                    + "id: 8\n"
                    + "event: message.delta\n"
                    + "data: 나\n\n"
                    + "id: 9\n"
                    + "event: message.delta\n"
                    + "data: 다";
        long cursor =
                EventStream.read(
                        new BufferedReader(new StringReader(s)), 0, (i, t, d) -> got.add(d));
        assertEquals(8, cursor);
        assertEquals(Arrays.asList("가", "나"), got);
    }

    @Test
    public void screens() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            assertEquals("마루이", a.getString(R.string.app_name));
            assertEquals(11, arr(a.theme.labels, "themes").length());
            assertTrue(a.findViewById(R.id.login).isShown());
            EditText address = a.findViewById(R.id.gatewayAddress);
            EditText key = a.findViewById(R.id.gatewayKey);
            assertEquals(Gateway.ORIGIN, address.getText().toString());
            key.setText("gw_test");
            address.setText("http://example.com");
            assertEquals("", key.getText().toString());
            a.findViewById(R.id.connect).performClick();
            assertNotNull(address.getError());
            address.setText("chat.example.com:5447");
            a.findViewById(R.id.connect).performClick();
            assertNotNull(((EditText) a.findViewById(R.id.gatewayKey)).getError());
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.models.add(obj("id", "demo", "name", "모델 A", "backend", "codex"));
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            a.primary.open("");
            a.primary.prompt.setText("한글 초안");
            a.primary.view.findViewById(R.id.plan).performClick();
            assertTrue(a.primary.draft.plan);
            a.primary.update(
                    obj(
                            "turn_id",
                            "t1",
                            "status",
                            "completed",
                            "input",
                            obj("content", "질문"),
                            "message",
                            obj("content", "**결과**입니다.")));
            a.primary.update(
                    obj(
                            "turn_id",
                            "t1",
                            "status",
                            "completed",
                            "message",
                            obj("content", "두 번째 결과")));
            assertEquals(1, a.primary.transcript.items.size());
            assertEquals("질문", str(child(a.primary.transcript.items.get(0), "input"), "content"));
            Transcript.Cell cell = a.primary.transcript.onCreateViewHolder(a.primary.list, 0);
            a.primary.transcript.onBindViewHolder(cell, 0);
            assertEquals(
                    "두 번째 결과",
                    ((TextView) cell.itemView.findViewById(R.id.content)).getText().toString());
            new Settings(a.primary).show();
            assertEquals(
                    "설정",
                    ((TextView) a.dialogs.get(0).findViewById(R.id.pageTitle))
                            .getText()
                            .toString());
            a.theme.prefs.edit().putString("marui-chat-theme", "obsidian-cyan").apply();
            a.applyTheme();
            assertEquals("pure-white", a.theme.themeId);
            assertEquals("한글 초안", a.primary.prompt.getText().toString());
            a.closePages();
            Page.edit(a, "편집", "원본", 100, (p, text) -> p.close());
            assertEquals(
                    "원본",
                    ((EditText) a.dialogs.get(a.dialogs.size() - 1).findViewById(R.id.editor))
                            .getText()
                            .toString());
        }
    }
}
