package kr.marui.chat;

import static kr.marui.chat.ConversationTest.*;
import static kr.marui.chat.Json.*;

import static org.junit.Assert.*;

import android.view.*;
import android.widget.*;

import org.json.*;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;

import java.time.*;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w840dp-h600dp-land")
public class CalendarPanelTest {
    ActivityController<MainActivity> controller;
    MainActivity a;
    Chat chat;
    volatile boolean personal = true, tools = true;
    volatile JSONObject event;

    @Before
    public void setup() {
        controller = Robolectric.buildActivity(MainActivity.class).setup();
        a = controller.get();
        a.api =
                new Fake() {
                    @Override
                    JSONObject request(String url, String method, Object body, String key)
                            throws Exception {
                        if (!url.equals(CalendarPanel.URL))
                            return super.request(url, method, body, key);
                        JSONObject b = (JSONObject) body;
                        switch (str(b, "action")) {
                            case "filters":
                                personal = b.getBoolean("personal");
                                tools = b.getBoolean("tools");
                                return obj("saved", true);
                            case "create":
                                event = child(b, "event");
                                return obj("event_id", "evt", "start", str(event, "start"));
                            case "delete":
                                event = null;
                                return obj("deleted", "evt");
                            default:
                                JSONArray items = new JSONArray();
                                if (event != null)
                                    items.put(
                                            obj(
                                                    "event",
                                                    event,
                                                    "event_id",
                                                    "evt",
                                                    "revision",
                                                    1,
                                                    "kind",
                                                    "personal",
                                                    "title",
                                                    str(event, "title"),
                                                    "start",
                                                    str(event, "start"),
                                                    "end",
                                                    str(event, "end"),
                                                    "occurrence",
                                                    str(event, "start").substring(0, 10)));
                                items.put(
                                        obj(
                                                "kind",
                                                "tool",
                                                "title",
                                                "전등",
                                                "start",
                                                str(b, "month") + "-01T09:00",
                                                "status",
                                                "active"));
                                return obj(
                                        "items",
                                        items,
                                        "month",
                                        str(b, "month"),
                                        "personal",
                                        personal,
                                        "tools",
                                        tools);
                        }
                    }
                };
        a.account = a.getSharedPreferences("calendar-test", 0);
        a.connected = true;
        a.findViewById(R.id.login).setVisibility(View.GONE);
        a.findViewById(R.id.shell).setVisibility(View.VISIBLE);
        chat = a.primary;
        chat.open("");
    }

    @After
    public void close() {
        a.closePages();
        controller.close();
    }

    View find(View root, String name) {
        return find(root, name, View.class);
    }

    View find(View root, String name, Class<? extends View> type) {
        if (type.isInstance(root)
                && (name.contentEquals(String.valueOf(root.getContentDescription()))
                        || root instanceof TextView t && name.contentEquals(t.getText()))) {
            return root;
        }
        if (root instanceof ViewGroup group)
            for (int i = 0; i < group.getChildCount(); i++) {
                View v = find(group.getChildAt(i), name, type);
                if (v != null) return v;
            }
        return null;
    }

    View dialog() {
        return a.dialogs.get(a.dialogs.size() - 1).getWindow().getDecorView();
    }

    void tap(View root, String name) {
        View v = find(root, name);
        assertNotNull(name, v);
        while (!v.isClickable()) v = (View) v.getParent();
        v.performClick();
    }

    void tapFilterCheckbox(String name) {
        View checkbox = find(dialog(), name, CheckBox.class);
        assertNotNull(name, checkbox);
        assertTrue(name, checkbox.isEnabled());
        checkbox.performClick();
    }

    @Test
    public void monthAndFilters() throws Exception {
        chat.view.findViewById(R.id.calendar).performClick();
        SessionDrawer drawer = a.drawer;
        CalendarPanel panel = drawer.menu.calendar;
        await(() -> panel.data != null);
        drawer.measure(
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(840), View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(550), View.MeasureSpec.EXACTLY));
        assertEquals(a.theme.dp(420), drawer.panel.getMeasuredWidth());
        LocalDate next = panel.day.plusMonths(1).withDayOfMonth(1);
        tap(drawer, "다음 달");
        await(() -> panel.data != null && next.equals(panel.day));
        assertNotNull(find(drawer, "전등"));
        tap(drawer, "표시 항목");
        tapFilterCheckbox("도구 예약");
        await(() -> !tools && !panel.filtering);
        tap(dialog(), "닫기");
        assertNull(find(drawer, "전등"));
        tap(drawer, "추가");
        tap(dialog(), "개인 일정 추가");
        ((EditText) dialog().findViewById(R.id.field)).setText("병원");
        tap(dialog(), "저장");
        await(() -> find(drawer, "병원") != null);
        tap(drawer, "표시 항목");
        tapFilterCheckbox("개인 일정");
        await(() -> !personal && !panel.filtering);
        tap(dialog(), "닫기");
        assertNull(find(drawer, "병원"));
        tap(drawer, "캘린더 닫기");
        assertNull(a.drawer);
        chat.view.findViewById(R.id.menu).performClick();
        assertNull(a.drawer.menu.calendar);
        assertEquals(View.VISIBLE, a.drawer.panel.findViewById(R.id.bottom).getVisibility());
    }

    @Test
    @Config(qualifiers = "ko-rKR-w390dp-h840dp-port")
    public void portraitFullWidth() throws Exception {
        chat.view.findViewById(R.id.calendar).performClick();
        SessionDrawer drawer = a.drawer;
        drawer.measure(
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(390), View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(a.theme.dp(790), View.MeasureSpec.EXACTLY));
        assertEquals(drawer.getMeasuredWidth(), drawer.panel.getMeasuredWidth());
        assertEquals(
                Gravity.RIGHT, ((FrameLayout.LayoutParams) drawer.panel.getLayoutParams()).gravity);
        a.onBackPressed();
        assertNull(a.drawer);
    }
}
