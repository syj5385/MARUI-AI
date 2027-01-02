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

        SettingsNavigation nav = new SettingsNavigation(p);
        p.sectionLabel("세션 및 에이전트");
        LinearLayout sessionCard = p.cardList();
        nav.row(sessionCard, "일반 설정", () -> common(new Page(a, "일반 설정")));
        nav.row(sessionCard, "대화 세션", this::memory);
        nav.row(sessionCard, "예약 및 자동 메시지", () -> new Automation(c).menu());
        nav.row(sessionCard, "알림 설정", () -> new Automation(c).notifications());
        nav.row(sessionCard, "스마트폰 데이터", () -> new MobileSettings(c).show());

        p.sectionLabel("화면 및 테마");
        LinearLayout displayCard = p.cardList();
        nav.row(displayCard, "일반 옵션", this::displayOptions);
        nav.row(displayCard, "글꼴", () -> new DisplaySettings(a).fonts(new Page(a, "글꼴")));
        nav.row(displayCard, "테마", () -> themes(new Page(a, "테마")));
        nav.row(displayCard, "앱 아이콘", () -> new DisplaySettings(a).icons(new Page(a, "앱 아이콘")));
        nav.row(displayCard, "채팅창", () -> cards(new Page(a, "채팅창")));

        Tools tools = new Tools(c);
        p.sectionLabel("Tool 및 Secret");
        LinearLayout toolCard = p.cardList();
        nav.row(toolCard, "스킬 라이브러리", tools::library);
        nav.row(toolCard, "Secret 및 Key", tools::vault);
        nav.row(toolCard, "Gateway SDK", tools::sdk);

        p.sectionLabel("실행 환경");
        LinearLayout runnerCard = p.cardList();
        nav.row(runnerCard, "Task Runner", tools::runner);
        nav.row(runnerCard, "Tool Runner", tools::slots);

        p.sectionLabel("친구 및 실험실");
        LinearLayout socialCard = p.cardList();
        FriendsPanel friendsPanel = new FriendsPanel(a);
        nav.row(socialCard, "친구 관리", friendsPanel::friends);
        nav.row(socialCard, "실험실", friendsPanel::lab);

        p.sectionLabel("지원 및 피드백");
        LinearLayout feedbackCard = p.cardList();
        nav.row(feedbackCard, "개선 요구사항", () -> new Improvements(a).refresh());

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
        nav.start();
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
        preview.setText("미리보기: 집사야, 오늘 일정과 할 일을 깔끔하게 정리해 뒀어요!");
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
        ModelPreference auxiliaryModel = new ModelPreference(p, modelCard, this, true);
        p.page.setTag(
                R.id.modelDropdown,
                (Runnable)
                        () -> {
                            if (!p.saving) {
                                generalModel.refresh();
                                auxiliaryModel.refresh();
                            }
                        });


        JSONObject development = g.optJSONObject("development_models");
        if (development != null) new DevelopmentModels(p, api, development);
        LinearLayout storageCard = p.cardList();
        p.cardRow(storageCard, "저장공간 관리", () -> new ResultCenter(c).storage());
        if (g.optBoolean("manage_network")) {
            p.cardRow(storageCard, "프록시 및 패키지 저장소", this::network);
        }

    }

    private void network() {
        Page p = new Page(a, "프록시 및 패키지 저장소");
        String path = G + "/network";
        p.load(() -> api.get(path), data -> {
            p.text("모든 키에 적용됩니다. 인증 정보 없이 주소만 입력하세요. 비워 두면 배포 기본값을 사용합니다.");
            String[] names = {"proxy", "pypi", "docker", "npm"};
            String[] labels = {"프록시 주소", "Python 패키지 저장소", "Docker 레지스트리 경로", "npm 레지스트리"};
            String[] examples = {"http://proxy.example:8080", "https://mirror.example/pypi/simple/",
                    "mirror.example/dockerhub/library/", "https://mirror.example/npm/"};
            EditText[] fields = new EditText[names.length];
            for (int i = 0; i < names.length; i++) {
                fields[i] = p.input(labels[i], data.optString(names[i]), 512);
                fields[i].setSingleLine(true);
                fields[i].setInputType(android.text.InputType.TYPE_CLASS_TEXT
                        | android.text.InputType.TYPE_TEXT_VARIATION_URI);
                fields[i].setHint(examples[i]);
            }
            p.text("새 러너 작업과 패키지 설치에 적용됩니다. 서비스 프록시와 이미지 변경은 다음 호스트 빌드·재배포 때 반영됩니다.");
            p.action("취소", p::close);
            p.action("저장", () -> {
                JSONObject body = obj("proxy", fields[0].getText().toString().trim(),
                        "pypi", fields[1].getText().toString().trim(),
                        "docker", fields[2].getText().toString().trim(),
                        "npm", fields[3].getText().toString().trim());
                p.save(() -> api.put(path, body), saved -> {
                    p.close();
                    a.notice(saved.optBoolean("runner_synced") ? "저장했습니다. 러너 설정을 전달했습니다."
                            : "저장했습니다. 러너 연결을 확인하세요.");
                });
            });
        });
    }

    void saveGeneral(Page p, JSONObject changes, Runnable next) {
        savePreferences(p, changes, next, () -> renderCommon(p));
    }

    void savePreferences(
            Page p, JSONObject changes, Runnable next, Runnable restore) {
        if (p.saving) return;
        JSONObject body = new JSONObject();
        p.lock(true);
        a.run(
                () -> api.put(G, merge(body, changes)),
                data -> {
                    p.lock(false);
                    a.general = data;
                    for (Chat chat : new Chat[] {a.primary, a.secondary}) {
                        if (chat == null) continue;
                        if (chat.sid().isEmpty()) chat.catalogLoaded();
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
        p.cardRow(topCard, "개인화 Rule", () -> documents("/v1/settings/memory"));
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

    private static String docSubtitle(String name) {
        return switch (name) {
            case "AGENTS.md" -> "이 키의 개인 지침";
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

    private void drawSearchFolders(Page p, LinearLayout list, String root, JSONObject data) {
        list.removeAllViews();
        for (JSONObject folder : rows(data, "search_folders")) {
            String path = str(folder, "path");
            boolean inherited = folder.optBoolean("inherited");
            Switch toggle = p.cardSwitch(list, path, folder.optBoolean("enabled") && !inherited, null);
            toggle.setEnabled(!inherited);
            toggle.setOnClickListener(v -> {
                boolean enabled = toggle.isChecked();
                for (int i = 0; i < list.getChildCount(); ++i) {
                    Switch control = list.getChildAt(i).findViewById(R.id.choice);
                    if (control != null) control.setEnabled(false);
                }
                a.run(() -> api.put(root + "/search-folders", obj("path", path, "enabled", enabled)),
                        saved -> {
                            if (p.open()) drawSearchFolders(p, list, root, saved);
                        },
                        error -> {
                            if (!p.open()) return;
                            drawSearchFolders(p, list, root, data);
                            a.notice(a.error(error));
                        });
            });
        }
    }

    void documents(String root) {
        Page p = new Page(a, "개인화 Rule");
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
                    if (!rows(data, "search_folders").isEmpty()) {
                        LinearLayout group = p.cardList();
                        LinearLayout list = new LinearLayout(a);
                        list.setOrientation(LinearLayout.VERTICAL);
                        list.setVisibility(View.GONE);
                        View header = p.cardRow(group, "장기기억 검색 폴더",
                                "끄면 하위 폴더도 검색에서 제외됩니다. 문서 열기와 편집은 그대로 가능합니다.",
                                "", false, () -> {});
                        header.setOnClickListener(v -> {
                            boolean expand = list.getVisibility() == View.GONE;
                            list.setVisibility(expand ? View.VISIBLE : View.GONE);
                            header.findViewById(R.id.chevron).setRotation(expand ? 90f : 0f);
                        });
                        group.addView(list);
                        drawSearchFolders(p, list, root, data);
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

}
