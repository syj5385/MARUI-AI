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
    boolean saving, compact;
    private int loadVersion;

    View persistentHeader;
    final List<Button> tabButtons = new ArrayList<>();

    void compact() {
        compact = true;
        page.setTag(R.id.page, this);
        resize(a, dialog);
    }

    final SessionDrawer drawer;

    Page(MainActivity a, SessionDrawer drawer) {
        this.a = a;
        t = a.theme;
        this.drawer = drawer;
        dialog = null;
        page = drawer.panel;
        body = page.findViewById(R.id.sessions);
        footer = page.findViewById(R.id.bottom);
        t.paint(page);
    }

    Page(MainActivity a, String title) {
        this.a = a;
        t = a.theme;
        drawer = null;
        dialog = new Dialog(a, android.R.style.Theme_Material_Light_Dialog_NoActionBar);
        page = a.getLayoutInflater().inflate(R.layout.view_page, null);
        dialog.setContentView(page);
        body = page.findViewById(R.id.body);
        footer = page.findViewById(R.id.decisions);
        ((TextView) page.findViewById(R.id.pageTitle)).setText(title);
        click(page, R.id.back, this::close);
        click(
                page,
                R.id.close,
                () -> {
                    if (!saving) a.closePages();
                });
        footer.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        dialog.setOnDismissListener(d -> a.dialogs.remove(dialog));
        dialog.setCanceledOnTouchOutside(true);
        Window window = dialog.getWindow();
        window.setBackgroundDrawable(new ColorDrawable(Color.TRANSPARENT));
        window.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE);
        a.dialogs.add(dialog);
        dialog.show();
        resize(a, dialog);
        t.paint(page);
        t.window(window);
    }

    static void resize(MainActivity a, Dialog d) {
        Window w = d.getWindow();
        int width = a.getResources().getConfiguration().screenWidthDp;
        w.setGravity(Gravity.CENTER);
        int height = a.getResources().getConfiguration().screenHeightDp;
        View panel = d.findViewById(R.id.page);
        boolean compact =
                panel != null && panel.getTag(R.id.page) instanceof Page owner && owner.compact;
        boolean floating = width > 640 || compact;
        int side =
                floating
                        ? a.theme.dp(Math.min(width - 32, compact ? 520 : 940))
                        : WindowManager.LayoutParams.MATCH_PARENT;
        int high =
                floating
                        ? a.theme.dp(Math.max(120, Math.min(height - 32, compact ? 610 : 736)))
                        : WindowManager.LayoutParams.MATCH_PARENT;
        w.setLayout(side, high);
        if (panel != null) {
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
        }
    }

    boolean open() {
        return drawer != null ? drawer.menu != null && drawer.menu.p == this : dialog.isShowing();
    }

    void close() {
        if (drawer != null) {
            if (open()) drawer.close(true);
        } else if (!saving) dialog.dismiss();
    }

    void clear() {
        loadVersion++;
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
        LinearLayout nav = add(R.layout.item_vertical);
        persistentHeader = nav;
        List<Button> buttons = tabButtons;
        buttons.clear();
        int width = Math.min(a.getResources().getConfiguration().screenWidthDp, 940);
        int perRow = Math.max(2, Math.min(names.size(), (width - 32) / Math.max(83, t.font * 5)));
        LinearLayout row = null;
        for (int i = 0; i < names.size(); i++) {
            if (i % perRow == 0) {
                row =
                        (LinearLayout)
                                a.getLayoutInflater().inflate(R.layout.item_horizontal, nav, false);
                nav.addView(row);
            }
            int index = i;
            Button button = (Button) a.getLayoutInflater().inflate(R.layout.item_tab, row, false);
            row.addView(button);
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
                            b.setTextColor(current ? t.approvalAction : t.muted);
                            android.graphics.drawable.GradientDrawable mark =
                                    t.shape(current ? t.accent : t.border, 0, false);
                            mark.setBounds(0, 0, t.dp(48), t.dp(current ? 2 : 1));
                            b.setCompoundDrawables(null, null, null, mark);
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

    CheckBox check(String label, boolean value, Consumer<Boolean> fn) {
        LinearLayout row = add(R.layout.item_choice);
        row.<TextView>findViewById(R.id.choiceLabel).setText(label);
        CheckBox b = row.findViewById(R.id.choice);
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

    void slider(
            String title,
            int min,
            int max,
            int value,
            String unit,
            boolean live,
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
                        label.setText((min + pos) + unit);
                        if (user && (live || !dragging)) onChange.accept(min + pos);
                    }

                    public void onStopTrackingTouch(SeekBar b) {
                        dragging = false;
                        if (!live) onChange.accept(min + b.getProgress());
                    }
                });
    }

    Spinner select(String title, List<String> values, int position, IntConsumer onSelect) {
        View row = add(R.layout.item_dropdown);
        ((TextView) row.findViewById(R.id.label)).setText(title);
        Spinner box = row.findViewById(R.id.dropdown);
        box.setContentDescription(title);
        box.setPopupBackgroundDrawable(t.shape(t.surface, 10, true));
        box.setBackgroundTintList(android.content.res.ColorStateList.valueOf(t.muted));
        ArrayAdapter<String> adapter =
                new ArrayAdapter<>(a, R.layout.item_model_option, values) {
                    public View getView(int i, View v, ViewGroup g) {
                        View item = super.getView(i, v, g);
                        t.paint(item);
                        return item;
                    }

                    public View getDropDownView(int i, View v, ViewGroup g) {
                        View item = super.getDropDownView(i, v, g);
                        t.paint(item);
                        item.setBackgroundColor(
                                i == box.getSelectedItemPosition() ? t.soft : t.surface);
                        return item;
                    }
                };
        box.setAdapter(adapter);
        if (values.isEmpty()) {
            box.setEnabled(false);
            return box;
        }
        int initial = Math.min(values.size() - 1, Math.max(0, position));
        box.setSelection(initial, false);
        box.setOnItemSelectedListener(
                new AdapterView.OnItemSelectedListener() {
                    int selected = initial;

                    public void onNothingSelected(AdapterView<?> v) {}

                    public void onItemSelected(AdapterView<?> parent, View view, int i, long id) {
                        if (i == selected
                                || i < 0
                                || saving
                                || !open()
                                || !box.isAttachedToWindow()) return;
                        selected = i;
                        onSelect.accept(i);
                    }
                });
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
        text("불러오는 중…");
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
                        Page approve = new Page(a, "도구 최초 실행 확인");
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
                                90000);
                    } catch (Exception invalid) {
                        failed.accept(e);
                    }
                });
    }

    static void confirm(MainActivity a, String question, String label, Runnable yes) {
        Page p = new Page(a, "확인");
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
        Page p = new Page(a, title);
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
