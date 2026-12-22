package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.widget.*;

import org.json.*;

import java.time.Instant;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.*;

final class ModelUsage {
    private final MainActivity a;
    private final Page page;
    private boolean used;

    ModelUsage(MainActivity a) {
        this.a = a;
        page = new Page(a, "모델 한도");
    }

    void show() {
        page.load(
                () -> a.api.get("/v1/backend-usage"),
                data -> {
                    page.text("이 키로 연결된 계정의 한도입니다. 같은 그룹의 모델은 한도를 공유합니다.");
                    Switch mode = page.toggle(used ? "사용량" : "잔여량", used, null);
                    mode.setContentDescription("사용량 보기");
                    List<Runnable> values = new ArrayList<>();
                    if (rows(data, "data").isEmpty()) page.text("연결된 백엔드가 없습니다.");
                    long checked = Long.MAX_VALUE;
                    for (JSONObject item : rows(data, "data")) {
                        String id = str(item, "provider");
                        page.heading(backend(id));
                        if (rows(item, "rows").isEmpty()) {
                            page.text(
                                    id.equals("claude")
                                            ? "Claude가 응답에 한도 정보를 제공하면 표시됩니다."
                                            : "현재 한도를 조회할 수 없습니다.");
                            continue;
                        }
                        if (item.optLong("checked_at") > 0)
                            checked = Math.min(checked, item.optLong("checked_at"));
                        String group = "";
                        for (JSONObject row : rows(item, "rows")) {
                            if (!group.equals(str(row, "group"))) {
                                group = str(row, "group");
                                page.heading(group);
                            }
                            TextView line = page.text("");
                            ProgressBar bar = page.add(R.layout.item_usage_bar);
                            bar.setProgressTintList(
                                    android.content.res.ColorStateList.valueOf(a.theme.accent));
                            Runnable render =
                                    () -> {
                                        double remaining = row.optDouble("remaining", 0);
                                        int value =
                                                (int)
                                                        Math.round(
                                                                (used ? 100 - remaining : remaining)
                                                                        * 10);
                                        String reset =
                                                row.optLong("reset") > 0
                                                        ? " · "
                                                                + date(
                                                                        row.optLong("reset"),
                                                                        "M/d HH:mm")
                                                                + " 초기화"
                                                        : "";
                                        line.setText(
                                                a.getString(
                                                        R.string.usage_line,
                                                        str(row, "window"),
                                                        value / 10.0,
                                                        reset));
                                        bar.setProgress(value);
                                    };
                            values.add(render);
                            render.run();
                        }
                    }
                    if (checked != Long.MAX_VALUE)
                        page.text(a.getString(R.string.usage_checked, date(checked, "HH:mm:ss")));
                    mode.setOnCheckedChangeListener(
                            (v, on) -> {
                                used = on;
                                mode.setText(on ? "사용량" : "잔여량");
                                values.forEach(Runnable::run);
                            });
                    page.action("새로고침", this::show);
                });
    }

    String date(long seconds, String pattern) {
        return DateTimeFormatter.ofPattern(pattern, Locale.KOREA)
                .withZone(ZoneId.systemDefault())
                .format(Instant.ofEpochSecond(seconds));
    }
}
