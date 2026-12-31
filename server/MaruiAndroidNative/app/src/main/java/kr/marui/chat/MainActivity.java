package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.view.inputmethod.InputMethodManager;
import android.widget.*;

import androidx.core.view.*;

import org.json.*;

import java.io.*;
import java.util.*;
import java.util.concurrent.*;
import java.util.function.Consumer;

public final class MainActivity extends Activity {
    final Handler ui = new Handler(Looper.getMainLooper());
    final ExecutorService pool = Executors.newFixedThreadPool(8);
    int secureEditors;
    boolean alreadySecure;
    final List<Dialog> dialogs = new ArrayList<>();
    final List<JSONObject> models = new ArrayList<>(), sessions = new ArrayList<>();
    final Map<String, Chat.Draft> drafts = new HashMap<>();
    final Set<String> unread = new HashSet<>();
    volatile Gateway api;
    Appearance theme;
    GatewayKeyStore keys;
    String mobileScope = "";
    SharedPreferences account;
    JSONObject general = obj();
    private View login, shell;
    LinearLayout panes;
    Chat primary, secondary;
    SessionDrawer drawer;
    Media media;
    VideoPreview playing;
    LivePreview live;
    AppUpdater updater;
    volatile int epoch;
    boolean foreground, connected, usageAllowed;
    io.noties.markwon.Markwon markdown;
    private String pendingSession = "", pendingResult = "";
    int nextOffset = -1;
    private int sessionRequest;

