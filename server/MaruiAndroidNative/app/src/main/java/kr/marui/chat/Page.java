package kr.marui.chat;

import static kr.marui.chat.MainActivity.click;

import android.app.*;
import android.graphics.*;
import android.graphics.drawable.ColorDrawable;
import android.text.InputFilter;
import android.view.*;
import android.widget.*;

import org.json.JSONObject;

import java.util.*;
import java.util.concurrent.Callable;
import java.util.function.*;

final class Page {
    final MainActivity a;
    final Dialog dialog;
    final LinearLayout body, footer;
    final View page;
    final Appearance t;
    boolean saving;
    SettingsNavigation navigation;
    enum Size { NORMAL, CHAT_STYLE, COMPACT, EXPANDED, SHEET, PREVIEW }
    private final Size size;
    private int loadVersion;

    View persistentHeader;
    final List<Button> tabButtons = new ArrayList<>();

    final SessionDrawer drawer;

    SecurePreview inline;

    HtmlPreview actionCard;

    Page(Previews.Card host) {
        if (host instanceof SecurePreview secure) inline = secure;
        if (host instanceof HtmlPreview html) actionCard = html;
        a = host.a;
        t = a.theme;
        size = Size.NORMAL;
        drawer = null;
        dialog = null;
        page = body = footer = host.body;
    }

    Page(MainActivity a, SessionDrawer drawer) {
        this.a = a;
        t = a.theme;
        this.drawer = drawer;
        size = Size.NORMAL;
        dialog = null;
        page = drawer.panel;
        body = page.findViewById(R.id.sessions);
        footer = page.findViewById(R.id.bottom);
        t.paint(page);
    }

    Page(MainActivity a, String title) {
        this(a, title, Size.NORMAL);
    }

    Page(MainActivity a, String title, Size size) {
        this.size = size;
        this.a = a;
        t = a.theme;
        drawer = null;
        dialog = new Dialog(a, android.R.style.Theme_Material_Light_Dialog_NoActionBar);
        dialog.setContentView(R.layout.view_page);
        page = dialog.findViewById(R.id.page);
        page.setTag(R.id.page, this);
        body = page.findViewById(R.id.body);
        footer = page.findViewById(R.id.decisions);
        ((TextView) page.findViewById(R.id.pageTitle)).setText(title);
        click(page, R.id.back, this::close);
        click(
                page,
                R.id.close,
                () -> {
                    if (!saving) a.closeDialogs();
                });
        footer.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        dialog.setOnDismissListener(d -> a.dialogs.remove(dialog));
        dialog.setCanceledOnTouchOutside(true);
        Window window = dialog.getWindow();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        a.dialogs.add(dialog);
        if (size == Size.SHEET) {
            page.setTag("sheet");
            page.findViewById(R.id.back).setVisibility(View.GONE);
            page.findViewById(R.id.pageTitle).setPadding(t.dp(18), 0, 0, 0);
            page.findViewById(R.id.pageHeader).getLayoutParams().height = t.dp(48);
            LinearLayout root = (LinearLayout) page;
            View handle = new View(a);
            handle.setBackground(t.pill(t.border, 0));
            LinearLayout.LayoutParams hlp = new LinearLayout.LayoutParams(t.dp(38), t.dp(4));
            hlp.gravity = Gravity.CENTER_HORIZONTAL;
            hlp.topMargin = t.dp(10);
            hlp.bottomMargin = t.dp(2);
            root.addView(handle, 0, hlp);
            body.setPadding(t.dp(18), t.dp(6), t.dp(18), t.dp(12));
            footer.setPadding(t.dp(18), t.dp(4), t.dp(18), t.dp(16));
        } else if (size == Size.COMPACT || size == Size.CHAT_STYLE) {
            page.findViewById(R.id.pageHeader).getLayoutParams().height = t.dp(52);
            body.setPadding(t.dp(16), t.dp(12), t.dp(16), t.dp(12));
            footer.setPadding(t.dp(16), t.dp(8), t.dp(16), t.dp(16));
        } else {
            page.findViewById(R.id.pageHeader).getLayoutParams().height = t.dp(52);
            body.setPadding(t.dp(16), t.dp(14), t.dp(16), t.dp(16));
            footer.setPadding(t.dp(16), t.dp(8), t.dp(16), t.dp(16));
        }
        resize(a, dialog);
        dialog.show();
        t.paint(page);
        t.dialogWindow(window, isFullscreen(a.getResources().getConfiguration().screenWidthDp));
    }

