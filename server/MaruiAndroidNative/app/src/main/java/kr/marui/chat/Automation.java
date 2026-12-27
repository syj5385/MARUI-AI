package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.app.*;
import android.view.View;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.util.*;
import java.util.function.BiConsumer;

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
        LinearLayout box = p.cardList();
        p.cardRow(box, "예약 관리", () -> list(""));
        p.cardRow(box, "AI 자율 발화", () -> preferences(Section.AI));
        p.cardRow(box, "실행 설정", () -> preferences(Section.EXECUTION));
        p.cardRow(box, "예약 실행 내역", () -> new ResultCenter(c).list());
        p.cardRow(box, "Gateway 실행 기록", () -> history("all", 0));
    }

    enum Section {
        AI("AI 자율 발화",
                "Instant에서만 동작합니다. 판단 시 모델 사용량이 발생할 수 있습니다. 시간은 한국 기준입니다.",
                "proactive Instant에서 AI 자율 발화 허용|start 허용 시작|end 허용 종료"
                        + "|maximum 하루 최대 횟수|gap 최소 간격 (분)|interval 판단 주기 (분)"
                        + "|recent 최근 대화 활용|memory 장기기억 활용|wait_reply 미응답 시 추가 발화 중지"),
        EXECUTION("실행 설정",
                "예약 메시지의 실행과 기록 보관 방식을 설정합니다.",
                "enabled 예약 메시지 사용|chat 대화에서 예약 관리 허용|missed 놓친 예약 처리"
                        + "|retries 실행 전 오류 재시도 횟수|retention 실행 기록 보관 기간 (일)");

        final String title, description, fields;

        Section(String title, String description, String fields) {
            this.title = title;
            this.description = description;
            this.fields = fields;
        }
    }

    void preferences(Section section) {
        Page p = new Page(a, section.title);
        p.load(
                () -> child(api.get(A + "/overview"), "settings"),
                settings -> {
                    p.text(section.description);
                    Map<String, EditText> inputs = new LinkedHashMap<>();
                    Map<String, CompoundButton> flags = new LinkedHashMap<>();
                    String[] missed = {str(settings, "missed")};
                    for (String entry : section.fields.split("\\|")) {
                        String key = entry.split(" ")[0], label = entry.substring(key.length() + 1);
                        if (key.equals("missed")) {
                            List<String> options = Arrays.asList("hour", "latest", "skip");
                            p.select(
                                    label,
                                    Arrays.asList("1시간 이내 한 번 실행", "복구 시 한 번 실행", "건너뛰기"),
                                    options.indexOf(missed[0]),
                                    i -> missed[0] = options.get(i));
                        } else if (settings.opt(key) instanceof Boolean)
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
                    if (section == Section.AI) {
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
                    saveOptions(p, settings, flags, inputs, section == Section.EXECUTION ? missed : null);
                });
    }

    private void saveOptions(Page p, JSONObject settings, Map<String, CompoundButton> flags,
            Map<String, EditText> inputs, String[] missed) {
        p.action("저장", () -> {
            try {
                JSONObject next = new JSONObject(settings.toString());
                for (String key : flags.keySet()) next.put(key, flags.get(key).isChecked());
                for (String key : inputs.keySet()) {
                    String value = inputs.get(key).getText().toString();
                    if (settings.opt(key) instanceof Number) next.put(key, Integer.parseInt(value));
                    else next.put(key, value);
                }
                if (missed != null) next.put("missed", missed[0]);
                p.save(() -> api.put(A + "/settings?keep_web_push=true", next), r -> {
                    p.close();
                    a.notice("저장했습니다.");
                });
            } catch (Exception e) {
                a.notice("시간과 숫자 입력을 확인하세요.");
            }
        });
    }

    private void deviceSettings(Runnable onChanged) {
        Page n = new Page(a, "이 기기에서 앱 알림 설정");
        LinearLayout card = n.card();
        TextView status = new TextView(a);
        status.setTag("heading");
        status.setText(Delivery.status(a));
        card.addView(status);
        TextView sub = new TextView(a);
        sub.setTag("muted");
        sub.setText("FCM 등록 전에는 약 20초마다 서버를 확인합니다.");
        sub.setPadding(0, n.t.dp(4), 0, n.t.dp(10));
        card.addView(sub);
        boolean current = MessageService.enabled(a);
        boolean[] syncing = {false};
        Switch[] masterRef = new Switch[1];
        Button[] testBtnRef = new Button[1];
        masterRef[0] = n.cardSwitch(card, "이 기기에서 앱 알림 받기", current, on -> {
            if (syncing[0]) return;
            a.alerts(on);
            boolean actual = MessageService.enabled(a);
            status.setText(Delivery.status(a));
            if (testBtnRef[0] != null)
                testBtnRef[0].setVisibility(Delivery.registered(a) ? View.VISIBLE : View.GONE);
            if (actual != on) {
                syncing[0] = true;
                masterRef[0].setChecked(actual);
                syncing[0] = false;
            }
            if (onChanged != null) onChanged.run();
        });
        masterRef[0].setContentDescription("이 기기에서 앱 알림 받기");
        Button testBtn = n.action(card, "테스트 알림 보내기", () -> Delivery.test(a));
        testBtn.setTag("primary");
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-1, -2);
        blp.topMargin = n.t.dp(12);
        testBtn.setLayoutParams(blp);
        testBtn.setVisibility(Delivery.registered(a) ? View.VISIBLE : View.GONE);
        testBtnRef[0] = testBtn;
        n.t.paint(card);
        if (onChanged != null)
            n.dialog.setOnDismissListener(d -> {
                a.dialogs.remove(n.dialog);
                onChanged.run();
            });
    }

    private void hint(Page p, String text) {
        TextView note = p.text(text);
        note.setTag("small");
        p.t.paint(note);
        note.setPadding(p.t.dp(4), 0, 0, p.t.dp(10));
    }

    void notifications() {
        Page p = new Page(a, "알림 설정");
        p.load(() -> child(api.get(A + "/overview"), "settings"), settings -> {
            Map<String, EditText> inputs = new LinkedHashMap<>();
            Map<String, CompoundButton> flags = new LinkedHashMap<>();
            boolean[] ready = {false};
            boolean[] pending = {false};
            Runnable[] autoSaveRef = new Runnable[1];
            autoSaveRef[0] =
                    () -> {
                        if (!ready[0]) return;
                        if (p.saving) {
                            pending[0] = true;
                            return;
                        }
                        pending[0] = false;
                        try {
                            JSONObject next = new JSONObject(settings.toString());
                            for (String key : flags.keySet())
                                next.put(key, flags.get(key).isChecked());
                            for (String key : inputs.keySet()) {
                                String value = inputs.get(key).getText().toString();
                                if (settings.opt(key) instanceof Number)
                                    next.put(key, Integer.parseInt(value));
                                else next.put(key, value);
                            }
                            p.save(
                                    () -> api.put(A + "/settings?keep_web_push=true", next),
                                    r -> {
                                        if (pending[0]) autoSaveRef[0].run();
                                        else a.notice("저장했습니다.");
                                    });
                        } catch (Exception e) {
                            a.notice("시간과 숫자 입력을 확인하세요.");
                        }
                    };
            Runnable autoSave = autoSaveRef[0];
            LinearLayout[] activeCard = {null};
            BiConsumer<String, String> option = (key, label) -> {
                if (settings.opt(key) instanceof Boolean)
                    flags.put(
                            key,
                            p.cardSwitch(
                                    activeCard[0],
                                    label,
                                    settings.optBoolean(key),
                                    on -> autoSave.run()));
            };

            p.sectionLabel("알림 수신");
            LinearLayout deviceCard = p.cardList();
            View[] deviceRowRef = new View[1];
            Runnable refreshDeviceRow = () -> {
                if (deviceRowRef[0] == null) return;
                TextView badge = deviceRowRef[0].findViewById(R.id.detail);
                if (badge != null) {
                    badge.setText(Delivery.registered(a) ? "FCM 등록됨" : Delivery.status(a));
                    badge.setVisibility(View.VISIBLE);
                }
            };
            deviceRowRef[0] =
                    p.cardRow(
                            deviceCard,
                            "이 기기에서 앱 알림 설정",
                            "",
                            Delivery.registered(a) ? "FCM 등록됨" : Delivery.status(a),
                            Delivery.registered(a),
                            () -> deviceSettings(refreshDeviceRow));

            if (settings.has("notify_requested") || settings.has("notify_shared")
                    || settings.has("notify_schedule") || settings.has("notify_tool")
                    || settings.has("notify_direct") || settings.has("notify_approval") || settings.has("notify_ai")) {
                p.sectionLabel("Android 알림 종류");
                activeCard[0] = p.cardList();
                option.accept("notify_requested", "AI 직접 알림");
                option.accept("notify_shared", "친구 공유 대화");
                option.accept("notify_schedule", "일정 및 예약 메시지");
                option.accept("notify_tool", "예약 도구 실행 결과");
                option.accept("notify_direct", "즉시 실행 도구 결과");
                option.accept("notify_approval", "승인 요청");
                option.accept("notify_ai", "AI 자율 발화");
                if (settings.has("notify_ai") && !settings.optBoolean("proactive")) {
                    p.cardRow(
                            activeCard[0],
                            "AI 자율 발화 · 꺼짐",
                            "현재 꺼져 있음",
                            "켜러 가기 ›",
                            true,
                            () -> preferences(Section.AI));
                }
                hint(p, "같은 Gateway 키로 연결한 Android 기기에 즉시 적용됩니다.");
            }

            p.sectionLabel("소리와 미리보기");
            activeCard[0] = p.cardList();
            option.accept("sound", "알림 소리");
            option.accept("preview", "내용 미리보기");

            p.sectionLabel("알림 조건");
            activeCard[0] = p.cardList();
            option.accept("failure", "실패 알림 포함");
            option.accept("skip_open", "확인한 메시지 알림 생략");
            hint(p, "켜면 열어 둔 대화에 표시된 예약 결과와 자동 메시지는 읽음으로 처리돼 알림이 생략될 수 있습니다.");

            p.sectionLabel("방해 금지");
            LinearLayout quietCard = p.card();
            Switch quiet = p.toggle("방해 금지 사용", settings.optBoolean("quiet"), null);
            p.body.removeView(quiet);
            quietCard.addView(quiet);
            flags.put("quiet", quiet);
            int firstDetail = quietCard.getChildCount();
            TextView qHint = new TextView(a);
            qHint.setTag("small");
            qHint.setText("한국 시간 기준으로 예약 실행과 알림을 제한합니다.");
            qHint.setPadding(0, p.t.dp(4), 0, p.t.dp(6));
            quietCard.addView(qHint);
            EditText qStart = p.inline("시작 시간", str(settings, "quiet_start"), false);
            View qStartRow = (View) qStart.getParent();
            p.body.removeView(qStartRow);
            quietCard.addView(qStartRow);
            inputs.put("quiet_start", qStart);
            EditText qEnd = p.inline("종료 시간", str(settings, "quiet_end"), false);
            View qEndRow = (View) qEnd.getParent();
            p.body.removeView(qEndRow);
            quietCard.addView(qEndRow);
            inputs.put("quiet_end", qEnd);
            activeCard[0] = quietCard;
            option.accept("exception", "직접 예약한 작업과 알림 허용");
            TextView exHint = new TextView(a);
            exHint.setTag("small");
            exHint.setText("켜면 이 시간에도 직접 예약한 작업을 실행합니다. ‘확인한 메시지 알림 생략’은 그대로 적용됩니다.");
            exHint.setPadding(0, p.t.dp(4), 0, 0);
            quietCard.addView(exHint);
            p.t.paint(quietCard);
            Runnable showDetails = () -> {
                for (int i = firstDetail; i < quietCard.getChildCount(); i++)
                    quietCard.getChildAt(i).setVisibility(quiet.isChecked() ? View.VISIBLE : View.GONE);
            };
            quiet.setOnCheckedChangeListener(
                    (button, enabled) -> {
                        showDetails.run();
                        autoSave.run();
                    });
            showDetails.run();
            ready[0] = true;
            saveOptions(p, settings, flags, inputs, null);
        });
    }

    void list(String sid) {
        Page p = new Page(a, "예약 관리");
        loadList(p,sid,0);
    }

    void loadList(Page p,String sid,int selected) {
        String path = S + "/" + sid + "/schedules";
        MobileSchedules mobile = new MobileSchedules(c);
        p.load(
                () -> {
                    JSONObject remote = api.get(sid.isEmpty() ? A + "/overview" : path);
                    return android.util.Pair.create(remote, mobile.load(sid));
                },
                loaded -> {
                    JSONObject result=loaded.first;
                    if (!sid.isEmpty()) {
                        JSONObject channel = child(result, "channel");
                        Switch enabled = p.check("예약 사용", channel.optBoolean("enabled"), null),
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
                    p.row("＋ 예약 추가", () -> edit(sid, null, p,null,()->loadList(p,sid,0)));
                    int[] selection={selected};
                    LinearLayout filters=new LinearLayout(a);
                    p.body.addView(filters);

                    LinearLayout list = new LinearLayout(a);
                    list.setOrientation(LinearLayout.VERTICAL);
                    p.body.addView(list, LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
                    Runnable render=()->{
                        list.removeAllViews();
                        // Device provenance is kept outside server-provided JSON.
                        List<JSONObject> display = new ArrayList<>();
                        Map<JSONObject,JSONObject> local=new IdentityHashMap<>();
                        if (selection[0]!=2) display.addAll(rows(result,"data"));
                        if (selection[0]!=1) for (JSONObject job:loaded.second) {
                            JSONObject card=MobileSchedules.card(job);
                            local.put(card,job);
                            display.add(card);
                        }
                        display.sort(Comparator.comparingLong(Automation::nextMillis));
                        for(JSONObject row:display) {
                            if(local.containsKey(row))
                                ScheduleCards.device(c,list,local.get(row),p,sid,()->loadList(p,sid,selection[0]));
                            else ScheduleCards.add(c,list,row,p,sid);
                        }
                        if (display.isEmpty()) {
                            TextView empty=new TextView(a);
                            empty.setText("등록된 예약이 없습니다.");
                            list.addView(empty);
                            a.theme.paint(empty);
                        }
                    };
                    p.pillRow(filters,Arrays.asList("전체","Gateway","스마트폰"),selected,i->{
                        selection[0]=i;
                        render.run();
                    });
                    render.run();
                });
    }

    static long nextMillis(JSONObject item) {
        try { return Instant.parse(str(item,"next_run_at",str(item,"at"))).toEpochMilli(); }
        catch (DateTimeException ignored) { return Long.MAX_VALUE; }
    }

    static String toggle(JSONObject item) {
        return "paused".equals(str(item, "status")) ? "resume" : "pause";
    }

    static String actionLabel(String verb) {
        return switch (verb) {
            case "resume" -> "재개";
            case "pause" -> "일시정지";
            case "run" -> "지금 실행";
            case "delete" -> "삭제";
            default -> throw new IllegalArgumentException(verb);
        };
    }

    void confirmAction(JSONObject item, String verb, Runnable done) {
        String label = actionLabel(verb);
        String route = S + "/" + session(item) + "/schedules/" + str(item, "schedule_id") + "/" + verb;
        String key = verb.equals("run") ? uid() : null;
        Page prompt = new Page(a, "확인", Page.Size.COMPACT);
        prompt.text(str(item, "title") + " · " + label + "할까요?");
        prompt.action("취소", prompt::close);
        Button accept = prompt.action(label, () -> prompt.save(
                () -> api.request(route, "POST", null, key),
                result -> {
                    prompt.close();
                    if (verb.equals("run")) a.notice("실행 요청을 접수했습니다. 결과는 자명종의 예약 실행 내역에서 확인하세요.");
                    else ScheduleCards.refresh(a, session(item));
                    if (done != null) done.run();
                }));
        if (verb.equals("delete")) accept.setTextColor(a.theme.red);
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
                    if (item == null && !ids.contains(target[0]) && !ids.isEmpty()) target[0] = ids.get(0);
                    if (sid.isEmpty() && item == null)
                        p.select(
                                "대상 세션",
                                names,
                                ids.indexOf(target[0]),
                                i -> target[0] = ids.get(i));
                    p.text("예약은 별도 승인 없이 실행됩니다. 결과는 자명종의 예약 실행 내역에서 확인하세요.");
                    EditText name = p.input("예약 이름", str(item, "title"), 80);
                    boolean supportsAlerts = child(all, "settings").has("notify_requested");
                    boolean legacy = item != null && item.isNull("notify");
                    int[] alert = {legacy ? 0 : item == null || item.optBoolean("notify") ? 1 : 2};
                    if (supportsAlerts) {
                        int offset = legacy ? 0 : 1;
                        p.select("예약 결과 알림", legacy
                                        ? Arrays.asList("기존 종류별 설정 유지", "받기", "받지 않기")
                                        : Arrays.asList("받기", "받지 않기"),
                                alert[0] - offset, index -> alert[0] = index + offset);
                        hint(p, "새 예약은 기본으로 AI 직접 알림을 한 번 보냅니다. 받지 않기를 선택해도 예약 실행 내역에 결과가 남습니다.");
                    }
                    String[] kind = {str(item, "kind", calendarAt==null?"message":"tool")};
                    List<String> types = Arrays.asList("message", "ai", "service", "tool");
                    Dropdown typePicker=p.select(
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
                    TextView location=p.text("실행 위치 · Gateway");
                    EditText[] firstTime={null};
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
                                            List<String> kinds=MobileSchedules.available(arr(r,"device_tools"));
                                            if (item==null && calendarAt==null && !selected.isEmpty()) for (String type:kinds) {
                                                tools.row(MobileSchedules.label(type),"이 스마트폰 · 한 번 또는 매일",()->{
                                                    JSONObject seed=obj("kind",type,"session",selected,
                                                            "title",name.getText().toString().trim(),"goal",content[0],
                                                            "notify",alert[0]!=2);
                                                    try {
                                                        LocalDateTime entered=LocalDateTime.parse(firstTime[0].getText());
                                                        set(seed,"clock",entered.toLocalTime().toString());
                                                    } catch(DateTimeException invalid) {
                                                        a.notice("첫 실행 시각을 확인하세요.");
                                                        return;
                                                    }
                                                    tools.close();
                                                    new MobileSchedules(c).editor(p,seed,kinds,()->{
                                                        if (saved!=null) saved.run();
                                                        else if (parent!=null && parent.open()) loadList(parent,sid,0);
                                                        else list(sid);
                                                    });
                                                });
                                            }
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
                                                            Switch clock =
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
                                                                            typePicker.setSelection(types.indexOf("tool"));
                                                                            kind[0]="tool";
                                                                            location.setText("실행 위치 · Gateway · "+str(value,"name"));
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
                    firstTime[0]=date;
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
                    List<Switch> days = new ArrayList<>();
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
                                    if (supportsAlerts && alert[0] != 0) spec.put("notify", alert[0] == 1);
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
                                                if (item != null) ScheduleCards.refresh(a, target[0]);
                                                if (saved != null) saved.run();
                                                else if (parent != null) {
                                                    parent.close();
                                                    list(sid);
                                                }
                                            });
                                } catch (Exception e) {
                                    a.notice("날짜와 횟수를 확인하세요.");
                                }
                            });
                });
    }

    void history(String category, long before) {
        Page p = new Page(a, "Gateway 실행 기록");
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
                                    "예약 실행 내역에 결과만 다시 전달",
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
                                                    "Gateway의 모든 세션 실행 기록을 영구 삭제할까요? 예약과 대화 메시지는 유지됩니다.",
                                                    "삭제",
                                                    () ->
                                                            p.save(
                                                                    () -> api.delete(A + "/runs"),
                                                                    r -> p.close())))
                            .setTextColor(a.theme.red);
                });
    }
}
