package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.net.Uri;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;
import java.util.function.*;

final class Settings {
    final Chat c;
    final MainActivity a;
    final Gateway api;
    final Appearance t;
    final String managed = "/v1/managed-services";

    Settings(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
        t = a.theme;
    }

    void show() {
        Page p = new Page(a, "설정");
        p.page.findViewById(R.id.back).setVisibility(View.GONE);
        p.page.findViewById(R.id.pageTitle).setPadding(t.dp(16), 0, 0, 0);

        p.sectionLabel("세션 및 에이전트");
        LinearLayout sessionCard = p.cardList();
        p.cardRow(sessionCard, "일반 설정", () -> common(new Page(a, "일반 설정")));
        p.cardRow(sessionCard, "대화 세션", this::memory);
        p.cardRow(sessionCard, "예약 및 자동 메시지", () -> new Automation(c).menu());
        p.cardRow(sessionCard, "알림 설정", () -> new Automation(c).notifications());
        p.cardRow(sessionCard, "스마트폰 데이터", () -> new MobileSettings(c).show());
        p.cardRow(sessionCard, "서비스 세션", this::services);

        p.sectionLabel("화면 및 테마");
        LinearLayout displayCard = p.cardList();
        p.cardRow(displayCard, "일반 옵션", this::displayOptions);
        p.cardRow(displayCard, "글꼴", () -> new DisplaySettings(a).fonts(new Page(a, "글꼴")));
        p.cardRow(displayCard, "테마", () -> themes(new Page(a, "테마")));
        p.cardRow(displayCard, "앱 아이콘", () -> new DisplaySettings(a).icons(new Page(a, "앱 아이콘")));
        p.cardRow(displayCard, "채팅창", () -> cards(new Page(a, "채팅창")));

        Tools tools = new Tools(c);
        p.sectionLabel("Tool 및 Secret");
        LinearLayout toolCard = p.cardList();
        p.cardRow(toolCard, "스킬 라이브러리", tools::library);
        p.cardRow(toolCard, "Secret 및 Key", tools::vault);
        p.cardRow(toolCard, "Gateway SDK", tools::sdk);

        p.sectionLabel("실행 환경");
        LinearLayout runnerCard = p.cardList();
        p.cardRow(runnerCard, "Task Runner", tools::runner);
        p.cardRow(runnerCard, "Tool Runner", tools::slots);

        p.sectionLabel("친구 및 실험실");
        LinearLayout socialCard = p.cardList();
        FriendsPanel friendsPanel = new FriendsPanel(a);
        p.cardRow(socialCard, "친구 관리", friendsPanel::friends);
        p.cardRow(socialCard, "실험실", friendsPanel::lab);

        p.sectionLabel("지원 및 피드백");
        LinearLayout feedbackCard = p.cardList();
        p.cardRow(feedbackCard, "개선 요구사항", () -> new Improvements(a).refresh());

        LinearLayout bottomRow = new LinearLayout(a);
        bottomRow.setOrientation(LinearLayout.HORIZONTAL);
        bottomRow.setGravity(Gravity.CENTER_VERTICAL);
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, -2);
        rlp.topMargin = t.dp(14);
        rlp.bottomMargin = t.dp(8);
        p.body.addView(bottomRow, rlp);

        Button logout = p.action(bottomRow, a.getString(R.string.logout_text), a::confirmLogout);
        logout.setTag("danger");
        logout.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        logout.setPadding(t.dp(4), t.dp(10), t.dp(16), t.dp(10));
        logout.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
        t.paint(logout);
        logout.setTypeface(t.face, android.graphics.Typeface.BOLD);

        bottomRow.addView(new View(a), new LinearLayout.LayoutParams(0, 0, 1));

        TextView version = new TextView(a);
        version.setTag("muted");
        version.setText("v" + a.appVersion());
        version.setContentDescription("앱 업데이트 확인");
        version.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        version.setPadding(t.dp(8), t.dp(10), t.dp(4), t.dp(10));
        version.setOnClickListener(v -> a.updater.checkManual());
        bottomRow.addView(version, new LinearLayout.LayoutParams(-2, -2));
        t.paint(version);
        version.setTextSize(Math.max(12f, t.font * .82f));