    @Override
    public void onCreate(Bundle state) {
        super.onCreate(state);
        WindowCompat.setDecorFitsSystemWindows(getWindow(), false);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        setContentView(R.layout.activity_main);
        View root = findViewById(R.id.root);
        root.setSaveFromParentEnabled(false);
        View statusBar = findViewById(R.id.statusBarInset);
        ViewCompat.setOnApplyWindowInsetsListener(
                root,
                (v, insets) -> {
                    var p =
                            insets.getInsets(
                                    WindowInsetsCompat.Type.systemBars()
                                            | WindowInsetsCompat.Type.ime()
                                            | WindowInsetsCompat.Type.displayCutout());
                    v.setPadding(p.left, 0, p.right, p.bottom);
                    if (statusBar.getLayoutParams().height != p.top) {
                        statusBar.getLayoutParams().height = p.top;
                        statusBar.requestLayout();
                    }
                    boolean ime =
                            insets.isVisible(WindowInsetsCompat.Type.ime())
                                    || insets.getInsets(WindowInsetsCompat.Type.ime()).bottom > 0;
                    setImeVisible(ime);
                    return insets;
                });
        markdown =
                io.noties.markwon.Markwon.builder(this)
                        .usePlugin(new MarkdownBlocks())
                        .usePlugin(io.noties.markwon.ext.strikethrough.StrikethroughPlugin.create())
                        .usePlugin(io.noties.markwon.SoftBreakAddsNewLinePlugin.create())
                        .usePlugin(
                                new io.noties.markwon.AbstractMarkwonPlugin() {
                                    @Override
                                    public void configureConfiguration(
                                            io.noties.markwon.MarkwonConfiguration.Builder
                                                    builder) {
                                        builder.linkResolver((v, url) -> browse(url));
                                    }
                                })
                        .build();
        theme = new Appearance(this);
        keys = new GatewayKeyStore(this);
        login = findViewById(R.id.login);
        shell = findViewById(R.id.shell);
        panes = findViewById(R.id.panes);
        media = new Media(this);
        updater = new AppUpdater(this);
        primary = new Chat(this, panes.getChildAt(0));
        login.findViewById(R.id.menu).setVisibility(View.INVISIBLE);
        login.findViewById(R.id.guide).setVisibility(View.VISIBLE);
        login.findViewById(R.id.keys).setVisibility(View.VISIBLE);
        click(login, R.id.guide, () -> browseLogin("/guides"));
        click(login, R.id.keys, this::openKeys);
        click(login, R.id.issue, this::openKeys);
        click(login, R.id.connect, () -> connect(false));
        click(login, R.id.retryLogin, () -> connect(true));
        EditText field = login.findViewById(R.id.gatewayKey);
        EditText address = login.findViewById(R.id.gatewayAddress);
        address.setText(keys.lastOrigin());
        address.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s, int start, int count, int after) {}
            public void onTextChanged(CharSequence s, int start, int before, int count) {}
            public void afterTextChanged(android.text.Editable s) {
                field.setText("");
                login.findViewById(R.id.retryLogin).setVisibility(View.GONE);
            }
        });
        field.setOnEditorActionListener(
                (v, id, e) -> {
                    if (id == 2 || id == 6) {
                        connect(false);
                        return true;
                    }
                    return false;
                });
        click(
                shell,
                R.id.swap,
                () -> {
                    View first = panes.getChildAt(0);
                    panes.removeView(first);
                    panes.addView(first);
                });
        applyTheme();
        pendingSession = state != null ? state.getString("session", "") : target(getIntent());
        if (state == null) pendingResult = resultTarget(getIntent());
        if (keys.hasKey()) connect(true);
        updater.checkOnLaunch();
    }

    private boolean openWidget() {
        Intent intent=getIntent();
        if(!RequestWidget.OPEN.equals(intent.getAction())) return false;
        intent.setAction(null);
        int id=intent.getIntExtra(android.appwidget.AppWidgetManager.EXTRA_APPWIDGET_ID,0);
        if(!RequestWidget.owns(this,id)) return false;
        JSONObject cfg=RequestWidget.read(this,id);
        String text=RequestWidget.request(cfg,intent.getIntExtra("slot",-1));
        closePages();
        if(secondary!=null) closePane(secondary);
        primary.backToNewChat();
        Runnable fill=()->{
            primary.draft.widgetId=id;
            if (primary.topics.enabled()) primary.topics.open(true);
            primary.prompt.setText(text);
            primary.prompt.setSelection(text.length());
            primary.prompt.requestFocus();
            keyboard(true);
        };
        if(!primary.draft.text.isEmpty() || !primary.draft.files.isEmpty()) {
            if(!text.isEmpty())Page.confirm(this,"새 채팅에 작성 중인 내용이 있습니다. 첨부를 비우고 위젯 요청으로 바꿀까요?","바꾸기",()->{
                primary.draft.files.clear();
                primary.files();
                fill.run();
            });
        } else fill.run();
        return true;
    }

    static String resultTarget(Intent i) {
        String id = i.getStringExtra("result");
        return id != null && id.matches("turn_[0-9a-f]{32}") ? id : "";
    }

    private void openResult() {
        String task=getIntent().getStringExtra("mobile");
        if (connected && task!=null && task.matches("[0-9a-f-]{36}(:[0-9]{1,19})?")) {
            getIntent().removeExtra("mobile");
            String scope=mobileScope;
            run(()->{
                MobileStore store=MobileStore.open(this);
                store.schedules(scope);
                // Older notifications only identify the schedule.
                if (task.length() == 36) return store.latestRun(scope, task);
                return store.notificationRun(scope, task.substring(0,36), task.substring(37));
            },seq->{
                if (seq>0 && scope.equals(mobileScope))
                    new ResultCenter(primary).detail("local:"+seq,null);
            });
            return;
        }
        if (!connected || pendingResult.isEmpty()) return;
        String result = pendingResult;
        pendingResult = "";
        closePages();
        new ResultCenter(primary).detail(result, null);
    }

    static String target(Intent i) {
        String id = i.getStringExtra("session");
        return id != null && id.matches("sess_[0-9a-f]{32}") ? id : "";
    }

    @Override
    protected void onNewIntent(Intent i) {
        super.onNewIntent(i);
        setIntent(i);
        pendingSession = target(i);
        pendingResult = resultTarget(i);
        if (connected && openWidget()) return;
        openResult();
        if (connected && !pendingSession.isEmpty()) {
            closePages();
            primary.open(pendingSession);
            pendingSession = "";
        }
    }

    private String loginOrigin() {
        EditText field = login.findViewById(R.id.gatewayAddress);
        String origin = normalizeOrigin(field.getText().toString());
        if (origin == null) {
            field.setError("HTTPS 서버 주소를 입력하세요. 예: https://chat.example.com:5447");
            field.requestFocus();
        }
        return origin;
    }

    private void openKeys() {
        String origin = loginOrigin();
        if (origin != null) new KeyManager(this, origin);
    }

    private void browseLogin(String path) {
        String origin = loginOrigin();
        if (origin != null) browse(origin + path);
    }

    void connect(boolean auto) {
        Button button = login.findViewById(R.id.connect);
        if (!button.isEnabled()) return;
        EditText field = login.findViewById(R.id.gatewayKey);
        EditText address = login.findViewById(R.id.gatewayAddress);
        String origin = loginOrigin();
        if (origin == null) return;
        String entered = field.getText().toString().trim();
        if (!auto && !entered.matches("[A-Za-z0-9._~-]{1,256}")) {
            field.setError("Gateway 키를 확인하세요.");
            return;
        }
        TextView status = login.findViewById(R.id.loginStatus);
        login.findViewById(R.id.retryLogin).setVisibility(View.GONE);
        login.findViewById(R.id.loginCard).setVisibility(auto ? View.GONE : View.VISIBLE);
        status.setText(auto ? "자동 로그인 확인 중…" : "연결 중…");
        address.setEnabled(false);
        button.setEnabled(false);
        field.setEnabled(false);
        keyboard(false);
        Gateway client = new Gateway(origin);
        api = client;
        int ticket = ++epoch;
        pool.execute(
                () -> {
                    try {
                        GatewayKeyStore.Login credential = auto ? keys.read() : new GatewayKeyStore.Login(origin, entered);
                        if (credential == null || !origin.equals(credential.origin))
                            throw new IOException("주소와 키를 다시 입력하세요.");
                        client.login(credential.key);
                        if (!auto) {
                            MessageService.disable(this);
                            keys.save(credential);
                        }
                        String scope = credential.scope();
                        onUi(
                                ticket,
                                () -> {
                                    address.setText(origin);
                                    field.setText("");
                                    address.setEnabled(true);
                                    field.setEnabled(true);
                                    button.setEnabled(true);
                                    status.setText("");
                                    startChat(client, scope);
                                });
                    } catch (Exception e) {
                        client.close();
                        onUi(
                                ticket,
                                () -> {
                                    if (auto && e instanceof Failure f && f.status == 401) {
                                        keys.clear();
                                        MessageService.disable(this);
                                    }
                                    address.setEnabled(true);
                                    field.setEnabled(true);
                                    button.setEnabled(true);
                                    login.findViewById(R.id.loginCard).setVisibility(View.VISIBLE);
                                    login.findViewById(R.id.retryLogin)
                                            .setVisibility(
                                                    auto && keys.hasKey()
                                                            ? View.VISIBLE
                                                            : View.GONE);
                                    status.setText(error(e));
                                });
                    }
                });
    }

    void startChat(Gateway client, String scope) {
        mobileScope = scope;
        if (new java.io.File(getNoBackupFilesDir(),"mobile.db").exists()) MobileSchedules.wake(this,0);
        connected = true;
        account = getSharedPreferences("account_" + scope, MODE_PRIVATE);
        models.clear();
        usageAllowed = false;
        login.setVisibility(View.GONE);
        shell.setVisibility(View.VISIBLE);
        String initial = pendingSession;
        pendingSession = "";
        primary.open(initial);
        if (!openWidget() && initial.isEmpty()) {
            Consumer<String> openDefault = primary.initialGeneral();
            run(() -> client.get(S + "/latest-general"),
                    data -> {
                        if (connected && api == client) openDefault.accept(session(data));
                    });
        }
        JSONObject original = general;
        run(
                () -> client.get(G),
                data -> {
                    if (general == original) {
                        general = data;
                        catalogLoaded();
                    }
                });
        List<String> warnings = new ArrayList<>();
        run(
                () -> {
                    JSONArray backends = arr(client.get("/v1/capabilities"), "agent_backends");
                    List<JSONObject> found = new ArrayList<>();

                    for (int i = 0; i < backends.length(); i++) {
                        String b = backends.getString(i);
                        try {
                            String path =
                                    switch (b) {
                                        case "codex" -> "/v1/models?details=true";
                                        case "claude" -> "/v1/claude/models";
                                        case "antigravity" -> "/v1/antigravity/models?details=true";
                                        default -> "";
                                    };
                            if (path.isEmpty()) continue;
                            JSONObject data = client.get(path);
                            for (JSONObject m : rows(data, "data")) {
                                m.put("backend", b);
                                if (b.equals("antigravity")) {
                                    m.put("id", str(m, "value"));
                                    m.put("default", str(m, "id").equals(str(data, "default")));
                                    m.put("image_input", data.optBoolean("image_input"));
                                    JSONArray levels = new JSONArray();
                                    for (JSONObject e : rows(child(data, "reasoning"), "choices"))
                                        levels.put(str(e, "value"));
                                    m.put("reasoning_efforts", levels);
                                    m.put(
                                            "effort_choices",
                                            arr(child(data, "reasoning"), "choices"));
                                }
                                found.add(m);
                            }
                        } catch (Exception e) {
                            if (e instanceof Failure f && f.status == 401) throw e;
                            warnings.add(backend(b) + " · " + error(e));
                        }
                    }

                    return android.util.Pair.create(found, backends.length() > 0);
                },
                catalog -> {
                    usageAllowed = catalog.second;
                    models.addAll(catalog.first);
                    catalogLoaded();
                    if (!warnings.isEmpty()) notice(String.join("\n", warnings));
                });
        refresh();
        if (MessageService.enabled(this)) alerts(true);
        pollInbox(epoch);
        openResult();
    }

    private void catalogLoaded() {
        primary.catalogLoaded();
        if (secondary != null) secondary.catalogLoaded();
        refreshPreferences();
    }

    private void refreshPreferences() {
        for (Dialog d : dialogs) {
            View view = d.findViewById(R.id.page);
            if (view != null && view.getTag(R.id.modelDropdown) instanceof Runnable refresh)
                refresh.run();
        }
    }

    private void pollInbox(int ticket) {
        if (ticket != epoch || !connected) return;
        for (Chat chat : secondary == null ? new Chat[] {primary} : new Chat[] {primary, secondary})
            if (foreground) chat.inbox();
        ui.postDelayed(() -> pollInbox(ticket), 5000);
    }

    void merge(JSONObject page, boolean reset) {
        if (reset) sessions.clear();
        for (JSONObject s : rows(page, "data")) {
            sessions.removeIf(x -> session(x).equals(session(s)));
            sessions.add(s);
        }
        nextOffset = page.optInt("next_offset", -1);
    }

    final List<JSONObject> friends = new ArrayList<>();
    int incomingFriends;

    void refresh() {
        loadSessions(0);
        loadFriends();
    }

    void loadFriends() {
        Gateway client = api;
        if (client == null) return;
        run(
                () -> client.get("/v1/friends"),
                data -> {
                    friends.clear();
                    friends.addAll(rows(data, "friends"));
                    incomingFriends = rows(data, "incoming").size();
                    if (drawer != null) drawer.menu.draw();
                },
                ignored -> {});
    }

    void loadSessions(int offset) {
        int request = ++sessionRequest;
        Gateway client = api;
        run(
                () -> client.get(S + "?limit=50&offset=" + offset),
                page -> {
                    if (request != sessionRequest) return;
                    merge(page, offset == 0);
                    if (drawer != null) drawer.menu.draw();
                });
    }

    void confirmLogout() {
        Page.confirm(this, "이 기기의 저장 키와 앱 알림을 해제할까요?", getString(R.string.logout_text), this::logout);
    }

    void logout() {
        RequestWidget.refresh(this,true);
        mobileScope = "";
        ++epoch;
        connected = false;
        closePages();
        MessageService.disable(this);
        Gateway old = api;
        old.close();
        pool.execute(old::logout);
        keys.clear();
        drafts.clear();
        unread.clear();
        sessions.clear();
        models.clear();
        usageAllowed = false;
        if (secondary != null) closePane(secondary);
        primary.reset();
        if (media != null) media.clearCache();
        media = new Media(this);
        account = null;
        general = obj();
        pendingSession = "";
        shell.setVisibility(View.GONE);
        login.setVisibility(View.VISIBLE);
        login.findViewById(R.id.loginCard).setVisibility(View.VISIBLE);
        login.findViewById(R.id.retryLogin).setVisibility(View.GONE);
        ((TextView) login.findViewById(R.id.loginStatus)).setText("");
    }

    void alerts(boolean enable) {
        if (!enable) {
            MessageService.disable(this);
            return;
        }
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)
                        != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] {android.Manifest.permission.POST_NOTIFICATIONS}, 310);
            return;
        }
        if (!getSystemService(NotificationManager.class).areNotificationsEnabled()) {
            startActivity(
                    new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                            .putExtra(
                                    android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
            return;
        }
        try {
            MessageService.start(this);
        } catch (Exception e) {
            notice("알림 서비스를 시작하지 못했습니다.");
        }
    }

    @Override
    public void onRequestPermissionsResult(int code, String[] p, int[] results) {
        super.onRequestPermissionsResult(code, p, results);
        if (code == 310 && connected) {
            if (results.length > 0
                    && results[0] == android.content.pm.PackageManager.PERMISSION_GRANTED)
                alerts(true);
            else notice("알림 권한이 필요합니다.");
        }
    }

    @Override
    public void onActivityResult(int code, int result, Intent data) {
        super.onActivityResult(code, result, data);
        if (connected) media.result(code, result, data);
    }

    boolean wide() {
        Configuration c = getResources().getConfiguration();
        return c.screenWidthDp > c.screenHeightDp
                || c.screenWidthDp >= 600 && 4 * c.screenWidthDp >= 3 * c.screenHeightDp;
    }

    void split(String id) {
        if (secondary != null || !wide()) return;
        View pane = getLayoutInflater().inflate(R.layout.view_chat, panes, false);
        secondary = new Chat(this, pane);
        panes.addView(pane, 0);
        applyTheme();
        secondary.open(id);
    }

    void closePane(Chat which) {
        if (drawer != null) drawer.close(false);
        if (secondary == null) return;
        which.detach();
        panes.removeView(which.view);
        if (which == primary) primary = secondary;
        secondary = null;
        applyTheme();
    }

    void applyTheme() {
        theme.load();
        RequestWidget.refresh(this,false);
        theme.window(getWindow(), android.graphics.Color.TRANSPARENT);
        if (Build.VERSION.SDK_INT >= 29) getWindow().setStatusBarContrastEnforced(false);
        theme.paint(findViewById(R.id.root));
        findViewById(R.id.swap).setVisibility(secondary == null ? View.GONE : View.VISIBLE);
        primary.restyle();
        if (drawer != null) {
            drawer.shade.setBackgroundColor(theme.text);
            drawer.menu.draw();
        }
        if (secondary != null) secondary.restyle();
        int screenWidth = getResources().getConfiguration().screenWidthDp;
        for (Dialog dialog : dialogs) {
            DialogPanel panel = dialog.findViewById(R.id.page);
            Page owner = panel == null ? null : (Page) panel.getTag(R.id.page);
            boolean fullscreen = owner != null && owner.isFullscreen(screenWidth);
            theme.dialogWindow(dialog.getWindow(), fullscreen);
            theme.paint(dialog.findViewById(android.R.id.content));
        }
    }

    @Override
    public void onConfigurationChanged(Configuration c) {
        super.onConfigurationChanged(c);
        if (!wide() && secondary != null) closePane(secondary);
        applyTheme();
        for (Dialog d : dialogs) Page.resize(this, d);
    }

    AnswerSelection selection;

    @Override public boolean dispatchKeyEvent(KeyEvent event) {
        if (selection!=null && event.isCtrlPressed() && event.getKeyCode()==KeyEvent.KEYCODE_C) {
            if (event.getAction()==KeyEvent.ACTION_DOWN && event.getRepeatCount()==0) selection.copy();
            return true;
        }
        return super.dispatchKeyEvent(event);
    }

    @Override
    public boolean dispatchTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN && primary != null) {
            if (selection!=null && !selection.contains(event)) selection.clear();
            primary.attachments.outside(event);
            if (secondary != null) secondary.attachments.outside(event);
        }
        return super.dispatchTouchEvent(event);
    }

    @Override
    public void onBackPressed() {
        if (updater != null && updater.isBlocking()) return;
        if (selection!=null) { selection.clear(); return; }
        if (primary.attachments.dismiss() || secondary != null && secondary.attachments.dismiss()) return;
        if (!dialogs.isEmpty()) {
            dialogs.get(dialogs.size() - 1).onBackPressed();
            return;
        }
        if (drawer != null) {
            drawer.close(true);
            return;
        }
        if (primary.commands.dismiss() || secondary != null && secondary.commands.dismiss()) return;
        if (secondary != null && secondary.view.hasFocus() && secondary.topics.back()) return;
        if (primary.topics.back() || secondary != null && secondary.topics.back()) return;
        if (secondary != null) {
            closePane(secondary);
            return;
        }
        if (connected && imeVisible) {
            WindowCompat.getInsetsController(getWindow(), primary.view).hide(WindowInsetsCompat.Type.ime());
            return;
        }
        if (connected && !primary.sid().isEmpty()) {
            primary.backToNewChat();
            return;
        }
        super.onBackPressed();
    }

    @Override
    protected void onSaveInstanceState(Bundle b) {
        super.onSaveInstanceState(b);
        b.putString("session", primary.sid());
    }

    @Override
    protected void onResume() {
        super.onResume();
        foreground = true;
        if (updater != null) updater.onResume();
        if (connected) {
            media.refreshLimit();
            primary.transcript.previews.resume();
            if (secondary != null) secondary.transcript.previews.resume();
            primary.returned();
            if (secondary != null) secondary.returned();
            refresh();
        }
    }

    @Override
    protected void onPause() {
        foreground = false;
        primary.transcript.previews.pause();
        if (secondary != null) secondary.transcript.previews.pause();
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        primary.detach();
        if (secondary != null) secondary.detach();
        ++epoch;
        if (updater != null) updater.close();
        closePages();
        ui.removeCallbacksAndMessages(null);
        if (api != null) api.close();
        pool.shutdownNow();
        super.onDestroy();
    }

    void closeDialogs() {
        List<Dialog> keep = new ArrayList<>();
        for (Dialog d : new ArrayList<>(dialogs)) {
            if (updater != null && updater.isProtectedDialog(d)) {
                keep.add(d);
            } else {
                d.dismiss();
            }
        }
        dialogs.clear();
        dialogs.addAll(keep);
    }

    void closePages() {
        if (drawer != null) drawer.close(false);
        closeDialogs();
    }

    boolean imeVisible;

    void setImeVisible(boolean visible) {
        if (imeVisible == visible) return;
        imeVisible = visible;
        if (!visible) {
            if (primary != null) primary.topics.dismissKeyboard();
            if (secondary != null) secondary.topics.dismissKeyboard();
        }
        if (primary != null) primary.updateHomeSuggestionsVisibility();
        if (secondary != null) secondary.updateHomeSuggestionsVisibility();
    }

    String appVersion() {
        try {
            String name = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            if (name != null && !name.isEmpty()) return name;
        } catch (Exception ignored) {
        }
        return "1.0.0";
    }

    void keyboard(boolean show) {
        View v = getCurrentFocus();
        if (v == null) return;
        InputMethodManager m = getSystemService(InputMethodManager.class);
        if (show) m.showSoftInput(v, InputMethodManager.SHOW_IMPLICIT);
        else m.hideSoftInputFromWindow(v.getWindowToken(), 0);
    }

    void browse(String url) {
        if (!url.matches("https?://.*")) return;
        try {
            startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
        } catch (ActivityNotFoundException e) {
            notice("링크를 열 앱이 없습니다.");
        }
    }

    void copy(String value) {
        getSystemService(ClipboardManager.class)
                .setPrimaryClip(ClipData.newPlainText("마루이", value));
        notice("복사했습니다.");
    }

    void notice(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    String error(Exception e) {
        if (e instanceof Failure f) {
            return str(
                    child(theme.labels, "errors"),
                    f.code,
                    str(
                            child(theme.labels, "interactiveErrors"),
                            f.code,
                            f.status == 409 ? "변경된 내용을 다시 확인하세요." : f.getMessage()));
        }
        if (e instanceof IOException && e.getClass() == IOException.class && e.getMessage() != null)
            return e.getMessage();
        if (e instanceof JSONException) return "응답 형식을 확인하지 못했습니다.";
        return "연결을 확인하고 다시 시도하세요.";
    }

    void onUi(int ticket, Runnable r) {
        ui.post(
                () -> {
                    if (ticket == epoch && !isDestroyed()) r.run();
                });
    }

    <T> void run(Callable<T> task, Consumer<T> ok) {
        run(task, ok, e -> notice(error(e)));
    }

    <T> void run(Callable<T> task, Consumer<T> ok, Consumer<Exception> fail) {
        int ticket = epoch;
        Gateway owner = api;
        pool.execute(
                () -> {
                    if (owner != api || ticket != epoch) return;
                    try {
                        T result = task.call();
                        onUi(ticket, () -> ok.accept(result));
                    } catch (Exception e) {
                        onUi(
                                ticket,
                                () -> {
                                    if (e instanceof Failure f && f.status == 401 && connected) {
                                        logout();
                                        notice("인증이 만료됐습니다. 다시 연결하세요.");
                                        return;
                                    }
                                    fail.accept(e);
                                });
                    }
                });
    }

    static void click(View root, int id, Runnable action) {
        root.findViewById(id).setOnClickListener(v -> action.run());
    }
}
