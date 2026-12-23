package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.view.View;
import android.widget.*;

import org.json.JSONObject;

import java.time.*;
import java.time.format.DateTimeFormatter;

final class Improvements {
    static final String URL = "/v1/improvements";
    private static final DateTimeFormatter TIME =
            DateTimeFormatter.ofPattern("yyyy.MM.dd HH:mm").withZone(ZoneId.of("Asia/Seoul"));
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
                    list.bar("최신순", this::refresh, null);
                    list.action("개선 요구 작성", this::compose);
                    if (arr(data, "items").length() == 0) list.text("아직 등록된 개선 요구사항이 없습니다.");
                    append(data);
                    list.page.<ScrollView>findViewById(R.id.scroll).scrollTo(0, 0);
                });
    }

    private void append(JSONObject data) {
        for (JSONObject item : rows(data, "items")) {
            String time = TIME.format(Instant.ofEpochSecond(item.optLong("created_at")));
            list.row(str(item, "content"), "#" + item.optLong("id") + "  ·  " + time, null);
            View line = new View(a);
            line.setBackgroundColor(a.theme.border);
            list.body.addView(line, new LinearLayout.LayoutParams(-1, 1));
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

    private void compose() {
        Page form = new Page(a, "개선 요구 작성");
        form.text("모든 Gateway 키 사용자가 볼 수 있습니다. 개인정보나 키는 적지 마세요.");
        EditText field = form.input("개선할 점", "", 1000);
        field.setMinLines(4);
        field.setHint("어떤 점이 불편했나요? 어떻게 바뀌면 좋을까요?");
        field.requestFocus();
        form.action("취소", form::close);
        form.action(
                "등록",
                new Runnable() {
                    String previous, requestId;

                    public void run() {
                        String content = field.getText().toString().trim();
                        if (content.isEmpty()) {
                            field.setError("개선할 점을 입력하세요.");
                            return;
                        }
                        if (!content.equals(previous)) requestId = uid();
                        previous = content;
                        JSONObject body = obj("content", content, "request_id", requestId);
                        form.save(
                                () -> api.post(URL, body),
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
