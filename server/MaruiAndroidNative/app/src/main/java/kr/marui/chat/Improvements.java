package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.view.Gravity;
import android.view.View;
import android.widget.*;

import org.json.JSONObject;

final class Improvements {
    static final String URL = "/v1/improvements";
    private static String titleOf(JSONObject item) {
        String value = str(item, "title");
        if (!value.isEmpty()) return value;
        String content = str(item, "content");
        return content.substring(0, Math.min(content.length(), 50));
    }
    private final Page list;
    private final MainActivity a;
    private final Gateway api;
    private int generation;

    Improvements(MainActivity activity) {
        a = activity;
        api = a.api;
        list = new Page(a, "개선 요구사항");
    }

    void refresh() {
        generation++;
        list.load(
                () -> api.get(URL),
                data -> {
                    list.bar("", this::refresh, () -> compose(null))
                            .findViewById(R.id.newItem).setContentDescription("개선 요구 작성");
                    if (arr(data, "items").length() == 0) list.text("아직 등록된 개선 요구사항이 없습니다.");
                    append(data);
                    list.page.<ScrollView>findViewById(R.id.scroll).scrollTo(0, 0);
                });
    }

    private void append(JSONObject data) {
        for (JSONObject item : rows(data, "items")) {
            String title = titleOf(item);
            LinearLayout card = list.card();
            TextView label = new TextView(a);
            label.setText(title);
            card.addView(label);
            LinearLayout actions = new LinearLayout(a);
            actions.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
            card.addView(actions, new LinearLayout.LayoutParams(-1, -2));
            icon(actions, R.drawable.ic_pencil, title + " 편집", () -> compose(item));
            icon(actions, R.drawable.ic_remove_item, title + " 삭제", () ->
                    Page.confirm(a, "‘" + title + "’ 개선 요구사항을 삭제할까요?", "삭제", () ->
                            list.save(() -> api.delete(URL + "/" + item.optLong("id")), ignored -> refresh())));
            a.theme.paint(card);
        }
        long before = data.optLong("next_before");
        if (before > 0) {
            View more = list.row("더 보기", null);
            more.setOnClickListener(
                    v -> {
                        int current = generation;
                        v.setEnabled(false);
                        a.run(
                                () -> api.get(URL + "?before=" + before),
                                page -> {
                                    if (current != generation || !list.open()) return;
                                    list.body.removeView(v);
                                    append(page);
                                },
                                error -> {
                                    if (current != generation || !list.open()) return;
                                    v.setEnabled(true);
                                    a.notice(a.error(error));
                                });
                    });
        }
    }

    private void icon(LinearLayout host, int drawable, String label, Runnable action) {
        ImageButton button = new ImageButton(a);
        button.setBackground(null);
        button.setImageResource(drawable);
        button.setContentDescription(label);
        button.setColorFilter(drawable == R.drawable.ic_remove_item ? a.theme.red : a.theme.text);
        button.setOnClickListener(v -> action.run());
        host.addView(button, new LinearLayout.LayoutParams(a.theme.dp(44), a.theme.dp(44)));
    }

    private void compose(JSONObject item) {
        Page form = new Page(a, item == null ? "개선 요구 작성" : "개선 요구 편집");
        form.text("다른 사용자도 편집하고 삭제할 수 있습니다. 개인정보나 키는 적지 마세요.");
        EditText subject = form.input("제목", item == null ? "" : titleOf(item), 50);
        subject.setSingleLine();
        subject.setHint("최대 50자");
        EditText field = form.input("내용", item == null ? "" : str(item, "content"), 1000);
        field.setId(View.generateViewId());
        field.setMinLines(4);
        field.setHint("어떤 점이 불편했나요? 어떻게 바뀌면 좋을까요?");
        subject.requestFocus();
        form.action("취소", form::close);
        form.action(
                item == null ? "등록" : "저장",
                new Runnable() {
                    String previous, requestId;

                    public void run() {
                        String title = subject.getText().toString().trim();
                        String content = field.getText().toString().trim();
                        if (title.isEmpty() || content.isEmpty()) {
                            (title.isEmpty() ? subject : field).setError("제목과 내용을 입력하세요.");
                            return;
                        }
                        String draft = title + "\n" + content;
                        if (!draft.equals(previous)) requestId = uid();
                        previous = draft;
                        JSONObject body = obj("title", title, "content", content);
                        if (item == null) set(body, "request_id", requestId);
                        form.save(
                                () -> item == null ? api.post(URL, body) : api.put(URL + "/" + item.optLong("id"), body),
                                saved -> {
                                    if (saved.optLong("id") <= 0) {
                                        a.notice("등록 결과를 확인하지 못했습니다.");
                                        return;
                                    }
                                    form.close();
                                    if (list.open()) refresh();
                                });
                    }
                });
    }
}