    boolean isFullscreen(int screenWidth) {
        return size == Size.PREVIEW || ((size == Size.NORMAL || size == Size.EXPANDED) && screenWidth <= 640);
    }

    static void resize(MainActivity a, Dialog d) {
        Window w = d.getWindow();
        int width = a.getResources().getConfiguration().screenWidthDp;
        int height = a.getResources().getConfiguration().screenHeightDp;
        DialogPanel panel = d.findViewById(R.id.page);
        if (panel == null) return;
        Page owner = (Page) panel.getTag(R.id.page);
        if (owner.size == Size.CHAT_STYLE) {
            View hint = owner.body.findViewById(R.id.paragraph);
            if (hint != null) hint.setVisibility(height <= 430 ? View.GONE : View.VISIBLE);
        }
        if (owner.size == Size.SHEET) {
            w.setGravity(Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL);
            int side = width > 560 ? a.theme.dp(480) : WindowManager.LayoutParams.MATCH_PARENT;
            panel.setMaxHeight(a.theme.dp(Math.min(640, Math.round(height * .82f))));
            w.setLayout(side, WindowManager.LayoutParams.WRAP_CONTENT);
            panel.setTag("sheet");
            panel.setBackground(a.theme.topRounded(a.theme.bgSurface, 22, a.theme.border));
            panel.setClipToOutline(true);
            panel.setOutlineProvider(
                    new ViewOutlineProvider() {
                        @Override
                        public void getOutline(View view, Outline outline) {
                            outline.setRoundRect(
                                    0,
                                    0,
                                    view.getWidth(),
                                    view.getHeight() + a.theme.dp(22),
                                    a.theme.dp(22));
                        }
                    });
            panel.invalidateOutline();
            a.theme.dialogWindow(w, false);
            return;
        }
        w.setGravity(Gravity.CENTER);
        boolean split = owner.navigation != null && owner.navigation.resize(owner,width,height);
        boolean fullscreenPage = owner.isFullscreen(width);
        boolean floating = !fullscreenPage;
        int side = floating
                ? a.theme.dp(split ? Math.min(1152,width-32) : owner.widthDp(width))
                : WindowManager.LayoutParams.MATCH_PARENT;
        int high = WindowManager.LayoutParams.WRAP_CONTENT;
        if (fullscreenPage) {
            high = WindowManager.LayoutParams.MATCH_PARENT;
        } else if (split) {
            high = a.theme.dp(Math.min(680, Math.round(height * .85f)));
        } else if (owner.size == Size.EXPANDED) {
            high = a.theme.dp(Math.min(height - 32, 736));
        } else {
            panel.setMaxHeight(a.theme.dp(Math.min(680, Math.round(height * .85f))));
        }
        w.setLayout(side, high);
        panel.setTag(floating ? "dialog-card" : "bg");
        if (floating) panel.setBackground(a.theme.shape(a.theme.bgSurface, 20, true));
        else panel.setBackgroundColor(a.theme.bgBase);
        panel.setClipToOutline(floating);
        panel.setOutlineProvider(
                floating
                        ? new ViewOutlineProvider() {
                            @Override
                            public void getOutline(View view, Outline outline) {
                                outline.setRoundRect(
                                        0,
                                        0,
                                        view.getWidth(),
                                        view.getHeight(),
                                        a.theme.dp(20));
                            }
                        }
                        : ViewOutlineProvider.BACKGROUND);
        panel.invalidateOutline();
        a.theme.dialogWindow(w, fullscreenPage);
    }

