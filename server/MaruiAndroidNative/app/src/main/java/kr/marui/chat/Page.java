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

    Page(MainActivity a, String title) {
        this(a, title, false);
    }

    Page(MainActivity a, String title, boolean drawer) {
        this.a = a;
        t = a.theme;
        dialog = new Dialog(a, android.R.style.Theme_Material_Light_Dialog_NoActionBar);
        page =
                a.getLayoutInflater()
                        .inflate(drawer ? R.layout.view_drawer : R.layout.view_page, null);
        dialog.setContentView(page);
        body = page.findViewById(drawer ? R.id.sessions : R.id.body);
        footer = page.findViewById(drawer ? R.id.bottom : R.id.decisions);
        if (!drawer) {
            ((TextView) page.findViewById(R.id.pageTitle)).setText(title);
            click(page, R.id.back, this::close);
            click(
                    page,
                    R.id.close,
                    () -> {
                        if (!saving) a.closePages();
                    });
            footer.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        }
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
        boolean drawer = d.findViewById(R.id.drawer) != null;
        int width = a.getResources().getConfiguration().screenWidthDp;
        w.setGravity(drawer ? Gravity.START | Gravity.CENTER_VERTICAL : Gravity.CENTER);
        int px =
                drawer && a.wide()
                        ? a.theme.dp(
                                Math.min(width * .8f, Math.max(320f, Math.min(width * .35f, 384f))))
                        : !drawer && width > 640
                                ? a.theme.dp(Math.min(width - 24, 940))
                                : ViewGroup.LayoutParams.MATCH_PARENT;
        w.setLayout(px, ViewGroup.LayoutParams.MATCH_PARENT);
    }

    boolean open() {
        return dialog.isShowing();
    }

    void close() {
        if (!saving) dialog.dismiss();
    }

    void clear() {
        body.removeAllViews();
        footer.removeAllViews();
    }

    <T extends View> T add(int layout) {
        T v = (T) a.getLayoutInflater().inflate(layout, body, false);
        body.addView(v);
        t.paint(v);
        return v;
    }

    TextView text(CharSequence label) {
        TextView v = add(R.layout.item_text);
        v.setText(label);
        return v;
    }

    TextView heading(String label) {
        TextView v = text(label);
        v.setTypeface(Typeface.DEFAULT_BOLD);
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

    CheckBox check(String label, boolean value, Consumer<Boolean> fn) {
        CheckBox b = add(R.layout.item_choice);
        b.setText(label);
        b.setChecked(value);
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

    View select(String title, List<String> values, int position, IntConsumer onSelect) {
        View v =
                row(
                        title,
                        values.isEmpty() ? "선택할 항목 없음" : values.get(Math.max(0, position)),
                        null);
        if (values.isEmpty()) return v;
        TextView mark = v.findViewById(R.id.chevron);
        mark.setVisibility(View.VISIBLE);
        mark.setText("⌄");
        LinearLayout list =
                (LinearLayout) a.getLayoutInflater().inflate(R.layout.view_choices, body, false);
        list.setVisibility(View.GONE);
        body.addView(list);
        v.setOnClickListener(
                x -> {
                    list.setVisibility(
                            list.getVisibility() == View.GONE ? View.VISIBLE : View.GONE);
                    if (list.getVisibility() == View.VISIBLE)
                        list.getChildAt(Math.max(0, position)).requestFocus();
                });
        t.paint(v);

        for (int i = 0; i < values.size(); i++) {
            int index = i;
            Button b =
                    action(
                            list,
                            values.get(i),
                            () -> {
                                list.setVisibility(View.GONE);
                                ((TextView) v.findViewById(R.id.detail)).setText(values.get(index));
                                for (int j = 0; j < list.getChildCount(); j++)
                                    list.getChildAt(j)
                                            .setBackground(
                                                    j == index ? t.shape(t.soft, 8, false) : null);
                                onSelect.accept(index);
                            });
            b.getLayoutParams().width = -1;
            b.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            if (i == position) b.setBackground(t.shape(t.soft, 8, false));
            b.setOnKeyListener(
                    (item, k, e) -> {
                        if (e.getAction() != KeyEvent.ACTION_DOWN) return false;
                        if (k == KeyEvent.KEYCODE_ESCAPE) {
                            list.setVisibility(View.GONE);
                            v.requestFocus();
                            return true;
                        }
                        if (k == KeyEvent.KEYCODE_MOVE_HOME || k == KeyEvent.KEYCODE_MOVE_END) {
                            list.getChildAt(
                                            k == KeyEvent.KEYCODE_MOVE_HOME
                                                    ? 0
                                                    : list.getChildCount() - 1)
                                    .requestFocus();
                            return true;
                        }
                        return false;
                    });
        }
        return v;
    }

    <T> void load(Callable<T> job, Consumer<T> render) {
        clear();
        text("불러오는 중…");
        a.run(
                job,
                x -> {
                    if (open()) {
                        clear();
                        render.accept(x);
                    }
                },
                e -> {
                    if (!open()) return;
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