        TextView credits = new TextView(a);
        credits.setTag("muted");
        credits.setText(
                a.getString(R.string.copyright_notice)
                        + "\n"
                        + a.getString(R.string.developer_credit));
        credits.setGravity(Gravity.CENTER_HORIZONTAL);
        credits.setLineSpacing(t.dp(3), 1.1f);
        LinearLayout.LayoutParams clp = new LinearLayout.LayoutParams(-1, -2);
        clp.topMargin = t.dp(10);
        clp.bottomMargin = t.dp(16);
        p.body.addView(credits, clp);
        t.paint(credits);
        credits.setTextSize(Math.max(11f, t.font * .75f));
    }

    private void displayOptions() {
        Page panel = new Page(a, "일반 옵션");
        LinearLayout fontCard = panel.card();
        LinearLayout header = new LinearLayout(a);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(a);
        title.setTag("heading");
        title.setText("화면 글자 크기");
        header.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        TextView badge = panel.badge(t.font + " px", false);
        header.addView(badge);
        fontCard.addView(header);

        View sliderWrap = a.getLayoutInflater().inflate(R.layout.item_slider, fontCard, false);
        sliderWrap.findViewById(R.id.label).setVisibility(View.GONE);
        sliderWrap.findViewById(R.id.value).setVisibility(View.GONE);
        SeekBar bar = sliderWrap.findViewById(R.id.slider);
        bar.setMax(22 - 14);
        bar.setProgress(t.font - 14);
        bar.setContentDescription("화면 글자 크기");
        fontCard.addView(sliderWrap);

        TextView preview = new TextView(a);
        preview.setTag("subtle");
        preview.setText("미리보기: 집사야, 오늘 일정과 가계부 내역을 깔끔하게 정리해 뒀어요!");
        preview.setPadding(t.dp(12), t.dp(12), t.dp(12), t.dp(12));
        LinearLayout.LayoutParams plp = new LinearLayout.LayoutParams(-1, -2);
        plp.topMargin = t.dp(8);
        plp.bottomMargin = t.dp(8);
        fontCard.addView(preview, plp);

        TextView note = new TextView(a);
        note.setTag("muted");
        note.setText("슬라이더를 움직이면 미리보기와 숫자가 바로 바뀝니다. 손을 떼면 전체 화면에 적용됩니다.");
        fontCard.addView(note);
        t.paint(fontCard);
        preview.setTextSize(t.font);

        boolean[] fontDragging = {false};
        bar.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    public void onStartTrackingTouch(SeekBar s) {
                        fontDragging[0] = true;
                    }

                    public void onProgressChanged(SeekBar s, int progress, boolean user) {
                        int size = 14 + progress;
                        badge.setText(size + " px");
                        preview.setTextSize(size);
                        if (user && !fontDragging[0]) saveSize("marui-font", size);
                    }

                    public void onStopTrackingTouch(SeekBar s) {
                        fontDragging[0] = false;
                        saveSize("marui-font", 14 + s.getProgress());
                    }
                });

        attachmentOptions(panel);
    }

    void attachmentOptions(Page panel) {
        LinearLayout attachCard = panel.card();
        LinearLayout header = new LinearLayout(a);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        TextView title = new TextView(a);
        title.setTag("heading");
        title.setText("메시지당 첨부 총용량");
        header.addView(title, new LinearLayout.LayoutParams(0, -2, 1));
        TextView badge = panel.badge(a.media.limit() + " MB", true);
        header.addView(badge);
        attachCard.addView(header);

        View sliderWrap = a.getLayoutInflater().inflate(R.layout.item_slider, attachCard, false);
        sliderWrap.findViewById(R.id.label).setVisibility(View.GONE);
        sliderWrap.findViewById(R.id.value).setVisibility(View.GONE);
        SeekBar bar = sliderWrap.findViewById(R.id.slider);
        bar.setMax(500 - 1);
        bar.setProgress(a.media.limit() - 1);
        bar.setContentDescription("메시지당 첨부 총용량");
        bar.setEnabled(false);
        attachCard.addView(sliderWrap);

        TextView note = new TextView(a);
        note.setTag("muted");
        note.setText("사진과 동영상을 포함한 한 메시지의 파일 크기 합계이며, 같은 키의 웹과 Android에 자동 저장됩니다.");
        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(-1, -2);
        nlp.topMargin = t.dp(6);
        attachCard.addView(note, nlp);
        t.paint(attachCard);

        Runnable commitLimit =
                () -> {
                    int value = 1 + bar.getProgress();
                    bar.setEnabled(false);
                    a.run(
                            () -> api.put(G + "/attachment-limit", obj(Media.LIMIT, value)),
                            data -> {
                                a.media.applyLimit(data);
                                bar.setProgress(a.media.limit() - 1);
                                badge.setText(a.media.limit() + " MB");
                                bar.setEnabled(true);
                                a.notice("저장했습니다.");
                            },
                            error -> {
                                bar.setProgress(a.media.limit() - 1);
                                badge.setText(a.media.limit() + " MB");
                                bar.setEnabled(true);
                                a.notice("저장하지 못했습니다. 다시 조절해 주세요.");
                            });
                };
        boolean[] attachDragging = {false};
        bar.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    public void onStartTrackingTouch(SeekBar s) {
                        attachDragging[0] = true;
                    }

                    public void onProgressChanged(SeekBar s, int progress, boolean user) {
                        badge.setText((1 + progress) + " MB");
                        if (user && !attachDragging[0]) commitLimit.run();
                    }

                    public void onStopTrackingTouch(SeekBar s) {
                        attachDragging[0] = false;
                        commitLimit.run();
                    }
                });

        a.run(
                () -> api.get(G),
                data -> {
                    a.media.applyLimit(data);
                    bar.setProgress(a.media.limit() - 1);
                    badge.setText(a.media.limit() + " MB");
                    bar.setEnabled(true);
                },
                error -> {
                    bar.setEnabled(true);
                    a.notice("한도를 불러오지 못했습니다. 일반 옵션을 다시 열어 주세요.");
                });
    }

    void saveSize(String key, int value) {
        t.prefs.edit().putInt(key, value).apply();
        a.applyTheme();
    }

    void cards(Page p) {
        new DisplaySettings(a).cards(p);
    }

    void themes(Page p) {
        new DisplaySettings(a).themes(p);
    }

    void modelPicker() {
        Page p = new Page(a, "모델 및 추론 수준", Page.Size.SHEET);
        boolean sharedEditable = child(c.current, "shared").optBoolean("can_change_model");
        modelFields(
                p,
                c.draft.model,
                c.draft.reason,
                false,
                sharedEditable,
                (model, reason) -> {
                    if (sharedEditable && !c.sid().isEmpty()) {
                        String sid = c.sid();
                        p.save(
                                () -> api.patch(
                                        "/v1/friends/sessions/" + Uri.encode(sid) + "/model",
                                        obj(
                                                "backend", str(model, "backend", "codex"),
                                                "model", str(model, "id"),
                                                "reasoning_effort", reason.isEmpty() ? null : reason)),
                                updated -> {
                                    c.draft.selectedModel = true;
                                    c.draft.model = model;
                                    c.draft.reason = reason;
                                    try {
                                        c.current.put("backend", str(updated, "backend"));
                                        c.current.put("model", str(updated, "model"));
                                        c.current.put("reasoning_effort", updated.opt("reasoning_effort"));
                                    } catch (Exception ignored) {
                                    }
                                    c.controls();
                                    p.close();
                                });
                        return;
                    }
                    c.draft.selectedModel = true;
                    c.draft.model = model;
                    c.draft.reason = reason;
                    c.controls();
                    p.close();
                });
    }

    void modelFields(
            Page p,
            JSONObject initial,
            String reason,
            boolean defaults,
            BiConsumer<JSONObject, String> save) {
        modelFields(p, initial, reason, defaults, defaults, save);
    }

    void modelFields(
            Page p,
            JSONObject initial,
            String reason,
            boolean defaults,
            boolean allBackends,
            BiConsumer<JSONObject, String> save) {
        List<JSONObject> choices = new ArrayList<>();
        int index = 0;
        for (JSONObject m : a.models)
            if (allBackends
                    || c.sid().isEmpty()
                    || str(m, "backend").equals(str(c.current, "backend"))) {
                if (str(m, "id").equals(str(initial, "id"))
                        && str(m, "backend").equals(str(initial, "backend")))
                    index = choices.size();
                choices.add(m);
            }
        if (choices.isEmpty()) {
            p.text("사용 가능한 모델이 없습니다.");
            return;
        }
        int[] model = {index};
        String[] level = {reason};
        List<String> labels = new ArrayList<>();
        for (JSONObject m : choices)
            labels.add(backend(str(m, "backend")) + " · " + str(m, "name", str(m, "id")));

        p.sectionLabel("모델");
        LinearLayout reasonHost = new LinearLayout(a);
        reasonHost.setOrientation(LinearLayout.VERTICAL);
        Runnable[] drawReasons = {null};
        drawReasons[0] =
                () -> {
                    reasonHost.removeAllViews();
                    JSONObject m = choices.get(model[0]);
                    JSONArray options = arr(m, "reasoning_efforts");
                    List<String> codes = new ArrayList<>();
                    List<String> names = new ArrayList<>();
                    codes.add("");
                    names.add(defaults ? "자동" : "기본값");
                    for (int i = 0; i < options.length(); i++) {
                        String code = options.optString(i);
                        codes.add(code);
                        names.add(str(child(t.labels, "effortNames"), code, code));
                    }
                    int selectedIdx = Math.max(0, codes.indexOf(level[0]));
                    level[0] = codes.get(selectedIdx);
                    p.pillRow(reasonHost, names, selectedIdx, i -> level[0] = codes.get(i));
                };
        p.pillRow(
                p.body,
                labels,
                index,
                i -> {
                    model[0] = i;
                    drawReasons[0].run();
                });
        p.sectionLabel("추론 강도");
        p.body.addView(reasonHost, new LinearLayout.LayoutParams(-1, -2));
        drawReasons[0].run();

        Button apply = p.action(defaults ? "저장" : "적용하기", () -> save.accept(choices.get(model[0]), level[0]));
        apply.setTag("primary");
        apply.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
        t.paint(apply);
    }

    void common(Page p) {
        p.load(
                () -> api.get(G),
                result -> {
                    a.general = result;
                    renderCommon(p);
                });
    }

    private void renderCommon(Page p) {
        p.clear();
        JSONObject g = a.general;
        p.sectionLabel("기본 모델");
        LinearLayout modelCard = p.card();
        ModelPreference generalModel = new ModelPreference(p, modelCard, this, false);
        p.page.setTag(
                R.id.modelDropdown,
                (Runnable)
                        () -> {
                            if (!p.saving) {
                                generalModel.refresh();
                            }
                        });

        p.sectionLabel("대화 지식 임시 캐시");
        LinearLayout cacheCard = p.cardList();
        boolean master = g.optBoolean("service_cache_enabled", true),
                svc = g.optBoolean("service_session_cache_enabled", true);
        p.cardSwitch(
                cacheCard,
                "일반 세션 내 임시 캐시",
                master,
                v -> saveGeneral(p, obj("service_cache_enabled", v), () -> renderCommon(p)));
        p.cardSwitch(
                        cacheCard,
                        "서비스 세션 내 임시 캐시",
                        svc,
                        v ->
                                saveGeneral(
                                        p,
                                        obj("service_session_cache_enabled", v),
                                        () -> renderCommon(p)))
                .setEnabled(master);
        for (JSONObject s : rows(g, "services")) {
            String id = str(s, "service_id");
            p.cardSwitch(
                            cacheCard,
                            str(s, "display_name", id) + " · " + s.optInt("cached_count") + "건",
                            s.optBoolean("cache_enabled", true),
                            on -> {
                                JSONArray ids = arr(g, "disabled_service_ids");
                                Set<String> set = new HashSet<>();
                                for (int i = 0; i < ids.length(); i++) set.add(ids.optString(i));
                                if (on) set.remove(id);
                                else set.add(id);
                                saveGeneral(
                                        p,
                                        obj("disabled_service_ids", new JSONArray(set)),
                                        () -> renderCommon(p));
                            })
                    .setEnabled(master && svc);
        }

        LinearLayout storageCard = p.cardList();
        p.cardRow(storageCard, "저장공간 관리", () -> new ResultCenter(c).storage());

        int n = g.optInt("total_cached_count");
        Button clearBtn =
                p.action(
                        p.body,
                        "캐시 비우기 · " + n + "건",
                        () ->
                                p.save(
                                        () -> api.delete(G + "/cache"),
                                        r -> {
                                            a.general = r;
                                            renderCommon(p);
                                        }));
        clearBtn.setTag("btn-outline");
        clearBtn.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
        t.paint(clearBtn);
        clearBtn.setEnabled(n > 0);
    }

    void saveGeneral(Page p, JSONObject changes, Runnable next) {
        savePreferences(p, false, changes, next, () -> renderCommon(p));
    }

    void savePreferences(
            Page p, boolean instant, JSONObject changes, Runnable next, Runnable restore) {
        if (p.saving) return;
        JSONObject body =
                instant
                        ? pick(
                                a.instant,
                                "backend model reasoning_effort context_minutes context_limit")
                        : pick(
                                a.general,
                                "service_cache_enabled service_session_cache_enabled"
                                        + " disabled_service_ids default_backend default_model"
                                        + " default_reasoning_effort");
        p.lock(true);
        a.run(
                () -> api.put(instant ? S + "/instant" : G, merge(body, changes)),
                data -> {
                    p.lock(false);
                    if (instant) a.instant = data;
                    else a.general = data;
                    for (Chat chat : new Chat[] {a.primary, a.secondary}) {
                        if (chat == null) continue;
                        if (instant && chat.isInstant()) {
                            chat.current = data;
                            chat.draft.selectedModel = false;
                            chat.catalogLoaded();
                        } else if (!instant && chat.sid().isEmpty()) chat.catalogLoaded();
                    }
                    if (p.open()) next.run();
                },
                e -> {
                    p.lock(false);
                    if (p.open()) restore.run();
                    a.notice(a.error(e));
                });
    }

    static JSONObject merge(JSONObject dest, JSONObject changes) throws JSONException {
        for (Iterator<String> it = changes.keys(); it.hasNext(); ) {
            String key = it.next();
            dest.put(key, changes.get(key));
        }
        return dest;
    }

    void memory() {
        Page p = new Page(a, "대화 세션");
        memoryContent(p);
    }

    void memoryContent(Page p) {
        LinearLayout topCard = p.cardList();
        p.cardRow(topCard, "기억문서", () -> documents("/v1/settings/memory"));
        p.cardRow(
                topCard,
                "도구 승인과 외부 기억 권한",
                () -> document("/v1/settings/workspace-permissions", "도구 승인과 외부 기억 권한"));

        Dropdown language = p.select("새 기억 저장 언어", List.of(), 0, i -> {});
        a.run(
                () -> api.get(G),
                data -> bindMemoryLanguage(p, language, str(data, "memory_write_language")),
                error -> {
                    if (p.open()) a.notice("새 기억 저장 언어를 불러오지 못했습니다.");
                });
    }

    private void bindMemoryLanguage(Page p, Dropdown field, String language) {
        if (!p.open() || !field.isAttachedToWindow()) return;
        List<String> values = List.of("english", "conversation");
        int current = values.indexOf(language);
        if (current < 0) return;
        field.bind(
                p,
                List.of("영어", "대화 언어"),
                current,
                index -> {
                    field.setEnabled(false);
                    a.run(
                            () -> api.put(G + "/memory-language",
                                    obj("memory_write_language", values.get(index))),
                            data -> {
                                bindMemoryLanguage(p, field, str(data, "memory_write_language"));
                                if (p.open()) a.notice("저장했습니다.");
                            },
                            error -> {
                                bindMemoryLanguage(p, field, language);
                                if (p.open()) a.notice("새 기억 저장 언어를 저장하지 못했습니다.");
                            });
                });
    }

    void instantField(Page p, LinearLayout host, String title, String key, int[] choices) {
        boolean mins = key.endsWith("minutes");
        List<String> labels = new ArrayList<>();
        int index = 0;
        for (int value : choices) {
            if (a.instant.optInt(key) == value) index = labels.size();
            labels.add(
                    mins
                            ? (value == 0 ? "무제한" : value < 60 ? value + "분" : value / 60 + "시간")
                            : (value == 0 ? "자동" : value / 1024 + "K"));
        }
        TextView label = new TextView(a);
        label.setTag("section-label");
        label.setText(title);
        label.setPadding(t.dp(2), t.dp(6), 0, t.dp(4));
        host.addView(label);
        t.paint(label);
        p.pillRow(
                host,
                labels,
                index,
                i ->
                        savePreferences(
                                p,
                                true,
                                obj(key, choices[i]),
                                () -> a.notice("저장했습니다."),
                                () -> {
                                    p.clear();
                                    memoryContent(p);
                                }));
    }

    private static String docSubtitle(String name) {
        return switch (name) {
            case "AGENTS.md" -> "공통 행동 지침";
            case "IDENTITY.md" -> "이름과 역할";
            case "SOUL.md" -> "성격과 말투";
            case "USER.md" -> "호칭과 공통 선호";
            case "MEMORY.md" -> "장기기억 요약";
            case "BOOTSTRAP.md" -> "초기 실행 안내";
            default -> "";
        };
    }

    private static String folderSubtitle(String folder, boolean knowledgeLayout) {
        return switch (folder) {
            case "instructions/" -> "상황별 상세 지침";
            case "preferences/" -> "업무별 선호 설정";
            case "knowledge/" -> "주제별 사실 및 결정";
            case "memory/" -> knowledgeLayout ? "날짜별 일지 · 자동 선택 제외" : "기록 보관";
            default -> "";
        };
    }

    private void attachDocIcon(View row, int tintColor) {
        TextView lbl = row.findViewById(R.id.label);
        android.graphics.drawable.Drawable icon = a.getDrawable(R.drawable.ic_document);
        if (icon != null) {
            icon = icon.mutate();
            icon.setTint(tintColor);
            int sz = t.dp(18);
            icon.setBounds(0, 0, sz, sz);
            lbl.setCompoundDrawablesRelative(icon, null, null, null);
            lbl.setCompoundDrawablePadding(t.dp(10));
        }
    }

    void documents(String root) {
        Page p = new Page(a, "기억문서");
        p.load(
                () -> api.get(root + "/documents"),
                data -> {
                    boolean knowledgeLayout = "knowledge".equals(str(data, "memory_layout"));
                    if (knowledgeLayout) {
                        LinearLayout noteCard = new LinearLayout(a);
                        noteCard.setOrientation(LinearLayout.VERTICAL);
                        noteCard.setTag("memory-card");
                        noteCard.setPadding(t.dp(16), t.dp(13), t.dp(14), t.dp(13));
                        LinearLayout.LayoutParams nlp = new LinearLayout.LayoutParams(-1, -2);
                        nlp.bottomMargin = t.dp(12);
                        p.body.addView(noteCard, nlp);

                        TextView noteTitle = new TextView(a);
                        noteTitle.setTag("small");
                        noteTitle.setText("기억 문서 작성 안내");
                        noteTitle.setTextColor(t.secondarySoftReadable);
                        noteTitle.setTypeface(t.face, android.graphics.Typeface.BOLD);
                        noteCard.addView(noteTitle);

                        TextView noteBody = new TextView(a);
                        noteBody.setTag("small");
                        noteBody.setText(
                                "여러 대화에서 쓸 사실과 결정은 knowledge/에 주제별로, 날짜별 일지는 memory/에 보관합니다."
                                        + " instructions/, preferences/, knowledge/ 문서 첫머리의 두 --- 사이에"
                                        + " description을 1~150자로 적으세요. 용도와 적용 범위만 적고 개인정보와 비밀값은"
                                        + " 제외하세요. 날짜별 일지는 자동 기억 선택에서 제외됩니다.");
                        noteBody.setPadding(0, t.dp(5), 0, 0);
                        noteBody.setLineSpacing(0f, 1.25f);
                        noteCard.addView(noteBody);
                        t.paint(noteCard);
                        noteTitle.setTextColor(t.secondarySoftReadable);
                        noteTitle.setTypeface(t.face, android.graphics.Typeface.BOLD);
                    }
                    JSONArray paths = arr(data, "paths");
                    if (paths.length() == 0) {
                        p.emptyCard("📄", "등록된 문서가 없습니다.", "대화를 시작하면 기본 지침과 기억 문서가 여기에 표시됩니다.");
                        return;
                    }
                    List<String> rootFiles = new ArrayList<>();
                    Map<String, List<String>> folders = new LinkedHashMap<>();
                    for (int i = 0; i < paths.length(); i++) {
                        String file = paths.optString(i);
                        if (file.endsWith("/")) {
                            folders.computeIfAbsent(file, k -> new ArrayList<>());
                        } else if (file.contains("/")) {
                            String dir = file.substring(0, file.indexOf('/') + 1);
                            folders.computeIfAbsent(dir, k -> new ArrayList<>()).add(file);
                        } else {
                            rootFiles.add(file);
                        }
                    }
                    if (!rootFiles.isEmpty()) {
                        p.sectionLabel("핵심 문서");
                        LinearLayout coreCard = p.cardList();
                        for (String file : rootFiles) {
                            View row =
                                    p.cardRow(
                                            coreCard,
                                            file,
                                            docSubtitle(file),
                                            "",
                                            false,
                                            () ->
                                                    document(
                                                            root
                                                                    + "/documents/"
                                                                    + Uri.encode(file, "/"),
                                                            file));
                            attachDocIcon(row, t.primary);
                        }
                    }
                    if (!folders.isEmpty()) {
                        p.sectionLabel("폴더별 문서");
                        for (Map.Entry<String, List<String>> entry : folders.entrySet()) {
                            String dir = entry.getKey();
                            List<String> children = entry.getValue();
                            LinearLayout folderCard = p.cardList();
                            boolean[] open = {false};
                            List<View> childViews = new ArrayList<>();
                            View header =
                                    p.cardRow(
                                            folderCard,
                                            dir,
                                            folderSubtitle(dir, knowledgeLayout),
                                            children.size() + "개",
                                            true,
                                            () -> {});
                            header.<TextView>findViewById(R.id.label)
                                    .setTypeface(t.face, android.graphics.Typeface.BOLD);
                            ImageView chevron = header.findViewById(R.id.chevron);
                            chevron.setRotation(0f);
                            for (String file : children) {
                                String shortName =
                                        file.startsWith(dir)
                                                ? file.substring(dir.length())
                                                : file;
                                View divider = new View(a);
                                divider.setTag("line");
                                folderCard.addView(
                                        divider,
                                        new LinearLayout.LayoutParams(-1, Math.max(1, t.dp(1))));
                                t.paint(divider);
                                divider.setVisibility(View.GONE);
                                childViews.add(divider);

                                LinearLayout row =
                                        (LinearLayout)
                                                a.getLayoutInflater()
                                                        .inflate(
                                                                R.layout.item_setting,
                                                                folderCard,
                                                                false);
                                row.setPadding(t.dp(24), t.dp(2), t.dp(14), t.dp(2));
                                row.<TextView>findViewById(R.id.label).setText(shortName);
                                row.findViewById(R.id.detail).setVisibility(View.GONE);
                                row.setContentDescription(file);
                                row.setOnClickListener(
                                        v ->
                                                document(
                                                        root
                                                                + "/documents/"
                                                                + Uri.encode(file, "/"),
                                                        file));
                                folderCard.addView(row);
                                t.paint(row);
                                attachDocIcon(row, t.textMuted);
                                row.setVisibility(View.GONE);
                                childViews.add(row);
                            }
                            header.setOnClickListener(
                                    v -> {
                                        open[0] = !open[0];
                                        chevron.setRotation(open[0] ? 90f : 0f);
                                        for (View cv : childViews)
                                            cv.setVisibility(open[0] ? View.VISIBLE : View.GONE);
                                    });
                        }
                    }
                });
    }

    void document(String path, String name) {
        Page p = new Page(a, name);
        p.load(
                () -> api.get(path),
                file -> {
                    LinearLayout docCard = p.card();
                    MarkdownBlocks.add(a, docCard, str(file, "content"), a.theme.font);
                    Button editBtn =
                            p.action(
                                    "편집",
                                    () ->
                                            Page.edit(
                                                    a,
                                                    name,
                                                    str(file, "content"),
                                                    1000000,
                                                    (editor, s) ->
                                                            editor.save(
                                                                    () ->
                                                                            api.saveDocument(
                                                                                    path,
                                                                                    s,
                                                                                    file.get(
                                                                                            "revision")),
                                                                    fresh -> {
                                                                        editor.close();
                                                                        p.close();
                                                                        document(path, name);
                                                                    })));
                    editBtn.setTag("primary");
                    editBtn.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
                    t.paint(editBtn);
                });
    }

    void editCurrentService() {
        String id = c.sid();
        a.run(
                () -> api.get(managed),
                catalog -> {
                    for (String key : new String[] {"data", "connected_services"})
                        for (JSONObject row : rows(catalog, key))
                            if (id.equals(session(row))) {
                                serviceEdit(catalog, row);
                                return;
                            }
                    a.notice("편집할 수 있는 서비스가 없습니다.");
                });
    }

    void services() {
        Page p = new Page(a, "서비스 세션");
        p.load(
                () -> api.get(managed),
                catalog -> {
                    p.row("＋ 서비스 세션 만들기", () -> serviceEdit(catalog, null));
                    for (String type : new String[] {"data", "connected_services"})
                        for (JSONObject item : rows(catalog, type)) {
                            p.row(
                                    str(item, "display_name"),
                                    type.equals("connected_services")
                                            ? item.optBoolean("service_online")
                                                    ? "앱 연결 · 온라인"
                                                    : "앱 연결 · 오프라인"
                                            : !item.optBoolean("enabled")
                                                    ? "일시중지"
                                                    : item.optBoolean("ready") ? "준비 완료" : "준비 필요",
                                    () -> serviceEdit(catalog, item));
                        }
                });
    }

    void serviceEdit(JSONObject catalog, JSONObject existing) {
        boolean fresh = existing == null;
        JSONObject item = fresh ? obj() : existing;
        String path = S + "/" + session(item);
        Page p = new Page(a, fresh ? "서비스 세션 만들기" : str(item, "display_name"));
        if (!fresh) {
            p.row(
                    "실행 기록",
                    () -> {
                        a.closePages();
                        c.open(session(item));
                    });
            p.row("기억문서", () -> documents(path + "/service-workspace"));
            if (str(item, "channel_type").equals("service_channel")) {
                p.text("모델과 연결 설정은 연결한 앱에서 관리합니다.");
                return;
            }
        }
        EditText name = fresh ? p.input("서비스 이름", "", 120) : null,
                id = fresh ? p.input("서비스 ID", "", 48) : null;
        List<String> models = new ArrayList<>();
        models.add("codex");
        for (JSONObject m : a.models)
            if (str(m, "backend").equals("codex")) models.add(str(m, "id"));
        String[] model = {str(item, "model", "codex")};
        if (!models.contains(model[0])) models.add(model[0]);
        p.select(
                "모델 (Codex)",
                models,
                models.indexOf(model[0]),
                index -> model[0] = models.get(index));
        Switch runner = p.toggle("ubuntu-runner 연결", item.optBoolean("ubuntu_runner"), null);
        p.heading("사용 스킬");
        Map<String, Switch> skills = new LinkedHashMap<>();
        JSONArray prev = arr(item, "skill_ids");
        for (JSONObject skill : rows(catalog, "skills")) {
            String k = str(skill, "id");
            boolean enabled = false;
            for (int i = 0; i < prev.length(); i++) if (k.equals(prev.optString(i))) enabled = true;
            skills.put(k, p.check(str(skill, "name"), enabled, null));
        }
        if (fresh)
            p.row(
                    "개발 에이전트 기본값 사용",
                    () -> {
                        name.setText("개발 에이전트");
                        id.setText("terminal");
                        runner.setChecked(true);
                        if (skills.containsKey("terminal")) skills.get("terminal").setChecked(true);
                    });
        p.heading("사용 MCP");
        Map<String, JSONObject> bindings = new LinkedHashMap<>();
        JSONArray original = arr(item, "mcp_bindings");
        for (int i = 0; i < original.length(); i++) {
            JSONObject m = original.optJSONObject(i);
            if (m == null)
                m =
                        obj(
                                "id",
                                original.optString(i),
                                "connection_ref",
                                item.opt("mcp_connection_ref"));
            bindings.put(str(m, "id"), pick(m, "id connection_ref"));
        }
        for (JSONObject m : rows(catalog, "mcp_bindings")) {
            String k = str(m, "id");
            p.check(
                    str(m, "name", k),
                    bindings.containsKey(k),
                    on -> {
                        if (on) bindings.put(k, pick(m, "id connection_ref"));
                        else bindings.remove(k);
                    });
        }
        List<EditText[]> docs = new ArrayList<>();
        JSONObject ledger = child(item, "ledger_ref");
        List<JSONObject> sheets = rows(ledger, "spreadsheets");
        if (sheets.isEmpty() && ledger.has("spreadsheet_id")) sheets.add(ledger);
        LinearLayout sheetBox = p.add(R.layout.view_choices);
        Runnable visible =
                () ->
                        sheetBox.setVisibility(
                                bindings.containsKey("google-sheets") || !sheets.isEmpty()
                                        ? View.VISIBLE
                                        : View.GONE);
        Consumer<JSONObject> addSheet =
                doc -> {
                    EditText docId =
                            (EditText)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.item_input, sheetBox, false);
                    EditText docName =
                            (EditText)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.item_input, sheetBox, false);
                    t.paint(docId);
                    t.paint(docName);
                    docId.setHint("문서 ID");
                    docId.setText(str(doc, "spreadsheet_id"));
                    docName.setHint("문서 제목 (선택)");
                    docName.setText(str(doc, "title"));
                    sheetBox.addView(docId);
                    sheetBox.addView(docName);
                    docs.add(new EditText[] {docId, docName});
                };
        for (JSONObject sheet : sheets) addSheet.accept(sheet);
        visible.run();
        p.row(
                "＋ 대상 Google Sheets 문서 추가",
                "비워 두면 MCP가 허용한 모든 문서에 접근합니다. ID를 지우면 목록에서 제외됩니다.",
                () -> {
                    if (!bindings.containsKey("google-sheets")) {
                        a.notice("먼저 Google Sheets MCP를 선택하세요.");
                        return;
                    }
                    sheetBox.setVisibility(View.VISIBLE);
                    addSheet.accept(obj());
                });
        if (!fresh) {
            p.row(
                    "세션 재시작",
                    () ->
                            Page.confirm(
                                    a,
                                    "이 서비스 세션을 재시작할까요?",
                                    "재시작",
                                    () ->
                                            p.save(
                                                    () ->
                                                            api.post(
                                                                    path + "/service-restart",
                                                                    obj(
                                                                            "ubuntu_runner",
                                                                            item.optBoolean(
                                                                                    "ubuntu_runner"),
                                                                            "expected_revision",
                                                                            item.opt("revision"))),
                                                    x -> {
                                                        a.closePages();
                                                        c.open(session(x));
                                                    })));
            boolean enabled = item.optBoolean("enabled");
            p.row(
                    enabled ? "일시중지" : "다시 활성화",
                    () ->
                            p.save(
                                    () ->
                                            api.post(
                                                    path
                                                            + (enabled
                                                                    ? "/service-pause"
                                                                    : "/service-resume"),
                                                    enabled
                                                            ? null
                                                            : obj(
                                                                    "ubuntu_runner",
                                                                    item.optBoolean(
                                                                            "ubuntu_runner"),
                                                                    "expected_revision",
                                                                    item.opt("revision"))),
                                    r -> {
                                        a.closePages();
                                        services();
                                    }));
            p.action(
                            "서비스 삭제",
                            () ->
                                    Page.confirm(
                                            a,
                                            "연결된 장기기억과 세션 예약도 함께 삭제됩니다.",
                                            "삭제",
                                            () ->
                                                    p.save(
                                                            () -> api.delete(path + "/service"),
                                                            r -> {
                                                                a.closePages();
                                                                a.refresh();
                                                                if (c.sid().equals(session(item)))
                                                                    c.open("");
                                                            })))
                    .setTextColor(t.red);
        }
        p.action(
                fresh ? "생성" : "저장",
                () -> {
                    JSONArray ids = new JSONArray();
                    skills.forEach(
                            (k, b) -> {
                                if (b.isChecked()) ids.put(k);
                            });
                    JSONArray refs = new JSONArray();
                    for (EditText[] doc : docs) {
                        String docId = doc[0].getText().toString().trim(),
                                docTitle = doc[1].getText().toString().trim();
                        if (!docId.isEmpty())
                            refs.put(
                                    obj(
                                            "spreadsheet_id",
                                            docId,
                                            "title",
                                            docTitle.isEmpty() ? null : docTitle));
                    }
                    JSONObject fields =
                            obj(
                                    "model",
                                    model[0],
                                    "ubuntu_runner",
                                    runner.isChecked(),
                                    "skill_ids",
                                    ids,
                                    "mcp_bindings",
                                    new JSONArray(bindings.values()),
                                    "ledger_ref",
                                    refs.length() == 0 ? null : obj("spreadsheets", refs));
                    JSONObject identity =
                            fresh
                                    ? obj(
                                            "display_name",
                                            name.getText().toString().trim(),
                                            "service_id",
                                            id.getText().toString().trim())
                                    : obj("expected_revision", item.opt("revision"));
                    p.save(
                            () ->
                                    fresh
                                            ? api.post(managed, merge(fields, identity))
                                            : api.patch(
                                                    path + "/service-settings",
                                                    merge(fields, identity)),
                            r -> {
                                a.closePages();
                                a.refresh();
                                c.open(session(r));
                            });
                });
    }
}
