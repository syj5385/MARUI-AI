package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.app.*;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.util.*;

final class Automation {
    final Chat c;
    final MainActivity a;
    final Gateway api;

    Automation(Chat c) {
        this.c = c;
        a = c.a;
        api = a.api;
    }

    void menu() {
        Page p = new Page(a, "예약 및 자동 메시지");
        p.row("예약 관리", () -> list(""));
        p.row("AI 자율 발화", () -> preferences(true));
        p.row("알림 및 실행", () -> preferences(false));
        p.row("실행 기록", () -> history("all", 0));
    }

    void preferences(boolean ai) {
        Page p = new Page(a, ai ? "AI 자율 발화" : "알림 및 실행");
        p.load(
                () -> child(api.get(A + "/overview"), "settings"),
                settings -> {
                    p.text(
                            ai
                                    ? "Instant에서만 동작합니다. 모델 사용량이 발생할 수 있습니다. 시간은 한국 기준입니다."
                                    : "모든 시간은 한국 기준입니다. 앱 알림은 이 기기에서 따로 설정합니다.");
                    String spec =
                            ai
                                    ? "proactive Instant에서 AI 자율 발화 허용|start 허용 시작|end 허용"
                                            + " 종료|maximum 하루 최대 횟수|gap 최소 간격 (분)|interval 판단 주기"
                                            + " (분)|recent 최근 대화 활용|memory 장기기억 활용|wait_reply 미응답 시"
                                            + " 추가 발화 중지"
                                    : "enabled 예약 메시지 사용|chat 대화에서 예약 관리 허용|quiet 방해 금지"
                                          + " 사용|quiet_start 방해 금지 시작|quiet_end 방해 금지 종료|exception"
                                          + " 직접 예약한 알림은 예외|missed 놓친 예약 처리|retries 실행 전 오류 재시도"
                                          + " 횟수|retention 실행 기록 보관 기간 (일)|push 이 기기에서 앱 알림"
                                          + " 설정|sound 알림 소리|preview 내용 미리보기|skip_open 확인한 메시지 알림"
                                          + " 생략|failure 실패 알림";
                    Map<String, EditText> inputs = new LinkedHashMap<>();
                    Map<String, CompoundButton> flags = new LinkedHashMap<>();
                    String[] missed = {str(settings, "missed")};
                    for (String entry : spec.split("\\|")) {
                        String key = entry.split(" ")[0], label = entry.substring(key.length() + 1);
                        if (key.equals("missed")) {
                            List<String> options = Arrays.asList("hour", "latest", "skip");
                            p.select(
                                    label,
                                    Arrays.asList("1시간 이내 한 번 실행", "복구 시 한 번 실행", "건너뛰기"),
                                    options.indexOf(missed[0]),
                                    i -> missed[0] = options.get(i));
                        } else if (key.equals("push"))
                            p.row(
                                    label,
                                    () -> {
                                        Page n = new Page(a, label);
                                        n.text(MessageService.enabled(a) ? "수신 중" : "꺼짐");
                                        n.row(
                                                "켜기",
                                                () -> {
                                                    a.alerts(true);
                                                    n.close();
                                                });
                                        n.row(
                                                "끄기",
                                                () -> {
                                                    a.alerts(false);
                                                    n.close();
                                                });
                                    });
                        else if (settings.opt(key) instanceof Boolean)
                            flags.put(
                                    key,
                                    key.equals("proactive")
                                            ? p.toggle(label, settings.optBoolean(key), null)
                                            : p.check(label, settings.optBoolean(key), null));
                        else
                            inputs.put(
                                    key,
                                    p.inline(
                                            label,
                                            str(settings, key),
                                            settings.opt(key) instanceof Number));
                    }
                    if (ai) {
                        p.heading("자율 발화 지침");
                        TextView note = p.text(Markdown.display(str(settings, "guidance")));
                        p.row(
                                "지침 편집",
                                () ->
                                        Page.edit(
                                                a,
                                                "자율 발화 지침",
                                                str(settings, "guidance"),
                                                2000,
                                                (editor, s) ->
                                                        editor.save(
                                                                () ->
                                                                        api.put(
                                                                                A
                                                                                        + "/settings/guidance",
                                                                                obj("guidance", s)),
                                                                r -> {
                                                                    try {
                                                                        settings.put("guidance", s);
                                                                    } catch (Exception ignored) {
                                                                    }
                                                                    note.setText(
                                                                            Markdown.display(s));
                                                                    editor.close();
                                                                })));
                    }
                    p.action(
                            "저장",
                            () -> {
                                try {
                                    JSONObject next = new JSONObject(settings.toString());
                                    for (String k : flags.keySet())
                                        next.put(k, flags.get(k).isChecked());
                                    for (String k : inputs.keySet()) {
                                        String value = inputs.get(k).getText().toString();
                                        if (settings.opt(k) instanceof Number)
                                            next.put(k, Integer.parseInt(value));
                                        else next.put(k, value);
                                    }
                                    next.put("missed", missed[0]);
                                    p.save(
                                            () -> api.put(A + "/settings?keep_web_push=true", next),
                                            r -> {
                                                p.close();
                                                a.notice("저장했습니다.");
                                            });
                                } catch (Exception e) {
                                    a.notice("시간과 숫자 입력을 확인하세요.");
                                }
                            });
                });
    }

