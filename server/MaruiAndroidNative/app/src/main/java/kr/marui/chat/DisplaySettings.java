package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.*;
import android.graphics.drawable.GradientDrawable;
import android.view.*;
import android.widget.*;

import androidx.core.view.ViewCompat;

import org.json.*;

import java.nio.charset.StandardCharsets;
import java.util.*;

final class DisplaySettings {
    private final MainActivity a;
    private final Appearance t;

    DisplaySettings(MainActivity a) {
        this.a = a;
        t = a.theme;
    }

    void fonts(Page p) {
        p.clear();
        p.text("원하는 글꼴을 누르면 이 기기에 바로 적용됩니다.").setTextColor(t.textMuted);
        LinearLayout listCard = p.cardList();
        for (int i = 0; i < Appearance.FONTS.length; i++) {
            if (i > 0) p.divider(listCard);
            String name = Appearance.FONTS[i];
            View v = a.getLayoutInflater().inflate(R.layout.item_font, listCard, false);
            listCard.addView(v);
            t.paint(v);
            TextView label = v.findViewById(R.id.label), sample = v.findViewById(R.id.sample);
            boolean selected = name.equals(t.family);
            label.setText(selected ? a.getString(R.string.selected_font, name) : name);
            if (selected) label.setTextColor(t.primary);
            sample.setTypeface(t.family(i));
            sample.setTag("font-sample");
            v.setSelected(selected);
            if (selected) v.setBackgroundColor(t.primarySoft);
            v.setOnClickListener(
                    x -> {
                        t.prefs.edit().putString("marui-font-family", name).apply();
                        a.applyTheme();
                        fonts(p);
                    });
        }
        LinearLayout licCard = p.cardList();
        p.cardRow(
                licCard,
                "글꼴 라이선스",
                () -> {
                    Page licenses = new Page(a, "글꼴 라이선스");
                    LinearLayout licList = licenses.cardList();
                    String[] paths = {"pretendard", "noto_sans_kr", "nanum_gothic"};
                    for (int i = 0; i < paths.length; i++) {
                        String path = paths[i], name = Appearance.FONTS[i + 1];
                        licenses.cardRow(
                                licList,
                                name,
                                () -> {
                                    Page doc = new Page(a, name);
                                    doc.load(
                                            () ->
                                                    new String(
                                                            Gateway.read(
                                                                    a.getAssets()
                                                                            .open(
                                                                                    "licenses/"
                                                                                            + path
                                                                                            + ".txt"),
                                                                    32000),
                                                            StandardCharsets.UTF_8),
                                            s -> doc.text(s).setTextIsSelectable(true));
                                });
                    }
                });
    }

    GradientDrawable outline(boolean selected) {
        GradientDrawable bg = t.shape(t.bgSurface, 12, !selected);
        if (selected) bg.setStroke(t.dp(2), t.primary);
        return bg;
    }

    void cards(Page p) {
        p.clear();
        LinearLayout card = p.card();
        View preview = a.getLayoutInflater().inflate(R.layout.item_card_sample, card, false);
        Runnable update =
                () -> {
                    View sample = preview.findViewById(R.id.sampleCard);
                    LinearLayout.LayoutParams lp =
                            (LinearLayout.LayoutParams) sample.getLayoutParams();
                    lp.weight = t.percent;
                    sample.setLayoutParams(lp);
                    int pad = t.dp(t.cardFont);
                    sample.setPadding(pad, Math.round(.85f * pad), pad, Math.round(.85f * pad));
                    preview.<TextView>findViewById(R.id.sampleTitle).setTextSize(1.1f * t.cardFont);
                    preview.<TextView>findViewById(R.id.sampleBody).setTextSize(t.cardFont);
                    preview.<ImageView>findViewById(R.id.samplePlot).setColorFilter(t.primary);
                };
        p.slider(
                "대화창 카드 가로 최대 크기 비율",
                40,
                100,
                t.percent,
                "%",
                true,
                v -> {
                    t.prefs.edit().putInt("marui-chat-card-width", v).apply();
                    t.percent = v;
                    update.run();
                    refreshChats();
                });
        p.text("메시지 영역에 맞춰 최대 너비를 정합니다. 전체 화면에서는 너비 제한이 해제됩니다.").setTextColor(t.textMuted);
        p.slider(
                "카드 글자 크기",
                12,
                24,
                t.cardFont,
                " px",
                true,
                v -> {
                    t.prefs.edit().putInt("marui-chat-card-font", v).apply();
                    t.cardFont = v;
                    update.run();
                    refreshChats();
                });
        card.addView(preview);
        t.paint(card);
        update.run();
        Button reset =
                p.action(
                        p.body,
                        "화면 글자 크기 따르기",
                        () -> {
                            t.prefs.edit().remove("marui-chat-card-font").apply();
                            t.load();
                            refreshChats();
                            cards(p);
                        });
        reset.setTag("btn-outline");
        reset.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
        t.paint(reset);
        p.text("변경한 너비와 글자 크기는 이 기기에 바로 저장됩니다.").setTextColor(t.textMuted);
    }