    private int widthDp(int screenWidth) {
        int limit = switch (size) {
            case CHAT_STYLE -> Math.min(408, a.getResources().getConfiguration().screenHeightDp);
            case COMPACT -> 400;
            case SHEET -> 480;
            case NORMAL -> 600;
            case EXPANDED, PREVIEW -> 940;
        };
        return Math.max(1, Math.min(screenWidth - 32, limit));
    }

    boolean open() {
        if (actionCard != null) return !actionCard.disposed;
        if (inline != null) return !inline.disposed;
        return drawer != null ? drawer.menu != null && drawer.menu.p == this : dialog.isShowing();
    }

    void close() {
        if (actionCard != null) return;
        if (inline != null) { inline.protect(false); return; }
        if (drawer != null) {
            if (open()) drawer.close(true);
        } else if (!saving) dialog.dismiss();
    }

    void clear() {
        loadVersion++;
        if (inline != null) inline.status("");
        body.removeAllViews();
        if (persistentHeader != null) body.addView(persistentHeader);
        footer.removeAllViews();
    }

    <T extends View> T add(int layout) {
        T v = (T) a.getLayoutInflater().inflate(layout, body, false);
        body.addView(v);
        t.paint(v);
        return v;
    }

    void tabs(List<String> names, IntConsumer onSelect) {
        HorizontalScrollView scroller = new HorizontalScrollView(a);
        scroller.setHorizontalScrollBarEnabled(false);
        scroller.setPadding(0, 0, 0, t.dp(8));
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        scroller.addView(row, new ViewGroup.LayoutParams(-2, -2));
        body.addView(scroller, new LinearLayout.LayoutParams(-1, -2));
        persistentHeader = scroller;
        List<Button> buttons = tabButtons;
        buttons.clear();
        for (int i = 0; i < names.size(); i++) {
            int index = i;
            Button button = (Button) a.getLayoutInflater().inflate(R.layout.item_tab, row, false);
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            if (i > 0) lp.setMarginStart(t.dp(6));
            row.addView(button, lp);
            buttons.add(button);
            button.setText(names.get(i));
            t.paint(button);
            button.setOnClickListener(
                    v -> {
                        if (saving || button.isSelected()) return;
                        for (Button b : buttons) {
                            boolean current = b == button;
                            b.setSelected(current);
                            b.setTypeface(t.face, current ? Typeface.BOLD : Typeface.NORMAL);
                            b.setTextColor(current ? t.primaryContrast : t.textMuted);
                            b.setBackground(
                                    current
                                            ? t.shape(t.primary, 999, false)
                                            : t.shape(t.bgSurface, 999, true));
                        }
                        clear();
                        page.<ScrollView>findViewById(R.id.scroll).scrollTo(0, 0);
                        onSelect.accept(index);
                    });
        }
        buttons.get(0).performClick();
    }

    View bar(String name, Runnable refresh, Runnable add) {
        View v = add(R.layout.item_panel_bar);
        v.<TextView>findViewById(R.id.label).setText(name);
        if (refresh != null) click(v, R.id.reload, refresh);
        else v.findViewById(R.id.reload).setVisibility(View.GONE);
        if (add != null) {
            v.findViewById(R.id.newItem).setVisibility(View.VISIBLE);
            click(v, R.id.newItem, add);
        }
        return v;
    }

    TextView text(CharSequence label) {
        TextView v = add(R.layout.item_text);
        v.setText(label);
        return v;
    }

    TextView heading(String label) {
        TextView v = text(label);
        v.setTypeface(t.face, Typeface.BOLD);
        v.setPadding(0, t.dp(18), 0, t.dp(6));
        return v;
    }

    TextView sectionLabel(String label) {
        TextView v = text(label);
        v.setTag("section-label");
        t.paint(v);
        v.setPadding(t.dp(4), t.dp(body.getChildCount() <= 1 ? 2 : 16), 0, t.dp(8));
        if (android.os.Build.VERSION.SDK_INT >= 28) v.setAccessibilityHeading(true);
        return v;
    }

    LinearLayout card() {
        return card(body);
    }

    LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setTag("card");
        box.setPadding(t.dp(16), t.dp(16), t.dp(16), t.dp(16));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.bottomMargin = t.dp(14);
        parent.addView(box, lp);
        t.paint(box);
        return box;
    }

    LinearLayout cardList() {
        return cardList(body);
    }

    LinearLayout cardList(LinearLayout parent) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setTag("card-list");
        box.setClipToOutline(true);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.bottomMargin = t.dp(14);
        parent.addView(box, lp);
        t.paint(box);
        return box;
    }

    void divider(LinearLayout parent) {
        View line = new View(a);
        line.setTag("line");
        parent.addView(line, new LinearLayout.LayoutParams(-1, Math.max(1, t.dp(1))));
        t.paint(line);
    }

    TextView badge(String text, boolean secondary) {
        TextView v = new TextView(a);
        v.setTag(secondary ? "badge-sec" : "badge-pri");
        v.setText(text);
        v.setPadding(t.dp(9), t.dp(3), t.dp(9), t.dp(3));
        t.paint(v);
        return v;
    }

    TextView dangerBadge(String text) {
        TextView v = new TextView(a);
        v.setTag("badge-danger");
        v.setText(text);
        v.setPadding(t.dp(9), t.dp(3), t.dp(9), t.dp(3));
        t.paint(v);
        return v;
    }

    View cardRow(
            LinearLayout card,
            String name,
            String detail,
            String badgeText,
            boolean badgeSecondary,
            Runnable action) {
        if (card.getChildCount() > 0) divider(card);
        LinearLayout v = (LinearLayout) a.getLayoutInflater().inflate(R.layout.item_setting, card, false);
        v.setPadding(t.dp(16), t.dp(2), t.dp(14), t.dp(2));
        ((TextView) v.findViewById(R.id.label)).setText(name);
        TextView hint = v.findViewById(R.id.detail);
        hint.setText(detail);
        if (detail == null || detail.isEmpty()) hint.setVisibility(View.GONE);
        if (badgeText != null && !badgeText.isEmpty()) {
            TextView mark = badge(badgeText, badgeSecondary);
            LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
            blp.setMarginStart(t.dp(8));
            v.addView(mark, v.getChildCount() - 1, blp);
        }
        if (action == null) v.findViewById(R.id.chevron).setVisibility(View.GONE);
        else v.setOnClickListener(b -> action.run());
        card.addView(v);
        t.paint(v);
        return v;
    }

    View cardRow(LinearLayout card, String name, Runnable action) {
        return cardRow(card, name, "", "", false, action);
    }

    Switch cardSwitch(LinearLayout card, String label, boolean value, Consumer<Boolean> fn) {
        if (card.getChildCount() > 0) divider(card);
        LinearLayout row = (LinearLayout) a.getLayoutInflater().inflate(R.layout.item_choice, card, false);
        row.setPadding(t.dp(16), t.dp(4), t.dp(16), t.dp(4));
        row.<TextView>findViewById(R.id.choiceLabel).setText(label);
        Switch b = row.findViewById(R.id.choice);
        b.setContentDescription(label);
        b.setChecked(value);
        b.jumpDrawablesToCurrentState();
        row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.setOnClickListener(
                v -> {
                    if (b.isEnabled()) b.performClick();
                });
        if (fn != null) b.setOnCheckedChangeListener((v, on) -> fn.accept(on));
        card.addView(row);
        t.paint(row);
        return b;
    }

    HorizontalScrollView pillRow(
            LinearLayout parent, List<String> labels, int selectedIndex, IntConsumer onSelect) {
        HorizontalScrollView scroller = new HorizontalScrollView(a);
        scroller.setHorizontalScrollBarEnabled(false);
        LinearLayout row = new LinearLayout(a);
        row.setOrientation(LinearLayout.HORIZONTAL);
        row.setGravity(Gravity.CENTER_VERTICAL);
        scroller.addView(row, new ViewGroup.LayoutParams(-2, -2));
        List<Button> buttons = new ArrayList<>();
        Runnable[] sync = {null};
        int[] current = {Math.max(0, Math.min(selectedIndex, Math.max(0, labels.size() - 1)))};
        sync[0] =
                () -> {
                    for (int i = 0; i < buttons.size(); i++) {
                        Button b = buttons.get(i);
                        boolean active = i == current[0];
                        b.setSelected(active);
                        b.setTypeface(t.face, active ? Typeface.BOLD : Typeface.NORMAL);
                        b.setTextColor(active ? t.primaryContrast : t.textMuted);
                        b.setBackground(
                                active
                                        ? t.pill(t.primary, 0)
                                        : t.pill(t.bgSurface, t.border));
                    }
                };
        for (int i = 0; i < labels.size(); i++) {
            int idx = i;
            Button b = (Button) a.getLayoutInflater().inflate(R.layout.item_tab, row, false);
            b.setText(labels.get(i));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            if (i > 0) lp.setMarginStart(t.dp(6));
            row.addView(b, lp);
            t.paint(b);
            buttons.add(b);
            b.setOnClickListener(
                    v -> {
                        current[0] = idx;
                        sync[0].run();
                        if (onSelect != null) onSelect.accept(idx);
                    });
        }
        sync[0].run();
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
        slp.topMargin = t.dp(4);
        slp.bottomMargin = t.dp(8);
        parent.addView(scroller, slp);
        return scroller;
    }

    LinearLayout emptyCard(String icon, String title, String detail) {
        LinearLayout box = card();
        box.setGravity(Gravity.CENTER_HORIZONTAL);
        box.setPadding(t.dp(16), t.dp(36), t.dp(16), t.dp(36));
        TextView emo = new TextView(a);
        emo.setText(icon);
        emo.setTextSize(28);
        emo.setGravity(Gravity.CENTER);
        box.addView(emo);
        TextView head = new TextView(a);
        head.setTag("heading");
        head.setText(title);
        head.setGravity(Gravity.CENTER);
        head.setPadding(0, t.dp(8), 0, t.dp(4));
        box.addView(head);
        TextView sub = new TextView(a);
        sub.setTag("muted");
        sub.setText(detail);
        sub.setGravity(Gravity.CENTER);
        box.addView(sub);
        t.paint(box);
        return box;
    }

    View row(String name, String detail, Runnable action) {
        View v = add(R.layout.item_setting);
        ((TextView) v.findViewById(R.id.label)).setText(name);
        TextView hint = v.findViewById(R.id.detail);
        hint.setText(detail);
        if (detail == null || detail.isEmpty()) hint.setVisibility(View.GONE);
        if (action == null) v.findViewById(R.id.chevron).setVisibility(View.GONE);
        else v.setOnClickListener(b -> action.run());
        t.paint(v);
        return v;
    }

    View row(String name, Runnable action) {
        return row(name, "", action);
    }

    EditText input(String label, String value, int max) {
        if (!label.isEmpty()) text(label);
        EditText e = add(R.layout.item_input);
        e.setContentDescription(label);
        e.setFilters(new InputFilter[] {new InputFilter.LengthFilter(max)});
        e.setText(value);
        e.setSaveEnabled(false);
        return e;
    }

    Switch toggle(String label, boolean value, Consumer<Boolean> changed) {
        Switch button = add(R.layout.item_switch);
        button.setText(label);
        button.setChecked(value);
        if (changed != null) button.setOnCheckedChangeListener((v, on) -> changed.accept(on));
        return button;
    }

    Switch check(String label, boolean value, Consumer<Boolean> fn) {
        LinearLayout row = add(R.layout.item_choice);
        row.<TextView>findViewById(R.id.choiceLabel).setText(label);
        Switch b = row.findViewById(R.id.choice);
        b.setContentDescription(label);
        b.setChecked(value);
        b.jumpDrawablesToCurrentState();
        row.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.setOnClickListener(
                v -> {
                    if (b.isEnabled()) b.performClick();
                });
        if (fn != null) b.setOnCheckedChangeListener((v, on) -> fn.accept(on));
        return b;
    }

    Button action(String title, Runnable fn) {
        return action(footer, title, fn);
    }

    Button action(LinearLayout parent, String title, Runnable fn) {
        Button b = (Button) a.getLayoutInflater().inflate(R.layout.item_action, parent, false);
        b.setText(title);
        b.setOnClickListener(v -> fn.run());
        parent.addView(b);
        t.paint(b);
        return b;
    }

    SeekBar slider(
            String title,
            int min,
            int max,
            int value,
            String unit,
            boolean live,
            IntConsumer onChange) {
        return slider(title, min, max, value, unit, live, null, onChange);
    }

    SeekBar slider(
            String title,
            int min,
            int max,
            int value,
            String unit,
            boolean live,
            IntConsumer onPreview,
            IntConsumer onChange) {
        View v = add(R.layout.item_slider);
        TextView label = v.findViewById(R.id.value);
        ((TextView) v.findViewById(R.id.label)).setText(title);
        SeekBar bar = v.findViewById(R.id.slider);
        v.findViewById(R.id.limits).setVisibility(View.VISIBLE);
        v.<TextView>findViewById(R.id.minimum).setText(String.valueOf(min).concat(unit));
        v.<TextView>findViewById(R.id.maximum).setText(String.valueOf(max).concat(unit));
        bar.setContentDescription(title);
        bar.setMax(max - min);
        bar.setProgress(value - min);
        label.setText(value + unit);
        bar.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    boolean dragging;

                    public void onStartTrackingTouch(SeekBar b) {
                        dragging = true;
                    }

                    public void onProgressChanged(SeekBar b, int pos, boolean user) {
                        int current = min + pos;
                        label.setText(current + unit);
                        if (onPreview != null) onPreview.accept(current);
                        if (user && (live || !dragging)) onChange.accept(current);
                    }

                    public void onStopTrackingTouch(SeekBar b) {
                        dragging = false;
                        if (!live) onChange.accept(min + b.getProgress());
                    }
                });
        return bar;
    }

    Dropdown select(String title, List<String> values, int position, IntConsumer onSelect) {
        return select(body, title, values, position, onSelect);
    }

    Dropdown select(
            LinearLayout parent,
            String title,
            List<String> values,
            int position,
            IntConsumer onSelect) {
        View row = a.getLayoutInflater().inflate(R.layout.item_dropdown, parent, false);
        parent.addView(row);
        t.paint(row);
        ((TextView) row.findViewById(R.id.label)).setText(title);
        Dropdown box = row.findViewById(R.id.dropdown);
        box.setContentDescription(title);
        box.bind(this, values, position, onSelect);
        return box;
    }

    EditText inline(String title, String value, boolean numeric) {
        View row = add(R.layout.item_inline_input);
        ((TextView) row.findViewById(R.id.label)).setText(title);
        EditText field = row.findViewById(R.id.field);
        field.setContentDescription(title);
        field.setText(value);
        field.setFilters(new InputFilter[] {new InputFilter.LengthFilter(numeric ? 6 : 5)});
        if (!numeric) {
            field.setInputType(
                    android.text.InputType.TYPE_CLASS_DATETIME
                            | android.text.InputType.TYPE_DATETIME_VARIATION_TIME);
            field.setHint("HH:mm");
            field.setOnClickListener(
                    v -> {
                        String[] pair = field.getText().toString().split(":");
                        int h = 0, m = 0;
                        try {
                            h = Integer.parseInt(pair[0]);
                            m = Integer.parseInt(pair[1]);
                        } catch (RuntimeException ignored) {
                        }
                        new TimePickerDialog(
                                        a,
                                        (picker, hour, minute) ->
                                                field.setText(
                                                        String.format(
                                                                Locale.ROOT,
                                                                "%02d:%02d",
                                                                hour,
                                                                minute)),
                                        Math.max(0, Math.min(h, 23)),
                                        Math.max(0, Math.min(m, 59)),
                                        true)
                                .show();
                    });
            field.setShowSoftInputOnFocus(false);
        }
        return field;
    }

    <T> void load(Callable<T> job, Consumer<T> render) {
        clear();
        int generation = loadVersion;
        if (inline != null) inline.preparing("보안 입력 준비 중…");
        else text("불러오는 중…");
        a.run(
                job,
                x -> {
                    if (open() && generation == loadVersion) {
                        clear();
                        render.accept(x);
                    }
                },
                e -> {
                    if (!open() || generation != loadVersion) return;
                    clear();
                    text(a.error(e));
                    row("다시 시도", () -> load(job, render));
                });
    }

    void lock(boolean value) {
        saving = value;
        if (inline != null || actionCard != null) return;
        dialog.setCancelable(!value);
        if (value) dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
        else dialog.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
    }

    <T> void save(Callable<T> task, Consumer<T> success) {
        if (saving) return;
        lock(true);
        a.run(
                task,
                result -> {
                    lock(false);
                    if (open()) success.accept(result);
                },
                e -> {
                    lock(false);
                    a.notice(a.error(e));
                });
    }

    void invoke(
            String url, JSONObject body, Consumer<JSONObject> result, Consumer<Exception> failed) {
        if (saving) return;
        Gateway api = a.api;
        lock(true);
        a.run(
                () -> api.post(url, body),
                r -> {
                    lock(false);
                    if (open()) result.accept(r);
                },
                e -> {
                    lock(false);
                    if (!open()) return;
                    if (!(e instanceof Gateway.Failure f) || !f.code.equals("tool_first_use")) {
                        failed.accept(e);
                        return;
                    }
                    try {
                        JSONObject info = new JSONObject(f.detail);
                        String nonce = info.getString("nonce");
                        Page approve = new Page(a, "도구 최초 실행 확인", Size.COMPACT);
                        approve.heading(info.getString("name"));
                        approve.text(
                                "사용 권한 · "
                                        + Approvals.permissions(
                                                t, Json.arr(info, "operations"), false)
                                        + "\n외부·LAN 통신이 가능합니다. "
                                        + info.optString("account", ""));
                        approve.text("자동 승인은 이후 실행에도 적용됩니다.");
                        boolean[] sent = {false};
                        approve.dialog.setOnCancelListener(
                                d -> failed.accept(new java.io.IOException("실행을 취소했습니다.")));
                        approve.action("거절", () -> approve.dialog.cancel());
                        for (String mode : new String[] {"once", "auto"})
                            approve.action(
                                    approve.body,
                                    mode.equals("once") ? "이번만 허용" : "자동 승인",
                                    () -> {
                                        if (sent[0] || !open()) return;
                                        sent[0] = true;
                                        approve.close();
                                        lock(true);
                                        a.run(
                                                () -> api.consent(url, body, nonce, mode),
                                                r -> {
                                                    lock(false);
                                                    if (open()) result.accept(r);
                                                },
                                                err -> {
                                                    lock(false);
                                                    failed.accept(err);
                                                });
                                    });
                        a.ui.postDelayed(
                                () -> {
                                    if (approve.open() && !sent[0]) approve.dialog.cancel();
                                },
                                Approvals.WAIT_MS);
                    } catch (Exception invalid) {
                        failed.accept(e);
                    }
                });
    }

    static void confirm(MainActivity a, String question, String label, Runnable yes) {
        Page p = new Page(a, "확인", Size.COMPACT);
        p.text(question);
        p.action("취소", p::close);
        Button b =
                p.action(
                        label,
                        () -> {
                            p.close();
                            yes.run();
                        });
        if (label.contains("삭제")) b.setTextColor(p.t.red);
    }

    static void edit(
            MainActivity a,
            String title,
            String initial,
            int limit,
            BiConsumer<Page, String> done) {
        Page p = new Page(a, title, Size.EXPANDED);
        EditText e =
                (EditText)
                        a.getLayoutInflater()
                                .inflate(R.layout.view_editor, (ViewGroup) p.page, false);
        e.setContentDescription(title);
        e.setFilters(new InputFilter[] {new InputFilter.LengthFilter(limit)});
        e.setText(initial);
        p.t.paint(e);
        LinearLayout host = (LinearLayout) p.page;
        host.removeView(p.page.findViewById(R.id.scroll));
        host.addView(e, 2, new LinearLayout.LayoutParams(-1, 0, 1));
        p.action("취소", p::close);
        p.action("완료", () -> done.accept(p, e.getText().toString()));
    }
}