    void list(String sid) {
        Page p = new Page(a, "예약 관리");
        String path = S + "/" + sid + "/schedules";
        p.load(
                () -> api.get(sid.isEmpty() ? A + "/overview" : path),
                result -> {
                    if (!sid.isEmpty()) {
                        JSONObject channel = child(result, "channel");
                        CheckBox enabled = p.check("예약 사용", channel.optBoolean("enabled"), null),
                                push = p.check("푸시 허용", channel.optBoolean("push"), null);
                        CompoundButton.OnCheckedChangeListener listener =
                                (button, value) -> {
                                    JSONObject change =
                                            obj(
                                                    "enabled",
                                                    enabled.isChecked(),
                                                    "push",
                                                    push.isChecked());
                                    p.save(() -> api.put(path, change), r -> a.notice("저장했습니다."));
                                };
                        enabled.setOnCheckedChangeListener(listener);
                        push.setOnCheckedChangeListener(listener);
                        EditText field = p.input("말로 예약하기", "", 2000);
                        p.action(
                                p.body,
                                "요청",
                                () -> {
                                    String text = field.getText().toString().trim();
                                    if (!text.isEmpty())
                                        p.save(
                                                () ->
                                                        api.post(
                                                                path + "/command",
                                                                obj("text", text)),
                                                r -> {
                                                    a.notice(str(r, "message"));
                                                    p.close();
                                                    list(sid);
                                                });
                                });
                    }
                    p.row("＋ 예약 추가", () -> edit(sid, null, p));
                    if (arr(result, "data").length() == 0) p.text("등록된 예약이 없습니다.");
                    for (JSONObject item : rows(result, "data")) {
                        String name = str(item, "title"),
                                when =
                                        str(item, "status").equals("paused")
                                                ? "일시정지"
                                                : Transcript.time(str(item, "next_run_at"));
                        p.row(
                                name,
                                when + " · " + str(item, "repeat_label", "한 번"),
                                () -> {
                                    Page detail = new Page(a, name);
                                    detail.text(str(item, "content"));
                                    detail.text(when);
                                    detail.row(
                                            "수정",
                                            () -> {
                                                detail.close();
                                                edit(sid, item, p);
                                            });
                                    String toggle =
                                            str(item, "status").equals("paused")
                                                    ? "resume"
                                                    : "pause";
                                    for (String verb : new String[] {toggle, "run", "delete"}) {
                                        String label =
                                                switch (verb) {
                                                    case "resume" -> "재개";
                                                    case "pause" -> "일시정지";
                                                    case "run" -> "지금 실행";
                                                    default -> "삭제";
                                                };
                                        String route =
                                                S
                                                        + "/"
                                                        + session(item)
                                                        + "/schedules/"
                                                        + str(item, "schedule_id")
                                                        + "/"
                                                        + verb;
                                        String key = verb.equals("run") ? uid() : null;
                                        detail.row(
                                                label,
                                                () ->
                                                        Page.confirm(
                                                                a,
                                                                name + " · " + label + "할까요?",
                                                                label,
                                                                () ->
                                                                        detail.save(
                                                                                () ->
                                                                                        api.request(
                                                                                                route,
                                                                                                "POST",
                                                                                                null,
                                                                                                key),
                                                                                r -> {
                                                                                    detail.close();
                                                                                    p.close();
                                                                                    list(sid);
                                                                                })));
                                    }
                                });
                    }
                });
    }