    private final Runnable refresh = this::applyCards;

    private void applyCards() {
        a.primary.restyle();
        if (a.secondary != null) a.secondary.restyle();
    }

    private void refreshChats() {
        a.ui.removeCallbacks(refresh);
        a.ui.postDelayed(refresh, 100);
    }

    void icons(Page p) {
        p.clear();
        p.text("원하는 앱 아이콘을 선택하면 홈 화면과 앱 서랍에 적용됩니다.")
                .setTextColor(t.textMuted);
        String current = AppIcons.currentId(a);
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(-1, -2);
        rlp.topMargin = t.dp(10);
        rlp.bottomMargin = t.dp(12);
        p.body.addView(row, rlp);

        for (int i = 0; i < AppIcons.OPTIONS.length; i++) {
            AppIcons.Option option = AppIcons.OPTIONS[i];
            boolean selected = option.id.equals(current);
            LinearLayout tile = new LinearLayout(a);
            tile.setOrientation(LinearLayout.VERTICAL);
            tile.setGravity(Gravity.CENTER_HORIZONTAL);
            tile.setPadding(t.dp(10), t.dp(14), t.dp(10), t.dp(14));
            tile.setBackground(outline(selected));
            tile.setClickable(true);
            tile.setFocusable(true);
            tile.setSelected(selected);
            tile.setContentDescription(option.label + " 앱 아이콘");
            ViewCompat.setStateDescription(tile, selected ? "선택됨" : "선택 안 됨");
            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(0, -2, 1f);
            if (i > 0) tlp.setMarginStart(t.dp(10));
            row.addView(tile, tlp);

            FrameLayout iconFrame = new FrameLayout(a);
            int iconSize = t.dp(72);
            iconFrame.setBackground(t.shape(Color.TRANSPARENT, 18, true));
            iconFrame.setForeground(t.shape(Color.TRANSPARENT, 18, true));
            iconFrame.setClipToOutline(true);
            iconFrame.setOutlineProvider(
                    new ViewOutlineProvider() {
                        @Override
                        public void getOutline(View view, Outline outline) {
                            outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), t.dp(18));
                        }
                    });
            ImageView preview = new ImageView(a);
            preview.setImageResource(option.previewRes);
            preview.setScaleType(ImageView.ScaleType.CENTER_CROP);
            preview.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
            iconFrame.addView(preview, new FrameLayout.LayoutParams(-1, -1));
            tile.addView(iconFrame, new LinearLayout.LayoutParams(iconSize, iconSize));

            TextView label = new TextView(a);
            label.setText(option.label);
            label.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams llp = new LinearLayout.LayoutParams(-1, -2);
            llp.topMargin = t.dp(10);
            tile.addView(label, llp);
            t.paint(label);
            label.setTextColor(selected ? t.primary : t.textMain);
            label.setTypeface(t.face, selected ? Typeface.BOLD : Typeface.NORMAL);

            TextView state = new TextView(a);
            state.setTag("small");
            state.setText(selected ? "✓ 사용 중" : "선택");
            state.setGravity(Gravity.CENTER);
            LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
            slp.topMargin = t.dp(4);
            tile.addView(state, slp);
            t.paint(state);
            if (selected) {
                state.setTextColor(t.primary);
                state.setTypeface(t.face, Typeface.BOLD);
            }

