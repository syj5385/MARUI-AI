package kr.marui.chat;

import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.graphics.*;
import android.view.*;

import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.*;

import java.io.*;

@RunWith(RobolectricTestRunner.class)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp-mdpi")
public class RenderTest {
    static void capture(View root, String name) throws Exception {
        root.measure(
                View.MeasureSpec.makeMeasureSpec(390, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(844, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 390, 844);
        Bitmap image = Bitmap.createBitmap(390, 844, Bitmap.Config.ARGB_8888);
        root.draw(new Canvas(image));
        File dir = new File("build/screens");
        dir.mkdirs();
        try (FileOutputStream out = new FileOutputStream(new File(dir, name + ".png"))) {
            image.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
    }

    @Test
    public void render() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            View root = a.findViewById(R.id.root);
            capture(root, "login");
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.models.add(obj("id", "demo", "name", "모델 A", "backend", "codex"));
            a.findViewById(R.id.login).setVisibility(View.GONE);
            a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
            a.primary.open("");
            capture(root, "empty");
            a.primary.current = obj("instant", true, "backend", "codex");
            a.primary.update(
                    obj(
                            "turn_id",
                            "t1",
                            "status",
                            "completed",
                            "input",
                            obj("content", "모임을 마무리할 질문을 추천해 줘."),
                            "message",
                            obj("content", "이 책을 한 사람에게 선물한다면 누구에게, 어떤 말을 적어 건네고 싶나요?")));
            capture(root, "chat");
            a.theme.prefs.edit().putString("marui-chat-theme", "rosewood-amber").apply();
            a.applyTheme();
            capture(root, "dark");
            a.api = new ConversationTest.Fake();
            Sessions drawer = new Sessions(a.primary);
            drawer.show();
            capture(drawer.p.page, "shortcuts");
            drawer.p.close();
            a.primary.update(
                    obj(
                            "turn_id",
                            "t1",
                            "status",
                            "running",
                            "input",
                            obj("content", "자료실의 문서 목록을 보여줘."),
                            "approvals",
                            new org.json.JSONArray().put(ServerUpdateTest.sample())));
            capture(root, "review");
            a.primary.update(
                    obj(
                            "turn_id",
                            "t1",
                            "status",
                            "completed",
                            "expired_vault_reviews",
                            new org.json.JSONArray()
                                    .put(
                                            obj(
                                                    "session_id",
                                                    ConversationTest.first,
                                                    "turn_id",
                                                    "t1",
                                                    "id",
                                                    "approval",
                                                    "name",
                                                    "문서 목록",
                                                    "target",
                                                    "자료실"))));
            capture(root, "expired");
            new Settings(a.primary).show();
            capture(a.dialogs.get(a.dialogs.size() - 1).findViewById(R.id.page), "settings");
            assertTrue(a.primary.list.getHeight() > 0);
        }
    }
}