    void edit(String sid, JSONObject item, Page parent) {
        edit(sid,item,parent,null,null);
    }

    void edit(String sid, JSONObject item, Page parent, String calendarAt, Runnable saved) {
        Page p = new Page(a, item == null ? "예약 추가" : "예약 수정");
        p.load(
                () -> api.get(A + "/overview"),
                all -> {
                    List<String> names = new ArrayList<>(), ids = new ArrayList<>();
                    for (JSONObject s : rows(all, "sessions"))
                        if (!str(s, "status").equals("closed")) {
                            names.add(title(s));
                            ids.add(session(s));
                        }
                    String[] target = {
                        item != null ? session(item) : sid.isEmpty() ? c.sid() : sid
                    };
                    if (!ids.contains(target[0]) && !ids.isEmpty()) target[0] = ids.get(0);
                    if (sid.isEmpty() && item == null)
                        p.select(
                                "대상 세션",
                                names,
                                ids.indexOf(target[0]),
                                i -> target[0] = ids.get(i));
                    p.text("예약은 별도 승인 없이 실행됩니다. 결과는 Instant에서 확인하세요.");
                    EditText name = p.input("예약 이름", str(item, "title"), 80);
                    String[] kind = {str(item, "kind", calendarAt==null?"message":"tool")};
                    List<String> types = Arrays.asList("message", "ai", "service", "tool");
                    p.select(
                            "실행 유형",
                            Arrays.asList("단순 메시지", "AI 작업", "서비스 실행", "도구 직접 실행"),
                            types.indexOf(kind[0]),
                            i -> kind[0] = types.get(i));
                    String[] model = {str(item, "model")}, service = {str(item, "service_id")};
                    List<String> models = new ArrayList<>();
                    models.add("세션 기본 모델");
                    for (JSONObject m : a.models)
                        if ("codex".equals(str(m, "backend"))) models.add(str(m, "id"));
                    p.select(
                            "AI 작업 모델",
                            models,
                            models.indexOf(model[0]),
                            i -> model[0] = i == 0 ? "" : models.get(i));
                    List<String> services = new ArrayList<>(), serviceIds = new ArrayList<>();
                    for (JSONObject s : rows(all, "services")) {
                        services.add(str(s, "display_name"));
                        serviceIds.add(str(s, "service_id"));
                    }
                    if (!serviceIds.isEmpty() && service[0].isEmpty())
                        service[0] = serviceIds.get(0);
                    p.select(
                            "실행할 서비스",
                            services,
                            serviceIds.indexOf(service[0]),
                            i -> service[0] = serviceIds.get(i));
                    String[] content = {str(item, "content")};
                    TextView preview = p.text(Markdown.display(content[0]));
                    p.row(
                            "보낼 메시지 또는 실행할 작업 편집",
                            () ->
                                    Page.edit(
                                            a,
                                            "예약 내용",
                                            content[0],
                                            4000,
                                            (editor, s) -> {
                                                content[0] = s;
                                                preview.setText(Markdown.display(s));
                                                editor.close();
                                            }));
                    JSONObject[] tool = {item == null ? null : item.optJSONObject("tool")};
                    String[] toolSid = {target[0]};
                    p.row(
                            "도구 직접 실행 설정",
                            () -> {
                                String selected = target[0];
                                Page tools = new Page(a, "도구 선택");
                                tools.load(
                                        () -> api.get(A + "/tools/" + selected),
                                        r -> {
                                            for (JSONObject value : rows(r, "data"))
                                                tools.row(
                                                        str(value, "name"),
                                                        str(value, "channel"),
                                                        () -> {
                                                            Page input =
                                                                    new Page(a, str(value, "name"));
                                                            input.text(str(value, "schema"));
                                                            input.text(
                                                                    "연결된 계정으로 별도 승인 없이 실행됩니다. 비밀번호나"
                                                                            + " 인증 키는 입력하지 마세요.");
                                                            EditText args =
                                                                    input.input(
                                                                            "입력값 (JSON)",
                                                                            "{}",
                                                                            32000);
                                                            CheckBox clock =
                                                                    input.check(
                                                                            "실행 시각을 입력값에 반영",
                                                                            false,
                                                                            null);
                                                            input.action(
                                                                    "적용",
                                                                    () -> {
                                                                        try {
                                                                            tool[0] =
                                                                                    obj(
                                                                                            "tool_id",
                                                                                            str(
                                                                                                    value,
                                                                                                    "tool_id"),
                                                                                            "version",
                                                                                            str(
                                                                                                    value,
                                                                                                    "version"),
                                                                                            "arguments",
                                                                                            new JSONObject(
                                                                                                    args.getText()
                                                                                                            .toString()),
                                                                                            "clock",
                                                                                            clock
                                                                                                    .isChecked());
                                                                            toolSid[0] = selected;
                                                                            input.close();
                                                                            tools.close();
                                                                        } catch (JSONException e) {
                                                                            a.notice(
                                                                                    "JSON 객체를"
                                                                                        + " 입력하세요.");
                                                                        }
                                                                    });
                                                        });
                                        });
                            });
                    String at =
                            str(
                                    item,
                                    "at",
                                    calendarAt!=null?calendarAt:LocalDateTime.now(ZoneId.of("Asia/Seoul"))
                                            .plusHours(1)
                                            .toString());
                    EditText date =
                            p.input(
                                    "첫 실행 기준 (한국 시간, YYYY-MM-DDTHH:mm)",
                                    at.substring(0, Math.min(16, at.length())),
                                    16);
                    List<String> repeats =
                            Arrays.asList(
                                    "once",
                                    "daily",
                                    "weekdays",
                                    "weekly",
                                    "monthly",
                                    "last",
                                    "custom",
                                    "interval");
                    String[] repeat = {str(item, "repeat", "once")};
                    p.select(
                            "반복",
                            Arrays.asList("한 번", "매일", "평일", "매주", "매월", "매월 말일", "요일 선택", "간격 반복"),
                            repeats.indexOf(repeat[0]),
                            i -> repeat[0] = repeats.get(i));
                    EditText interval =
                            p.input("반복 간격 (분)", str(item, "interval_minutes", "60"), 6);
                    List<CheckBox> days = new ArrayList<>();
                    String weeks = "월화수목금토일";
                    p.heading("요일 선택");
                    for (int i = 0; i < 7; i++)
                        days.add(
                                p.check(
                                        weeks.substring(i, i + 1),
                                        arr(item, "days").toString().contains("" + i),
                                        null));
                    EditText until = p.input("종료 시각 (선택)", str(item, "until"), 40),
                            limit = p.input("남은 실행 횟수 (선택)", str(item, "remaining"), 5);
                    p.action(
                            "저장",
                            () -> {
                                try {
                                    JSONObject spec =
                                            obj(
                                                    "kind",
                                                    kind[0],
                                                    "title",
                                                    name.getText().toString(),
                                                    "at",
                                                    LocalDateTime.parse(date.getText()).toString(),
                                                    "repeat",
                                                    repeat[0],
                                                    "content",
                                                    content[0]);
                                    if (kind[0].equals("ai") && !model[0].isEmpty())
                                        spec.put("model", model[0]);
                                    if (kind[0].equals("service"))
                                        spec.put("service_id", service[0]);
                                    if (kind[0].equals("tool")) {
                                        if (tool[0] == null || !toolSid[0].equals(target[0])) {
                                            a.notice("도구를 선택하세요.");
                                            return;
                                        }
                                        spec.put("tool", tool[0]).put("content", "");
                                    }
                                    if (repeat[0].equals("interval"))
                                        spec.put(
                                                "interval_minutes",
                                                Integer.parseInt(interval.getText().toString()));
                                    if (repeat[0].equals("custom")) {
                                        JSONArray selected = new JSONArray();
                                        for (int i = 0; i < 7; i++)
                                            if (days.get(i).isChecked()) selected.put(i);
                                        spec.put("days", selected);
                                    }
                                    if (!repeat[0].equals("once")) {
                                        if (until.length() > 0)
                                            spec.put("until", until.getText().toString());
                                        if (limit.length() > 0)
                                            spec.put(
                                                    "limit",
                                                    Integer.parseInt(limit.getText().toString()));
                                    }
                                    String url = S + "/" + target[0] + "/schedules";
                                    p.save(
                                            () ->
                                                    item == null
                                                            ? api.post(url, spec)
                                                            : api.put(
                                                                    url
                                                                            + "/"
                                                                            + str(
                                                                                    item,
                                                                                    "schedule_id"),
                                                                    spec),
                                            r -> {
                                                p.close();
                                                if(saved!=null){saved.run();return;}
                                                parent.close();
                                                list(sid);
                                            });
                                } catch (Exception e) {
                                    a.notice("날짜와 횟수를 확인하세요.");
                                }
                            });
                });
    }

