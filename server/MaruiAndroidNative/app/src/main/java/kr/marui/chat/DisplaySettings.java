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
        p.text("원하는 글꼴을 누르면 이 기기에 바로 적용됩니다.").setTextColor(t.muted);
        for (int i = 0; i < Appearance.FONTS.length; i++) {
            String name = Appearance.FONTS[i];
            View v = p.add(R.layout.item_font);
            TextView label = v.findViewById(R.id.label), sample = v.findViewById(R.id.sample);
            boolean selected = name.equals(t.family);
            label.setText(selected ? a.getString(R.string.selected_font, name) : name);
            sample.setTypeface(t.family(i));
            sample.setTag("font-sample");
            v.setSelected(selected);
            v.setBackground(outline(selected));
            v.setOnClickListener(
                    x -> {
                        t.prefs.edit().putString("marui-font-family", name).apply();
                        a.applyTheme();
                        fonts(p);
                    });
        }
        p.row(
                "글꼴 라이선스",
                () -> {
                    Page licenses = new Page(a, "글꼴 라이선스");
                    String[] paths = {"pretendard", "noto_sans_kr", "nanum_gothic"};
                    for (int i = 0; i < paths.length; i++) {
                        String path = paths[i], name = Appearance.FONTS[i + 1];
                        licenses.row(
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
        GradientDrawable bg = t.shape(Color.TRANSPARENT, 12, false);
        if (selected) bg.setStroke(t.dp(2), t.accent);
        return bg;
    }

    void cards(Page p) {
        p.clear();
        View preview = a.getLayoutInflater().inflate(R.layout.item_card_sample, p.body, false);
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
                    preview.<ImageView>findViewById(R.id.samplePlot).setColorFilter(t.accent);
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
        p.text("메시지 영역에 맞춰 최대 너비를 정합니다. 전체 화면에서는 너비 제한이 해제됩니다.").setTextColor(t.muted);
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
        p.body.addView(preview);
        t.paint(preview);
        update.run();
        p.action(
                p.body,
                "화면 글자 크기 따르기",
                () -> {
                    t.prefs.edit().remove("marui-chat-card-font").apply();
                    t.load();
                    refreshChats();
                    cards(p);
                });
        p.text("변경한 너비와 글자 크기는 이 기기에 바로 저장됩니다.").setTextColor(t.muted);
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

    void themes(Page p) {
        p.clear();
        p.text("시스템 설정은 밝을 때 모노 스톤, 어두울 때 로즈우드 엠버를 적용합니다.").setTextColor(t.muted);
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
        String current = t.prefs.getString("marui-chat-theme", "auto");
        for (String group : new String[] {"auto", "white", "light", "dark"}) {
            if (!group.equals("auto")) {
                TextView heading =
                        (TextView) a.getLayoutInflater().inflate(R.layout.item_text, grid, false);
                grid.addView(heading);
                heading.setText(
                        switch (group) {
                            case "white" -> "화이트";
                            case "light" -> "라이트";
                            default -> "다크";
                        });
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
                if (!group.equals(str(theme, "group", str(theme, "mode")))) continue;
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
                swatch.setBackground(t.shape(t.bg, 8, false));
                swatch.setForeground(t.shape(Color.TRANSPARENT, 8, true));
                swatch.setClipToOutline(true);
                if (id.equals("auto")) {
                    sample(swatch, colors.get("mono-stone"));
                    sample(swatch, colors.get("rosewood-amber"));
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
        View item = a.getLayoutInflater().inflate(R.layout.item_theme_sample, host, false);
        host.addView(item);
        item.setBackgroundColor(t.color(theme, "bg"));
        item.findViewById(R.id.themePanel).setBackgroundColor(t.color(theme, "surface"));
        item.findViewById(R.id.themeRule).setBackgroundColor(t.color(theme, "border"));
        item.findViewById(R.id.themeBubble)
                .setBackground(t.shape(t.color(theme, "userBubble"), 4, false));
        item.findViewById(R.id.themeAccent)
                .setBackground(t.shape(t.color(theme, "accent"), 12, false));
    }
}