            tile.setOnClickListener(
                    v -> {
                        if (option.id.equals(AppIcons.currentId(a))) return;
                        AppIcons.apply(a, option.id);
                        icons(p);
                        Toast.makeText(
                                        a,
                                        "앱 아이콘을 " + option.label + "(으)로 변경했습니다.",
                                        Toast.LENGTH_SHORT)
                                .show();
                    });
        }

        p.text("런처에 따라 새 아이콘 반영까지 잠시 걸리거나 앱 화면이 다시 열릴 수 있습니다.\n상단 알림 아이콘은 기기의 라이트·다크 테마에 맞춰 자동으로 전환됩니다.")
                .setTextColor(t.textMuted);
    }

    void themes(Page p) {
        p.clear();
        p.text("시스템 설정은 밝을 때 보태니컬 테라코타, 어두울 때 미드나잇 앰버를 적용합니다.")
                .setTextColor(t.textMuted);
        if (!t.themeDescription.isEmpty()) {
            TextView desc = p.text(t.themeName + " — " + t.themeDescription);
            desc.setTag("subtle");
            t.paint(desc);
            desc.setPadding(t.dp(12), t.dp(10), t.dp(12), t.dp(10));
        }
        LinearLayout grid = p.add(R.layout.item_vertical);
        int[] columns = {0};
        Runnable render =
                () -> {
                    int width =
                            grid.getWidth() > 0
                                    ? grid.getWidth()
                                    : t.dp(a.getResources().getConfiguration().screenWidthDp - 32);
                    int n = Math.max(1, width / t.dp(Math.max(142, t.font * 9)));
                    if (n == columns[0]) return;
                    columns[0] = n;
                    grid.removeAllViews();
                    populate(p, grid, n);
                };
        grid.addOnLayoutChangeListener(
                (v, l, top, r, b, oldL, oldT, oldR, oldB) -> {
                    if (r - l != oldR - oldL) v.post(render);
                });
        render.run();
    }

    private void populate(Page p, LinearLayout grid, int columns) {
        List<JSONObject> all = rows(t.labels, "themes");
        Map<String, JSONObject> colors = new HashMap<>();
        for (JSONObject theme : all) colors.put(str(theme, "id"), theme);
        String current = Appearance.normalizeThemeId(t.prefs.getString("marui-chat-theme", "auto"));
        for (String group : new String[] {"auto", "light", "dark"}) {
            if (!group.equals("auto")) {
                int count = 0;
                for (JSONObject theme : all) if (group.equals(str(theme, "mode"))) count++;
                TextView heading =
                        (TextView) a.getLayoutInflater().inflate(R.layout.item_text, grid, false);
                grid.addView(heading);
                heading.setText((group.equals("light") ? "라이트 (" : "다크 (") + count + ")");
                t.paint(heading);
                heading.setTypeface(t.face, Typeface.BOLD);
            }
            LinearLayout row = null;
            int i = 0;
            List<JSONObject> items =
                    group.equals("auto")
                            ? Collections.singletonList(
                                    obj("id", "auto", "name", "시스템 설정", "mode", "auto"))
                            : all;
            for (JSONObject theme : items) {
                if (!group.equals(str(theme, "mode"))) continue;
                if (i++ % columns == 0) {
                    row =
                            (LinearLayout)
                                    a.getLayoutInflater()
                                            .inflate(R.layout.item_horizontal, grid, false);
                    row.setWeightSum(columns);
                    grid.addView(row);
                }
                String id = str(theme, "id"), name = str(theme, "name");
                View tile = a.getLayoutInflater().inflate(R.layout.item_theme, row, false);
                row.addView(tile);
                t.paint(tile);
                boolean selected = id.equals(current);
                tile.setBackground(outline(selected));
                tile.setSelected(selected);
                tile.setContentDescription(name);
                ViewCompat.setStateDescription(tile, selected ? "선택됨" : "선택 안 됨");
                TextView label = tile.findViewById(R.id.label);
                label.setText(name);
                label.setTypeface(t.face, selected ? Typeface.BOLD : Typeface.NORMAL);
                LinearLayout swatch = tile.findViewById(R.id.swatch);
                swatch.setBackground(t.shape(t.bgBase, 10, false));
                swatch.setForeground(t.shape(Color.TRANSPARENT, 10, true));
                swatch.setClipToOutline(true);
                if (id.equals("auto")) {
                    sample(swatch, colors.get(Appearance.DEFAULT_LIGHT));
                    sample(swatch, colors.get(Appearance.DEFAULT_DARK));
                } else sample(swatch, theme);
                tile.setOnClickListener(
                        v -> {
                            t.prefs.edit().putString("marui-chat-theme", id).apply();
                            a.applyTheme();
                            themes(p);
                        });
            }
        }
    }

    private void sample(LinearLayout host, JSONObject theme) {
        if (theme == null) return;
        View item = a.getLayoutInflater().inflate(R.layout.item_theme_sample, host, false);
        host.addView(item);
        item.setBackgroundColor(t.color(theme, "bgBase"));
        item.findViewById(R.id.themePanel).setBackgroundColor(t.color(theme, "bgSurface"));
        item.findViewById(R.id.themeRule).setBackgroundColor(t.color(theme, "border"));
        item.findViewById(R.id.themeBubble)
                .setBackground(t.shape(t.color(theme, "bgSubtle"), 4, false));
        item.findViewById(R.id.themeAccent)
                .setBackground(t.shape(t.color(theme, "primary"), 12, false));
        View sec = item.findViewById(R.id.themeSecondary);
        if (sec != null) sec.setBackground(t.shape(t.color(theme, "secondary"), 12, false));
    }
}