    void history(String category, long before) {
        Page p = new Page(a, "실행 기록");
        p.load(
                () ->
                        api.get(
                                A
                                        + "/runs?category="
                                        + category
                                        + (before > 0 ? "&before=" + before : "")),
                result -> {
                    List<String> codes = Arrays.asList("all", "scheduled", "proactive", "failed");
                    p.select(
                            "필터",
                            Arrays.asList("전체", "예약", "자율 발화", "실패 및 재시도"),
                            codes.indexOf(category),
                            i -> {
                                p.close();
                                history(codes.get(i), 0);
                            });
                    List<JSONObject> runs = rows(result, "data");
                    if (runs.isEmpty()) p.text("실행 기록이 없습니다.");
                    for (JSONObject r : runs) {
                        JSONObject occurrence = child(r, "occurrence");
                        p.row(
                                str(r, "title", str(occurrence, "name", str(r, "kind"))),
                                str(r, "status") + " · " + str(r, "detail"),
                                null);
                        if (str(occurrence, "delivery").equals("failed"))
                            p.row(
                                    "Instant에 결과만 다시 전달",
                                    () ->
                                            p.save(
                                                    () ->
                                                            api.post(
                                                                    A
                                                                            + "/occurrences/"
                                                                            + str(occurrence, "id")
                                                                            + "/deliver",
                                                                    null),
                                                    x -> {
                                                        p.close();
                                                        history(category, 0);
                                                    }));
                    }
                    if (runs.size() == 100)
                        p.row("더 보기", () -> history(category, runs.get(99).optLong("id")));
                    p.action(
                                    "실행 기록 전체 삭제",
                                    () ->
                                            Page.confirm(
                                                    a,
                                                    "모든 세션의 실행 기록을 영구 삭제할까요? 예약과 대화 메시지는 유지됩니다.",
                                                    "삭제",
                                                    () ->
                                                            p.save(
                                                                    () -> api.delete(A + "/runs"),
                                                                    r -> p.close())))
                            .setTextColor(a.theme.red);
                });
    }
}
