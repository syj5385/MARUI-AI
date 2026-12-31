package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.content.ClipData;
import android.content.ClipboardManager;
import android.net.Uri;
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
        LinearLayout panes = new LinearLayout(a);
        root.addView(panes, index, params);
        sidebar = new LinearLayout(a);
        sidebar.setOrientation(LinearLayout.VERTICAL);
        int pad = p.t.dp(12);
        sidebar.setPadding(pad, pad, pad, 0);
        panes.addView(sidebar, new LinearLayout.LayoutParams(0, -1, 4));
        panes.addView(detail, new LinearLayout.LayoutParams(0, -1, 6));
        search = (EditText) a.getLayoutInflater().inflate(R.layout.item_input, sidebar, false);
        search.setHint("이름 또는 사용처 검색");
        search.setSingleLine();
        search.setSaveEnabled(false);
        sidebar.addView(search);
        p.t.paint(search);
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
        panes.addOnLayoutChangeListener((v,l,t,r,b,ol,ot,or,ob) -> {
            boolean split = r - l >= p.t.dp(720);
            if (wide != split) {
                wide = split;
                layout();
                renderList();
            }
        });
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
        if (editing) show(selected, selected != null);
        else if (signedIn && !wide && showingDetail) show(selected, false);
        else p.close();
    }

    void layout() {
        sidebar.setVisibility(signedIn && (wide || !showingDetail) ? View.VISIBLE : View.GONE);
        detail.setVisibility(!signedIn || wide || showingDetail ? View.VISIBLE : View.GONE);
        if (!signedIn || editing) return;
        p.footer.removeAllViews();
        if (wide || !showingDetail) p.action("새 키 만들기", () -> edit(null));
        else p.action("목록", () -> show(selected, false));
        if (selected != null && (wide || showingDetail)) {
            if (selected.optBoolean("can_copy")) p.action("키 복사", this::copy);
            if (!selected.optBoolean("protected")) p.action("편집", () -> edit(selected));
        }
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
                return admin.get(KEYS);
            }, data -> {
                keys.addAll(rows(data, "data"));
                signedIn = true;
                show(keys.isEmpty() ? null : keys.get(0), false);
            });
        });
    }

    void renderList() {
        list.removeAllViews();
        String filter = search.getText().toString().trim().toLowerCase(Locale.ROOT);
        for (JSONObject item : keys) {
            String label = str(item, "purpose") + "\n" + str(item, "display_name");
            if (!label.toLowerCase(Locale.ROOT).contains(filter)) continue;
            Button row = p.action(list, label.trim(), () -> show(item, true));
            row.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
            row.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
            row.setSingleLine(false);
            row.setMaxLines(3);
            row.setMinHeight(p.t.dp(64));
            row.setEnabled(!editing);
            if (wide && item == selected) row.setBackground(p.t.shape(p.t.secondarySoft, 12, false));
        }
        if (list.getChildCount() == 0) p.action(list, "표시할 키가 없습니다", () -> {}).setEnabled(false);
    }

    void show(JSONObject item, boolean open) {
        selected = item;
        editing = false;
        showingDetail = open;
        p.clear();
        if (item == null) p.text("새 키를 만들어 시작하세요.");
        else {
            p.heading(str(item, "purpose"));
            p.text("이름   " + str(item, "display_name", "미지정"));
            p.text("키 ID   " + str(item, "owner_id"));
            p.text("발급일   " + str(item, "created_at").split("T")[0]);
            p.heading("모델 접근");
            JSONArray models = arr(item, "backends");
            for (int i = 0; i < models.length(); i++) p.text(backend(models.optString(i)));
            if (item.optBoolean("protected")) p.text("보호된 키입니다.");
            if (!item.optBoolean("can_copy")) p.text("원본이 없어 복사할 수 없습니다.");
        }
        detail.scrollTo(0, 0);
        layout();
        renderList();
    }

    void copy() {
        String path = KEYS + "/" + Uri.encode(str(selected, "owner_id")) + "/copy";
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
        boolean previous = showingDetail;
        editing = showingDetail = true;
        p.clear();
        layout();
        renderList();
        p.heading(fresh ? "새 키 만들기" : "키 편집");
        EditText name = p.input("이름", str(item, "display_name"), 120);
        EditText purpose = p.input("사용처", str(item, "purpose"), 120);
        name.setSingleLine();
        purpose.setSingleLine();
        p.heading("모델 접근");
        Set<String> enabled = new HashSet<>();
        JSONArray backends = arr(item, "backends");
        for (int i = 0; i < backends.length(); i++) enabled.add(backends.optString(i));
        Switch[] choices = new Switch[MODELS.length];
        for (int i = 0; i < MODELS.length; i++) {
            boolean active = fresh ? i == 0 : enabled.contains(MODELS[i]);
            choices[i] = p.check(backend(MODELS[i]), active, null);
        }
        p.action("취소", () -> show(selected, previous));
        p.action(fresh ? "키 발급" : "저장", () -> {
            String who = name.getText().toString().trim(), use = purpose.getText().toString().trim();
            if (fresh && who.isEmpty()) { name.setError("이름을 입력하세요."); return; }
            if (use.isEmpty()) { purpose.setError("사용처를 입력하세요."); return; }
            JSONArray access = new JSONArray();
            for (int i = 0; i < choices.length; i++) if (choices[i].isChecked()) access.put(MODELS[i]);
            if (access.length() == 0) { a.notice("모델을 선택하세요."); return; }
            JSONObject body = obj("display_name", who, "purpose", use, "access", access);
            request(() -> fresh ? admin.post(KEYS, body)
                    : admin.patch(KEYS + "/" + Uri.encode(str(item, "owner_id")), body), saved -> {
                if (fresh) keys.add(0, saved);
                else keys.set(keys.indexOf(item), saved);
                search.setText("");
                show(saved, true);
                a.notice(fresh ? "새 키를 발급했습니다." : "저장했습니다.");
            });
        });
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
