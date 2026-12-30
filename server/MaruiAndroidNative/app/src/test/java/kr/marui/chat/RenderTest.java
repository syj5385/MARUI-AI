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
    static void captureDialog(View root, View panel, String name) throws Exception {
        int width = root.getWidth(), height = root.getHeight();
        Bitmap image = Bitmap.createBitmap(width, height, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(image);
        root.draw(canvas);
        canvas.drawColor(0x66000000);
        canvas.translate((width - panel.getWidth()) / 2f, (height - panel.getHeight()) / 2f);
        Path clip = new Path();
        clip.addRoundRect(0, 0, panel.getWidth(), panel.getHeight(), 20, 20, Path.Direction.CW);
        canvas.clipPath(clip);
        panel.draw(canvas);
        File dir = new File("build/screens");
        dir.mkdirs();
        try (FileOutputStream out = new FileOutputStream(new File(dir, name + ".png"))) {
            image.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
    }

    static void capture(View root, String name) throws Exception {
        capture(root, name, null);
    }

    static void capture(View root, String name, Dropdown trigger) throws Exception {
        capture(root, name, trigger, trigger == null ? null : trigger.popup);
    }

    static void capture(View root, String name, View trigger, android.widget.PopupWindow popup)
            throws Exception {
        root.measure(
                View.MeasureSpec.makeMeasureSpec(390, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(844, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, 390, 844);
        Bitmap image = Bitmap.createBitmap(390, 844, Bitmap.Config.ARGB_8888);
        Canvas canvas = new Canvas(image);
        root.draw(canvas);
        if (trigger != null) {
            View menu = popup.getContentView();
            int width = popup.getWidth(), height = popup.getHeight();
            menu.measure(
                    View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
            menu.layout(0, 0, width, height);
            Rect at = new Rect();
            trigger.getDrawingRect(at);
            ((ViewGroup) root).offsetDescendantRectToMyCoords(trigger, at);
            if (trigger instanceof Dropdown)
                canvas.translate(
                        at.left, at.bottom + trigger.getResources().getDisplayMetrics().density * 4);
            else canvas.translate(at.right - width, at.bottom);
            menu.draw(canvas);
        }
        File dir = new File("build/screens");
        dir.mkdirs();
        try (FileOutputStream out = new FileOutputStream(new File(dir, name + ".png"))) {
            image.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
    }

    @Test public void newChatPickerFitsAboveCancel() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.api = new ConversationTest.Fake();
            Sessions drawer = new Sessions(a.primary);
            drawer.show();
            View root = drawer.p.page;
            capture(root, "new-chat-drawer");
            root.findViewById(R.id.openGeneral).performClick();
            View panel = a.dialogs.get(a.dialogs.size()-1).findViewById(R.id.page);
            panel.measure(View.MeasureSpec.makeMeasureSpec(358, View.MeasureSpec.EXACTLY),
                    View.MeasureSpec.makeMeasureSpec(710, View.MeasureSpec.AT_MOST));
            panel.layout(0,0,panel.getMeasuredWidth(),panel.getMeasuredHeight());
            assertTrue(panel.getHeight() < 400);
            assertTrue(panel.findViewById(R.id.decisions).getHeight() >= 36);
            captureDialog(root, panel, "new-chat-style");
        }
    }

    @Test
    public void drawerShortcutsFollowThemeWithoutFill() throws Exception {
        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            a.account = a.getSharedPreferences("demo", 0);
            a.connected = true;
            a.api = new ConversationTest.Fake();
            Sessions drawer = new Sessions(a.primary);
            drawer.show();
            for (String theme : new String[] {"white-olive-amber", "white-indigo-coral"}) {
                a.theme.prefs.edit().putString("marui-chat-theme", theme).apply();
                a.theme.load();
                a.theme.paint(drawer.p.page);
                capture(drawer.p.page, "shortcuts-" + theme);
                for (int id : new int[] {R.id.openGeneral}) {
                    android.widget.Button button = drawer.p.body.findViewById(id);
                    assertTrue(button.isClickable());
                    assertTrue(button.getForeground() instanceof android.graphics.drawable.RippleDrawable);
                    assertEquals(a.theme.primary, button.getCurrentTextColor());
                    android.graphics.drawable.Drawable bg = button.getBackground();
                    Bitmap image = Bitmap.createBitmap(120, 48, Bitmap.Config.ARGB_8888);
                    bg.setBounds(0, 0, 120, 48);
                    image.eraseColor(Color.TRANSPARENT);
                    bg.draw(new Canvas(image));
                    assertEquals(Color.TRANSPARENT, image.getPixel(60, 24));
                    assertEquals(a.theme.primary, image.getPixel(60, 0));
                }
            }
            drawer.p.close();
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
            a.primary.current = obj("backend", "codex");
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
            a.usageAllowed = true;
            a.primary.prompt.requestFocus();
            a.primary.prompt.setText("/");
            capture(root, "chat-commands");
            View commands = a.primary.view.findViewById(R.id.chatCommands);
            assertTrue(commands.isShown());
            assertTrue(commands.getHeight() > 0);
            a.primary.prompt.setText("");
            a.theme.prefs.edit().putString("marui-chat-theme", "white-plum-gold").apply();
            a.applyTheme();
            capture(root, "plum");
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
