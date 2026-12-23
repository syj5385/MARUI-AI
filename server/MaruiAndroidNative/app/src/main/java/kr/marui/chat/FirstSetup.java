package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.text.*;
import android.view.*;
import android.widget.*;
import org.json.*;

final class FirstSetup {
    static final String PATH = "/v1/settings/first-setup";
    static final String ID = "first-setup";
    static final String[] KEYS = {"name", "address", "personality"};
    static final String[] LABELS = {"저의 이름", "사용자의 이름", "저의 말투 및 성격"};

    static void show(Chat c, JSONObject data) {
        if (!data.has("defaults") && !data.has("reply")) return;
        c.transcript.upsert(obj("turn_id", ID, "status", "completed", "setup", data), true);
        c.controls();
    }

    static void bind(Chat c, LinearLayout box, JSONObject data) {
        MainActivity a = c.a;
        box.removeAllViews();
        box.setOrientation(LinearLayout.VERTICAL);
        int pad = a.theme.dp(14);
        box.setPadding(pad, pad, pad, pad);
        box.setTag(data.has("reply") ? "" : "card");
        box.setBackground(null);
        a.theme.paint(box);
        if (data.has("reply")) {
            c.transcript.label(box, str(data, "reply"));
            return;
        }
        c.transcript.label(box, "안녕하세요, 아래 내용을 알려주세요.").setTypeface(null, android.graphics.Typeface.BOLD);
        c.transcript.label(box, "빈칸은 기본값으로 저장해요. 다음에 하기를 누르면 모두 기본값으로 시작해요.");
        for (int i = 0; i < KEYS.length; i++) {
            String key = KEYS[i];
            TextView label = c.transcript.label(box, LABELS[i]);
            EditText field = new EditText(a);
            field.setId(View.generateViewId());
            label.setLabelFor(field.getId());
            field.setTag("field");
            field.setSingleLine();
            field.setFilters(new InputFilter[] {new InputFilter.LengthFilter(300)});
            field.setHint(str(child(data, "defaults"), key));
            field.setText(str(data, key));
            field.setEnabled(!data.optBoolean("saving"));
            field.setPadding(pad, pad / 2, pad, pad / 2);
            field.setMinHeight(a.theme.dp(46));
            field.addTextChangedListener(new TextWatcher() {
                public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
                public void onTextChanged(CharSequence s, int start, int before, int count) {}
                public void afterTextChanged(Editable s) { set(data, key, s.toString()); }
            });
            box.addView(field, -1, -2);
            a.theme.paint(field);
            field.setTextSize(a.theme.cardFont);
        }
        if (data.has("error")) c.transcript.label(box, str(data, "error"));
        LinearLayout actions = new LinearLayout(a);
        actions.setGravity(Gravity.END);
        box.addView(actions, -1, -2);
        c.button(actions, "다음에 하기", () -> save(c, data, true)).setEnabled(!data.optBoolean("saving"));
        c.button(actions, "제출", () -> save(c, data, false)).setEnabled(!data.optBoolean("saving"));
    }

    private static void save(Chat c, JSONObject data, boolean later) {
        if (data.optBoolean("saving")) return;
        JSONObject body = later ? obj("later", true) : pick(data, "name address personality");
        if (!c.sid().isEmpty()) set(body, "session_id", c.sid());
        set(data, "saving", true);
        data.remove("error");
        show(c, data);
        MainActivity a = c.a;
        Gateway api = a.api;
        a.run(() -> api.post(PATH, body), result -> {
            if (a.api != api) return;
            a.general.remove("first_setup");
            for (Chat pane : new Chat[] {a.primary, a.secondary}) {
                if (pane == null) continue;
                Transcript t = pane.transcript;
                int i = t.find(ID);
                if (i < 0 || !child(t.items.get(i), "setup").has("defaults")) continue;
                if (pane == c) show(c, obj("reply", str(result, "reply", "다른 대화에서 이미 설정을 마쳤어요.")));
                else {
                    t.items.remove(i);
                    t.notifyItemRemoved(i);
                    pane.controls();
                }
            }
        }, error -> {
            int i = c.transcript.find(ID);
            if (i < 0 || child(c.transcript.items.get(i), "setup") != data) return;
            set(data, "saving", false);
            set(data, "error", a.error(error) + " 다시 시도해 주세요.");
            show(c, data);
        });
    }
}
