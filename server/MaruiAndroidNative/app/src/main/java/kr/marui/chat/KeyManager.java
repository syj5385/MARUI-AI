package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.net.Uri;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.text.TextUtils;
import android.os.PersistableBundle;
import android.text.InputType;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Consumer;
import org.json.*;

final class KeyManager {
    static final String KEYS = "/v1/admin/keys";
    static final String[] MODELS = {"codex", "antigravity", "claude"};
    final MainActivity a;
    final Page p;
    final Gateway admin;
    final ExecutorService requests = Executors.newSingleThreadExecutor();
    final ScrollView detail;
    final LinearLayout sidebar, list;
    final EditText search;
    final FrameLayout panes;
    final DialogPanel sheet;
    final TextView count, add;
    final View shade, handle, edge;
    boolean creating;
    int paneWidth;
    final List<JSONObject> keys = new ArrayList<>();
    JSONObject selected;
    boolean signedIn, wide, showingDetail, editing;

    KeyManager(MainActivity activity, String origin) {
        this(activity, new Gateway(origin));
    }

    KeyManager(MainActivity activity, Gateway client) {
        a = activity;
        admin = client;
        p = new Page(a, "키 관리", Page.Size.EXPANDED);
        p.dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        p.dialog.setOnDismissListener(d -> {
            a.dialogs.remove(p.dialog);
            requests.execute(() -> {
                try { if (admin.hasAdminSession()) admin.post("/v1/admin/logout", null); }
                catch (Exception ignored) {}
                finally { admin.close(); }
            });
            requests.shutdown();
        });
        detail = p.page.findViewById(R.id.scroll);
        LinearLayout root = (LinearLayout) p.page;
        int index = root.indexOfChild(detail);
        ViewGroup.LayoutParams params = detail.getLayoutParams();
        root.removeView(detail);
        LinearLayout header = root.findViewById(R.id.pageHeader);
        header.getLayoutParams().height = dp(78);
        header.<TextView>findViewById(R.id.pageTitle).setTextSize(22);
        root.findViewById(R.id.close).setVisibility(View.GONE);
        add = action("새 키 만들기", R.drawable.ic_add, true, () -> edit(null));
        header.addView(add);
        header.setPadding(0, 0, dp(18), 0);
        panes = new FrameLayout(a) {
            @Override protected void onMeasure(int widthSpec, int heightSpec) {
                int width = MeasureSpec.getSize(widthSpec);
                if (width != paneWidth) {
                    paneWidth = width;
                    wide = width >= dp(720);
                    KeyManager.this.layout();
                    renderList();
                }
                super.onMeasure(widthSpec, heightSpec);
            }
        };
        root.addView(panes, index, params);
        sidebar = column();
        panes.addView(sidebar);
        edge = new View(a);
        edge.setBackgroundColor(p.t.border);
        panes.addView(edge);
        shade = new View(a);
        shade.setBackgroundColor(0x550c192d);
        shade.setOnClickListener(v -> show(selected, false));
        panes.addView(shade);
        sheet = new DialogPanel(a, null);
        sheet.setOrientation(LinearLayout.VERTICAL);
        sheet.setClickable(true);
        panes.addView(sheet);
        handle = new View(a);
        handle.setBackground(p.t.shape(p.t.border, 3, false));
        LinearLayout.LayoutParams grip = new LinearLayout.LayoutParams(dp(38), dp(4));
        grip.gravity = Gravity.CENTER_HORIZONTAL;
        grip.topMargin = dp(12);
        sheet.addView(handle, grip);
        root.removeView(p.footer);
        sheet.addView(detail, new LinearLayout.LayoutParams(-1, -2, 1));
        detail.setFillViewport(false);
        sheet.addView(p.footer);
        search = (EditText) a.getLayoutInflater().inflate(R.layout.item_input, sidebar, false);
        search.setHint("사용처 또는 이름 검색");
        search.setSingleLine();
        search.setSaveEnabled(false);
        sidebar.addView(search);
        p.t.paint(search);
        search.setTextSize(14);
        search.setBackground(p.t.shape(p.t.bgSubtle, 10, false));
        search.setCompoundDrawablesWithIntrinsicBounds(drawable(R.drawable.ic_keys_search, p.t.textMuted), null, null, null);
        search.setCompoundDrawablePadding(dp(9));
        count = text("내 키", 13, true);
        count.setTextColor(p.t.textMuted);
        count.setPadding(dp(4), dp(20), 0, dp(10));
        sidebar.addView(count);
        search.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            public void onTextChanged(CharSequence s, int start, int before, int count) {}
            public void afterTextChanged(android.text.Editable s) { renderList(); }
        });
        ScrollView scroll = new ScrollView(a);
        sidebar.addView(scroll, new LinearLayout.LayoutParams(-1, 0, 1));
        list = new LinearLayout(a);
        list.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(list);
        MainActivity.click(p.page, R.id.back, this::back);
        MainActivity.click(p.page, R.id.close, p::close);
        p.dialog.setOnKeyListener((d, code, e) -> {
            if (code != KeyEvent.KEYCODE_BACK) return false;
            if (e.getAction() == KeyEvent.ACTION_UP) back();
            return true;
        });
        login();
    }

    void back() {
        if (p.saving) return;
        if (editing) show(selected, !creating && selected != null);
        else if (signedIn && !wide && showingDetail) show(selected, false);
        else p.close();
    }

    int dp(int n) { return p.t.dp(n); }

    LinearLayout column() {
        LinearLayout group = new LinearLayout(a);
        group.setOrientation(LinearLayout.VERTICAL);
        return group;
    }

    LinearLayout line() {
        LinearLayout group = new LinearLayout(a);
        group.setGravity(Gravity.CENTER_VERTICAL);
        return group;
    }

    TextView text(String label, int size, boolean bold) {
        TextView v = new TextView(a);
        v.setTypeface(p.t.face, bold ? Typeface.BOLD : Typeface.NORMAL);
        v.setTextColor(p.t.textMain);
        v.setTextSize(size);
        v.setText(label);
        return v;
    }

    Drawable drawable(int id, int color) {
        Drawable d = a.getDrawable(id).mutate();
        d.setTint(color);
        return d;
    }

    ImageButton icon(int id, String label, Runnable run) {
        ImageButton b = new ImageButton(a);
        b.setImageDrawable(drawable(id, p.t.textMuted));
        b.setBackgroundResource(android.R.drawable.list_selector_background);
        b.setContentDescription(label);
        b.setTooltipText(label);
        b.setMinimumWidth(dp(44));
        b.setMinimumHeight(dp(44));
        b.setPadding(dp(10), dp(10), dp(10), dp(10));
        b.setOnClickListener(v -> run.run());
        return b;
    }

    TextView action(String title, int id, boolean primary, Runnable run) {
        TextView b = text(title, 14, true);
        b.setGravity(Gravity.CENTER);
        b.setMinHeight(dp(44));
        b.setPadding(dp(14), dp(7), dp(14), dp(7));
        b.setBackground(p.t.shape(primary ? p.t.primary : p.t.bgSurface, 24, !primary));
        if (primary) b.setTextColor(p.t.primaryContrast);
        if (id != 0) {
            b.setCompoundDrawablesWithIntrinsicBounds(drawable(id, b.getCurrentTextColor()), null, null, null);
            b.setCompoundDrawablePadding(dp(7));
        }
        b.setOnClickListener(v -> run.run());
        return b;
    }

    void layout() {
        boolean split = signedIn && wide;
        boolean overlay = signedIn && !wide && showingDetail;
        int left = split ? Math.round(paneWidth * .38f) : 0;
        add.setVisibility(signedIn ? View.VISIBLE : View.GONE);
        add.setEnabled(!editing && !overlay);
        sidebar.setVisibility(signedIn ? View.VISIBLE : View.GONE);
        sidebar.setImportantForAccessibility(overlay ? View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS : View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        sidebar.setLayoutParams(new FrameLayout.LayoutParams(split ? left : -1, -1));
        int inset = dp(split ? 20 : 14);
        sidebar.setPadding(inset, dp(split ? 24 : 18), inset, 0);
        FrameLayout.LayoutParams divider = new FrameLayout.LayoutParams(1, -1);
        divider.leftMargin = left;
        edge.setLayoutParams(divider);
        edge.setVisibility(split ? View.VISIBLE : View.GONE);
        shade.setVisibility(overlay ? View.VISIBLE : View.GONE);
        handle.setVisibility(overlay ? View.VISIBLE : View.GONE);
        sheet.setVisibility(signedIn && !wide && !showingDetail ? View.GONE : View.VISIBLE);
        FrameLayout.LayoutParams panel = new FrameLayout.LayoutParams(-1, overlay ? -2 : -1, Gravity.BOTTOM);
        panel.leftMargin = left;
        sheet.setLayoutParams(panel);
        sheet.setBackground(overlay ? p.t.topRounded(p.t.bgSurface, 25, 0) : new android.graphics.drawable.ColorDrawable(p.t.bgSurface));
        int pad = dp(split ? 32 : 19);
        p.body.setPadding(pad, dp(split ? 32 : 16), pad, dp(16));
        p.footer.setPadding(pad, dp(6), pad, dp(18));
        if (signedIn && p.body.getChildAt(0) instanceof LinearLayout title) {
            View close = title.findViewWithTag("sheet-close");
            if (close != null) close.setVisibility(overlay ? View.VISIBLE : View.GONE);
        }
    }

    void title(String label, boolean active) {
        LinearLayout title = line();
        title.addView(text(label, 19, true), new LinearLayout.LayoutParams(0, -2, 1));
        if (active) {
            TextView badge = text("●  사용 중", 12, false);
            badge.setTextColor(0xff087359);
            badge.setBackground(p.t.shape(0xffe5f7f0, 24, false));
            badge.setPadding(dp(10), dp(4), dp(10), dp(4));
            title.addView(badge);
        }
        ImageButton close = icon(R.drawable.ic_close, "닫기", () -> show(selected, false));
        close.setTag("sheet-close");
        close.setVisibility(wide ? View.GONE : View.VISIBLE);
        title.addView(close);
        p.body.addView(title);
    }

    void login() {
        signedIn = editing = showingDetail = false;
        keys.clear();
        selected = null;
        search.setText("");
        p.clear();
        layout();
        p.heading("관리자 로그인");
        p.text(admin.origin);
        EditText password = p.input("관리 비밀번호", "", 256);
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
        p.action("로그인", () -> {
            String value = password.getText().toString();
            if (value.isEmpty()) return;
            password.setText("");
            request(() -> {
                admin.post("/v1/admin/login", obj("password", value));
                return admin.get(KEYS + "?preview=true");
            }, data -> {
                keys.addAll(rows(data, "data"));
                signedIn = true;
                show(keys.isEmpty() ? null : keys.get(0), false);
            });
        });
    }

    String suffix(JSONObject item) {
        String value = str(item, "token_suffix");
        return value.length() == 4 ? value : "••••";
    }

    ImageView tile(String purpose) {
        String use = purpose.toLowerCase(Locale.ROOT);
        int image = R.drawable.ic_key, fill = 0xffe4eeff, ink = 0xff2563eb;
        if (use.matches(".*(폰|phone|android|안드로이드|모바일).*")) {
            image = R.drawable.ic_keys_phone; fill = 0xffdff6ee; ink = 0xff137a63;
        } else if (use.matches(".*(태블릿|패드|tablet|ipad).*")) {
            image = R.drawable.ic_keys_tab; fill = 0xffeee8ff; ink = 0xff7751c5;
        } else if (use.matches(".*(개발|테스트|dev|test).*")) {
            image = R.drawable.ic_keys_code; fill = 0xfffff0d8; ink = 0xffa76a12;
        } else if (use.matches(".*(노트북|데스크톱|윈도우|pc|windows|laptop).*")) image = R.drawable.ic_keys_pc;
        ImageView icon = new ImageView(a);
        icon.setImageDrawable(drawable(image, ink));
        icon.setBackground(p.t.shape(fill, 12, false));
        icon.setScaleType(ImageView.ScaleType.CENTER);
        return icon;
    }

    void renderList() {
        list.removeAllViews();
        String filter = search.getText().toString().trim().toLowerCase(Locale.ROOT);
        for (JSONObject item : keys) {
            String purpose = str(item, "purpose");
            if (!(purpose + " " + str(item, "display_name")).toLowerCase(Locale.ROOT).contains(filter)) continue;
            LinearLayout row = line();
            row.setPadding(dp(6), dp(14), 0, dp(14));
            if (wide && item == selected && !creating)
                row.setBackground(p.t.strokeShape(p.t.secondarySoft, 16, (p.t.secondary & 0xffffff) | 0x40000000));
            row.addView(tile(purpose), dp(42), dp(42));
            LinearLayout labels = column();
            labels.setPadding(dp(10), 0, 0, 0);
            TextView label = text(purpose, 15, true);
            label.setSingleLine();
            label.setEllipsize(TextUtils.TruncateAt.END);
            labels.addView(label);
            TextView sub = text("•••• " + suffix(item) + " · " + arr(item, "backends").length() + "개 모델", 12, false);
            sub.setTextColor(p.t.textMuted);
            labels.addView(sub);
            row.addView(labels, new LinearLayout.LayoutParams(0, -2, 1));
            row.setOnClickListener(v -> show(item, true));
            if (item.optBoolean("can_copy")) row.addView(icon(R.drawable.ic_copy, "키 복사", () -> copy(item)));
            if (!item.optBoolean("protected")) row.addView(icon(R.drawable.ic_edit, "키 편집", () -> edit(item)));
            if (editing) {
                row.setEnabled(false);
                for (int i = 0; i < row.getChildCount(); i++) row.getChildAt(i).setEnabled(false);
            }
            list.addView(row);
        }
        count.setText("내 키  " + list.getChildCount());
        if (list.getChildCount() == 0) list.addView(text("표시할 키가 없습니다.", 14, false));
    }

    void info(String name, View value) {
        LinearLayout row = line();
        row.setPadding(0, dp(15), 0, dp(15));
        TextView label = text(name, 14, false);
        label.setTextColor(p.t.textMuted);
        row.addView(label, dp(78), -2);
        row.addView(value, new LinearLayout.LayoutParams(0, -2, 1));
        p.body.addView(row);
        View divider = new View(a);
        divider.setBackgroundColor(p.t.border);
        p.body.addView(divider, -1, 1);
    }

    void show(JSONObject item, boolean open) {
        selected = item;
        creating = editing = false;
        showingDetail = open;
        p.clear();
        if (item == null) p.text("새 키를 만들어 시작하세요.");
        else {
            title(str(item, "purpose"), true);
            LinearLayout secret = column();
            secret.setBackground(p.t.shape(p.t.bgSubtle, 12, false));
            secret.setPadding(dp(14), dp(14), dp(14), dp(14));
            TextView key = text("Gateway 키", 13, false);
            key.setTextColor(p.t.textMuted);
            secret.addView(key);
            LinearLayout value = line();
            TextView mask = text("•••• •••• " + suffix(item), 15, false);
            mask.setTypeface(Typeface.MONOSPACE);
            value.addView(mask, new LinearLayout.LayoutParams(0, -2, 1));
            if (item.optBoolean("can_copy"))
                value.addView(action("키 복사", R.drawable.ic_copy, false, () -> copy(item)));
            secret.addView(value);
            LinearLayout.LayoutParams box = new LinearLayout.LayoutParams(-1, -2);
            box.topMargin = box.bottomMargin = dp(20);
            p.body.addView(secret, box);
            info("이름", text(str(item, "display_name", "미지정"), 14, false));
            LinearLayout chips = column();
            JSONArray models = arr(item, "backends");
            LinearLayout pair = null;
            for (int i = 0; i < models.length(); i++) {
                if (i % 2 == 0) { pair = line(); chips.addView(pair); }
                TextView chip = text(backend(models.optString(i)), 13, false);
                chip.setBackground(p.t.shape(p.t.bgSubtle, 6, false));
                chip.setPadding(dp(8), dp(4), dp(8), dp(4));
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
                lp.setMargins(0, dp(2), dp(4), dp(2));
                pair.addView(chip, lp);
            }
            info("모델 접근", chips);
            info("발급일", text(str(item, "created_at").split("T")[0].replace("-", ". ") + ".", 14, false));
            if (item.optBoolean("protected")) p.text("보호된 키입니다.");
            else {
                LinearLayout actions = line();
                actions.setGravity(Gravity.END);
                actions.setPadding(0, dp(24), 0, 0);
                actions.addView(action("키 편집", R.drawable.ic_edit, false, () -> edit(item)));
                p.body.addView(actions);
            }
            if (!item.optBoolean("can_copy")) p.text("원본이 없어 복사할 수 없습니다.");
        }
        detail.scrollTo(0, 0);
        layout();
        renderList();
    }

    void copy(JSONObject item) {
        String path = KEYS + "/" + Uri.encode(str(item, "owner_id")) + "/copy";
        request(() -> admin.post(path, null), result -> {
            String token = str(result, "token");
            if (token.isEmpty()) { a.notice("키를 복사할 수 없습니다."); return; }
            ClipData clip = ClipData.newPlainText("Gateway 키", token);
            PersistableBundle extras = new PersistableBundle();
            extras.putBoolean("android.content.extra.IS_SENSITIVE", true);
            clip.getDescription().setExtras(extras);
            a.getSystemService(ClipboardManager.class).setPrimaryClip(clip);
            a.notice("키를 복사했습니다.");
        });
    }

    void edit(JSONObject item) {
        boolean fresh = item == null;
        creating = fresh;
        if (!fresh) selected = item;
        boolean previous = showingDetail;
        editing = showingDetail = true;
        p.clear();
        layout();
        renderList();
        title(fresh ? "새 키 만들기" : "키 편집", false);
        EditText name = p.input("이름", str(item, "display_name"), 120);
        EditText purpose = p.input("사용처", str(item, "purpose"), 120);
        name.setSingleLine();
        purpose.setSingleLine();
        p.heading("모델 접근");
        Set<String> enabled = new HashSet<>();
        JSONArray backends = arr(item, "backends");
        for (int i = 0; i < backends.length(); i++) enabled.add(backends.optString(i));
        CheckBox[] choices = new CheckBox[MODELS.length];
        LinearLayout chips = line();
        p.body.addView(chips);
        for (int i = 0; i < MODELS.length; i++) {
            boolean active = fresh ? i == 0 : enabled.contains(MODELS[i]);
            CheckBox box = new CheckBox(a);
            box.setText(backend(MODELS[i]));
            box.setTextColor(p.t.textMain);
            box.setTextSize(13);
            box.setPadding(0, dp(6), dp(9), dp(6));
            box.setOnCheckedChangeListener((v, checked) -> v.setBackground(p.t.strokeShape(
                    checked ? p.t.secondarySoft : p.t.bgSurface, 9, checked ? p.t.secondary : p.t.border)));
            box.setBackground(p.t.strokeShape(p.t.bgSurface, 9, p.t.border));
            box.setButtonTintList(android.content.res.ColorStateList.valueOf(p.t.secondaryReadable));
            box.setChecked(active);
            box.jumpDrawablesToCurrentState();
            choices[i] = box;
            if (i == 2) {
                chips = line();
                chips.setPadding(0, dp(7), 0, 0);
                p.body.addView(chips);
            }
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
            lp.rightMargin = dp(7);
            chips.addView(box, lp);
        }
        p.footer.addView(action("취소", 0, false, () -> show(selected, previous)));
        p.footer.addView(new View(a), dp(9), 1);
        p.footer.addView(action(fresh ? "키 발급" : "변경 저장", 0, true, () -> {
            String who = name.getText().toString().trim(), use = purpose.getText().toString().trim();
            if (fresh && who.isEmpty()) { name.setError("이름을 입력하세요."); return; }
            if (use.isEmpty()) { purpose.setError("사용처를 입력하세요."); return; }
            JSONArray access = new JSONArray();
            for (int i = 0; i < choices.length; i++) if (choices[i].isChecked()) access.put(MODELS[i]);
            if (access.length() == 0) { a.notice("모델을 선택하세요."); return; }
            JSONObject body = obj("display_name", who, "purpose", use, "access", access);
            request(() -> fresh ? admin.post(KEYS + "?preview=true", body)
                    : admin.patch(KEYS + "/" + Uri.encode(str(item, "owner_id")), body), saved -> {
                if (fresh) keys.add(0, saved);
                else {
                    set(saved, "token_suffix", str(item, "token_suffix"));
                    keys.set(keys.indexOf(item), saved);
                }
                search.setText("");
                show(saved, true);
                a.notice(fresh ? "새 키를 발급했습니다." : "저장했습니다.");
            });
        }));
        detail.scrollTo(0, 0);
    }

    // Admin authentication errors must never trigger the chat session's 401 logout.
    void request(Callable<JSONObject> work, Consumer<JSONObject> success) {
        if (p.saving) return;
        p.lock(true);
        requests.execute(() -> {
            try {
                JSONObject result = work.call();
                a.runOnUiThread(() -> {
                    if (!p.open()) return;
                    p.lock(false);
                    success.accept(result);
                });
            } catch (Exception error) {
                a.runOnUiThread(() -> {
                    if (!p.open()) return;
                    p.lock(false);
                    int status = error instanceof Gateway.Failure f ? f.status : 0;
                    if (status == 401) login();
                    a.notice(switch (status) {
                        case 401 -> "관리 비밀번호를 확인하고 다시 로그인하세요.";
                        case 403 -> "키 관리 권한이 없습니다.";
                        case 422 -> "입력값과 모델 설정을 확인하세요.";
                        case 429 -> "잠시 후 다시 시도하세요.";
                        default -> "요청을 확인하지 못했습니다. 키 관리 목록을 다시 확인하세요.";
                    });
                });
            }
        });
    }
}
