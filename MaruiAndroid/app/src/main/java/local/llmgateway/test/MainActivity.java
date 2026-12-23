package local.llmgateway.test;

import android.Manifest;
import android.app.Activity;
import android.content.ContentValues;
import android.content.pm.PackageManager;
import android.media.MediaScannerConnection;
import android.os.Environment;
import android.provider.MediaStore;
import android.webkit.MimeTypeMap;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Intent;
import android.graphics.Insets;
import android.net.Uri;
import android.net.http.SslError;
import android.os.Build;
import android.os.Bundle;
import android.view.View;
import android.view.WindowInsets;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.webkit.CookieManager;
import android.webkit.SslErrorHandler;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceError;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;

import java.io.ByteArrayInputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.util.Locale;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.util.ArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

import javax.net.ssl.SSLException;

public final class MainActivity extends Activity {
    private static final int PICK_SKILL_FOLDER = 45;
    private static final int PICK_FILES = 41;
    private static final int SAVE_IMAGE = 42;
    private static final int ALERT_PERMISSION = 44;
    private static final int DOWNLOAD_PERMISSION = 43;

    private final ExecutorService network = Executors.newSingleThreadExecutor();
    private GatewayKeyStore keyStore;
    private CookieManager cookies;
    private WebView webView;
    private ScrollView welcome;
    private TextView keyLabel;
    private EditText keyField;
    private TextView status;
    private Button continueButton;
    private Button issueKeyButton;
    private Button returnToLoginButton;
    private ValueCallback<Uri[]> fileSelection;
    private boolean connecting;
    private boolean refreshAttempted;
    private boolean openingChat;
    private boolean loadingArtifact;
    private String pendingDownloadPath;
    private boolean loadingImage;
    private GatewayClient.ChatImage pendingImageSave;

    @Override
    public void onCreate(Bundle savedState) {
        super.onCreate(savedState);
        keyStore = new GatewayKeyStore(this);
        cookies = CookieManager.getInstance();

        setContentView(R.layout.activity_main);
        LinearLayout root = findViewById(R.id.main_layout);
        webView = findViewById(R.id.chat_webview);
        returnToLoginButton = findViewById(R.id.return_to_login);
        returnToLoginButton.setOnClickListener(view -> closeKeyPage());
        configureWebView();
        bindLoginScreen();

        if (Build.VERSION.SDK_INT >= 30) {
            getWindow().setDecorFitsSystemWindows(false);
            int nativeInsetTypes = WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime();
            root.setOnApplyWindowInsetsListener((view, insets) -> {
                Insets area = insets.getInsets(nativeInsetTypes);
                view.setPadding(area.left, area.top, area.right, area.bottom);
                // The WebView is already inside the area padded by the native layout.
                return new WindowInsets.Builder(insets)
                        .setInsets(nativeInsetTypes, Insets.NONE)
                        .build();
            });
        }
        if (keyStore.hasKey()) connect(null);
        else showWelcome("");
    }

    private void configureWebView() {
        cookies.setAcceptThirdPartyCookies(webView, false);
        WebSettings settings = webView.getSettings();
        settings.setUserAgentString(settings.getUserAgentString() + " MaruiAndroid/2.16 MaruiAndroidRunnerFiles MaruiAndroidArtifactImages MaruiAndroidYouTube MaruiAndroidSkillImport MaruiAndroidFileDownloads MaruiAndroidNotifications MaruiAndroidThemeBars");
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setAllowFileAccess(false);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);
        webView.setWebViewClient(new ChatViewClient());
        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onJsPrompt(WebView view, String url, String message, String value,
                                      android.webkit.JsPromptResult result) {
                if (sameGateway(Uri.parse(url))) {
                    if ("marui-system-mode".equals(message)) {
                        int mode = getResources().getConfiguration().uiMode
                                & android.content.res.Configuration.UI_MODE_NIGHT_MASK;
                        result.confirm(mode == android.content.res.Configuration.UI_MODE_NIGHT_YES ? "dark" : "light");
                        return true;
                    }
                    if ("marui-theme-bars".equals(message) && value != null
                            && value.matches("(light|dark) #[0-9A-Fa-f]{6}")) {
                        applyBarTheme(android.graphics.Color.parseColor(value.substring(value.indexOf(' ') + 1)),
                                value.startsWith("light "));
                        result.confirm();
                        return true;
                    }
                }
                return super.onJsPrompt(view, url, message, value, result);
            }

            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (!sameGateway(Uri.parse(view.getUrl() == null ? "" : view.getUrl()))) return false;
                return chooseFiles(callback, params);
            }
        });
    }

    private void applyBarTheme(int color, boolean light) {
        View decor = getWindow().getDecorView();
        int mask = View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        int flags = decor.getSystemUiVisibility();
        decor.setSystemUiVisibility(light ? flags | mask : flags & ~mask);
        getWindow().setStatusBarColor(color);
        getWindow().setNavigationBarColor(color);
        findViewById(R.id.main_layout).setBackgroundColor(color);
    }

    private void bindLoginScreen() {
        welcome = findViewById(R.id.login_screen);
        keyLabel = findViewById(R.id.gateway_key_label);
        keyField = findViewById(R.id.gateway_key);
        continueButton = findViewById(R.id.connect_button);
        issueKeyButton = findViewById(R.id.issue_key_button);
        status = findViewById(R.id.login_status);

        continueButton.setOnClickListener(view -> {
            if (keyStore.hasKey()) {
                refreshAttempted = false;
                connect(null);
                return;
            }
            String entered = keyField.getText().toString().trim();
            if (!entered.matches("[A-Za-z0-9._~-]{1,256}")) {
                keyField.setError("Gateway 키를 입력하세요.");
                return;
            }
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(keyField.getWindowToken(), 0);
            refreshAttempted = false;
            connect(entered);
        });
        keyField.setOnEditorActionListener((view, action, event) -> {
            if (action != EditorInfo.IME_ACTION_DONE || !continueButton.isEnabled()) return false;
            continueButton.performClick();
            return true;
        });

        issueKeyButton.setOnClickListener(view -> {
            getSystemService(InputMethodManager.class).hideSoftInputFromWindow(keyField.getWindowToken(), 0);
            welcome.setVisibility(View.GONE);
            returnToLoginButton.setVisibility(View.VISIBLE);
            webView.setVisibility(View.VISIBLE);
            webView.loadUrl(GatewayClient.KEYS_URL);
        });
    }

    private void connect(String entered) {
        if (connecting || !active()) return;
        connecting = true;
        if (entered == null) {
            welcome.setVisibility(View.GONE);
            webView.setVisibility(View.GONE);
            returnToLoginButton.setVisibility(View.GONE);
            findViewById(R.id.chat_loading).setVisibility(View.VISIBLE);
        } else {
            showWelcome("Gateway에 연결하는 중…");
        }
        String previous = cookies.getCookie(GatewayClient.ORIGIN);
        network.execute(() -> {
            try {
                String key = entered != null ? entered : keyStore.read();
                if (key == null || !key.matches("[A-Za-z0-9._~-]{1,256}")) {
                    forgetKey();
                    onLoginFailure("Gateway 키를 다시 입력하세요.");
                    return;
                }
                String cookie = GatewayClient.login(key, previous);
                if (entered != null) keyStore.save(key);
                runOnUiThread(() -> acceptCookie(cookie));
            } catch (GatewayClient.HttpFailure error) {
                if (error.status == 401) {
                    forgetKey();
                    runOnUiThread(this::forgetChatCookie);
                }
                onLoginFailure(error.status == 401 ? "Gateway 키를 확인하세요."
                        : "Gateway에 연결할 수 없습니다. (HTTP " + error.status + ")");
            } catch (GeneralSecurityException error) {
                forgetKey();
                onLoginFailure("저장된 키를 사용할 수 없습니다. Gateway 키를 다시 입력하세요.");
            } catch (SSLException error) {
                onLoginFailure("서버의 HTTPS 인증서를 확인할 수 없습니다.");
            } catch (IOException error) {
                onLoginFailure("Gateway에 연결할 수 없습니다. 네트워크나 서버 상태를 확인하세요.");
            }
        });
    }

    private void acceptCookie(String cookie) {
        if (!active()) return;
        cookies.setCookie(GatewayClient.ORIGIN, cookie, saved -> {
            if (!active()) return;
            connecting = false;
            if (!Boolean.TRUE.equals(saved)) {
                showWelcome("브라우저 세션을 저장하지 못했습니다. 다시 연결하세요.");
                return;
            }
            network.execute(cookies::flush);
            keyField.setText("");
            findViewById(R.id.chat_loading).setVisibility(View.GONE);
            welcome.setVisibility(View.GONE);
            webView.setVisibility(View.VISIBLE);
            openingChat = true;
            webView.loadUrl(chatTarget(getIntent()));
        });
    }

    private void forgetKey() {
        MessageService.disable(this);
        keyStore.clear();
    }

    private String chatTarget(Intent intent) {
        String sid = intent.getStringExtra("session");
        intent.removeExtra("session");
        return GatewayClient.CHAT_URL + (sid != null && sid.matches("sess_[a-f0-9]{32}") ? "?session=" + sid : "");
    }

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (!intent.hasExtra("session")) return;
        setIntent(intent);
        if (keyStore.hasKey() && !connecting && webView.getVisibility() == View.VISIBLE)
            webView.loadUrl(chatTarget(intent));
    }

    @Override protected void onResume() {
        super.onResume();
        if (MessageService.enabled(this) && keyStore.hasKey()) startReceiver();
    }

    private void startReceiver() {
        try {
            MessageService.start(this);
        } catch (IllegalStateException | SecurityException e) {
            imageStatus("알림 수신을 시작하지 못했습니다. 앱의 알림 권한을 확인하세요.");
        }
    }

    private void configureAlerts() {
        boolean on = MessageService.enabled(this);
        android.app.AlertDialog.Builder alerts = new android.app.AlertDialog.Builder(this)
            .setTitle("이 기기에서 앱 알림")
            .setMessage(Delivery.status(this) + "\nFCM 등록 전에는 약 20초마다 서버를 확인합니다. 알림 종류는 같은 키의 기기에 함께 적용됩니다.")
            .setNegativeButton("취소", null)
            .setPositiveButton(on ? "끄기" : "켜기", (dialog, which) -> {
                if (on) MessageService.disable(this);
                else if (Build.VERSION.SDK_INT >= 33 &&
                        checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
                    requestPermissions(new String[]{Manifest.permission.POST_NOTIFICATIONS}, ALERT_PERMISSION);
                } else if (!getSystemService(android.app.NotificationManager.class).areNotificationsEnabled()) {
                    openAlertSettings();
                } else startReceiver();
            });
        if (Delivery.registered(this))
            alerts.setNeutralButton("테스트 알림", (dialog, which) -> Delivery.test(this));
        alerts.show();
    }

    private void openAlertSettings() {
        startActivity(new Intent(android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                .putExtra(android.provider.Settings.EXTRA_APP_PACKAGE, getPackageName()));
    }

    private void forgetChatCookie() {
        cookies.setCookie(GatewayClient.ORIGIN, GatewayClient.CHAT_COOKIE
                + "=; Path=/; Max-Age=0; Secure; HttpOnly; SameSite=Strict");
    }

    private void onLoginFailure(String message) {
        runOnUiThread(() -> {
            if (!active()) return;
            connecting = false;
            showWelcome(message);
        });
    }

    private void showWelcome(String message) {
        findViewById(R.id.chat_loading).setVisibility(View.GONE);
        applyBarTheme(getColor(R.color.marui_background), getResources().getBoolean(R.bool.marui_light));
        openingChat = false;
        webView.setVisibility(View.GONE);
        returnToLoginButton.setVisibility(View.GONE);
        welcome.setVisibility(View.VISIBLE);
        boolean saved = keyStore.hasKey();
        keyField.setVisibility(saved ? View.GONE : View.VISIBLE);
        keyField.setEnabled(!connecting);
        keyLabel.setVisibility(saved ? View.GONE : View.VISIBLE);
        continueButton.setEnabled(!connecting);
        issueKeyButton.setEnabled(!connecting);
        continueButton.setText(saved ? R.string.reconnect : R.string.connect);
        status.setText(message);
        status.setVisibility(message.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void closeKeyPage() {
        webView.stopLoading();
        showWelcome("");
    }

    private boolean chooseFiles(ValueCallback<Uri[]> callback, WebChromeClient.FileChooserParams params) {
        if (fileSelection != null) fileSelection.onReceiveValue(null);
        fileSelection = callback;
        ArrayList<String> mimeTypes = new ArrayList<>();
        boolean hasExtensions = false;
        for (String accepted : params.getAcceptTypes()) {
            for (String part : accepted.split(",")) {
                String mime = part.trim();
                if (mime.startsWith(".")) hasExtensions = true;
                if (mime.matches("[a-zA-Z0-9*.+-]+/[a-zA-Z0-9*.+-]+")) mimeTypes.add(mime);
            }
        }
        Intent picker = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE);
        picker.setType("*/*");
        if (!hasExtensions && mimeTypes.size() == 1) picker.setType(mimeTypes.get(0));
        if (!hasExtensions && mimeTypes.size() > 1) {
            picker.putExtra(Intent.EXTRA_MIME_TYPES, mimeTypes.toArray(new String[0]));
        }
        boolean multiple = params.getMode() == WebChromeClient.FileChooserParams.MODE_OPEN_MULTIPLE;
        picker.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, multiple);
        boolean mediaOnly = !hasExtensions && !mimeTypes.isEmpty()
                && mimeTypes.stream().allMatch(type -> type.equals("image/*") || type.equals("video/*"));
        if (mediaOnly) {
            boolean photoPicker = Build.VERSION.SDK_INT >= 33
                    || (Build.VERSION.SDK_INT >= 30
                    && android.os.ext.SdkExtensions.getExtensionVersion(android.os.Build.VERSION_CODES.R) >= 2);
            if (photoPicker) {
                Intent photos = new Intent(MediaStore.ACTION_PICK_IMAGES);
                if (mimeTypes.size() == 1) photos.setType(mimeTypes.get(0));
                if (multiple) photos.putExtra(MediaStore.EXTRA_PICK_IMAGES_MAX, MediaStore.getPickImagesMaxLimit());
                try {
                    startActivityForResult(photos, PICK_FILES);
                    return true;
                } catch (ActivityNotFoundException ignored) {
                    // Some devices omit the system photo picker.
                }
            }
            picker.setAction(Intent.ACTION_GET_CONTENT);
        }
        boolean skillFolder = mimeTypes.contains("application/vnd.marui.skill-directory");
        if (skillFolder) picker = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        if (skillFolder || mimeTypes.contains("application/zip")) {
            picker.putExtra(android.provider.DocumentsContract.EXTRA_INITIAL_URI,
                    android.provider.DocumentsContract.buildDocumentUri(
                            "com.android.externalstorage.documents", "primary:Download"));
        }
        try {
            startActivityForResult(picker, skillFolder ? PICK_SKILL_FOLDER : PICK_FILES);
        } catch (ActivityNotFoundException e) {
            fileSelection.onReceiveValue(null);
            fileSelection = null;
        }
        return true;
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent result) {
        super.onActivityResult(requestCode, resultCode, result);
        if (requestCode == SAVE_IMAGE) {
            GatewayClient.ChatImage image = pendingImageSave;
            pendingImageSave = null;
            if (resultCode == RESULT_OK && result != null && result.getData() != null && image != null) {
                Uri destination = result.getData();
                network.execute(() -> {
                    try (OutputStream output = getContentResolver().openOutputStream(destination, "w")) {
                        if (output == null) throw new IOException("Cannot open destination");
                        output.write(image.data());
                    } catch (IOException | SecurityException error) {
                        imageStatus("이미지를 저장하지 못했습니다.");
                        return;
                    }
                    imageStatus("이미지를 저장했습니다.");
                });
            }
            return;
        }
        if (requestCode == PICK_SKILL_FOLDER) {
            if (fileSelection != null) fileSelection.onReceiveValue(null);
            fileSelection = null;
            if (resultCode == RESULT_OK && result != null && result.getData() != null) {
                Uri tree = result.getData();
                network.execute(() -> {
                    String detail;
                    try {
                        detail = new SkillFolderReader(getContentResolver()).read(tree).toString();
                    } catch (Exception error) {
                        detail = "{\"error\":\"스킬 폴더를 읽지 못했습니다. 파일 수와 크기를 확인하세요.\"}";
                    }
                    String payload = org.json.JSONObject.quote(detail);
                    runOnUiThread(() -> {
                        Uri page = Uri.parse(webView.getUrl() == null ? "" : webView.getUrl());
                        if (active() && sameGateway(page) && ("/conversions".equals(page.getPath()) || "/marui".equals(page.getPath()))) {
                            webView.evaluateJavascript("window.dispatchEvent(new CustomEvent('marui-skill-folder',{detail:JSON.parse("
                                    + payload + ")}))", null);
                        }
                    });
                });
            }
            return;
        }
        if (requestCode != PICK_FILES || fileSelection == null) return;
        ArrayList<Uri> files = new ArrayList<>();
        if (resultCode == RESULT_OK && result != null) {
            if (result.getClipData() != null) {
                for (int i = 0; i < result.getClipData().getItemCount(); i++) {
                    addFile(files, result.getClipData().getItemAt(i).getUri());
                }
            } else addFile(files, result.getData());
        }
        fileSelection.onReceiveValue(files.isEmpty() ? null : files.toArray(new Uri[0]));
        fileSelection = null;
    }

    private static void addFile(ArrayList<Uri> files, Uri uri) {
        if (uri != null && "content".equals(uri.getScheme())) files.add(uri);
    }

    private static boolean sameGateway(Uri uri) {
        return "https".equals(uri.getScheme()) && GatewayClient.HOST.equals(uri.getHost())
                && uri.getPort() == GatewayClient.PORT && uri.getUserInfo() == null;
    }

    private void runImageAction(Uri target) {
        String action = target.getQueryParameter("action");
        String path = target.getQueryParameter("image");
        if (loadingImage || pendingImageSave != null || path == null || !(GatewayClient.REPLY_IMAGE_PATH.matcher(path).matches() || GatewayClient.ARTIFACT_PATH.matcher(path).matches())
                || !("save".equals(action) || "share".equals(action))) return;
        String cookie = cookies.getCookie(GatewayClient.ORIGIN);
        loadingImage = true;
        network.execute(() -> {
            try {
                GatewayClient.ChatImage image = GatewayClient.fetchImage(path, cookie);
                if ("share".equals(action)) {
                    Uri uri = ChatImageProvider.stage(this, image.name(), image.data());
                    runOnUiThread(() -> {
                        if (!active()) return;
                        Intent share = new Intent(Intent.ACTION_SEND).setType(image.mime());
                        share.putExtra(Intent.EXTRA_STREAM, uri);
                        share.setClipData(ClipData.newRawUri(image.name(), uri));
                        share.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
                        launchImageActivity(Intent.createChooser(share, "이미지 공유"), false);
                    });
                } else {
                    runOnUiThread(() -> {
                        if (!active()) return;
                        pendingImageSave = image;
                        Intent save = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE);
                        save.setType(image.mime()).putExtra(Intent.EXTRA_TITLE, image.name());
                        launchImageActivity(save, true);
                    });
                }
            } catch (IOException error) {
                imageStatus("이미지를 가져오지 못했습니다. 다시 시도하세요.");
            } finally {
                runOnUiThread(() -> loadingImage = false);
            }
        });
    }

    private void launchImageActivity(Intent intent, boolean save) {
        try {
            if (save) startActivityForResult(intent, SAVE_IMAGE);
            else startActivity(intent);
        } catch (ActivityNotFoundException error) {
            if (save) pendingImageSave = null;
            imageStatus("이미지를 처리할 앱을 찾을 수 없습니다.");
        }
    }

    private void imageStatus(String message) {
        runOnUiThread(() -> {
            if (active()) Toast.makeText(this, message, Toast.LENGTH_SHORT).show();
        });
    }

    private void runArtifactAction(Uri target) {
        String path = target.getQueryParameter("file");
        if (loadingArtifact || pendingDownloadPath != null || path == null
                || !GatewayClient.ARTIFACT_PATH.matcher(path).matches()) return;
        if (Build.VERSION.SDK_INT < 29 && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE)
                != PackageManager.PERMISSION_GRANTED) {
            pendingDownloadPath = path;
            requestPermissions(new String[]{Manifest.permission.WRITE_EXTERNAL_STORAGE}, DOWNLOAD_PERMISSION);
            return;
        }
        downloadArtifact(path);
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        if (requestCode == ALERT_PERMISSION) {
            if (results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) startReceiver();
            else imageStatus("Android 설정에서 마루이 알림을 허용한 뒤 다시 켜세요.");
            return;
        }
        if (requestCode != DOWNLOAD_PERMISSION) return;
        String path = pendingDownloadPath;
        pendingDownloadPath = null;
        if (path != null && results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED) {
            downloadArtifact(path);
        } else {
            imageStatus("다운로드 폴더에 저장하려면 저장 권한이 필요합니다.");
        }
    }

    private void downloadArtifact(String path) {
        String cookie = cookies.getCookie(GatewayClient.ORIGIN);
        loadingArtifact = true;
        network.execute(() -> {
            try {
                GatewayClient.fetchArtifact(path, cookie, false, file -> {
                String name = file.name();
                int dot = name.lastIndexOf('.');
                String extension = dot > 0 ? name.substring(dot + 1).toLowerCase(Locale.ROOT) : "";
                String mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(extension);
                if (mime == null) mime = "application/octet-stream";
                if (Build.VERSION.SDK_INT >= 29) saveToDownloads(file, mime);
                else saveToLegacyDownloads(file, mime);
                });
                imageStatus("다운로드 폴더에 저장했습니다.");
            } catch (IOException | RuntimeException error) {
                imageStatus("파일을 다운로드하지 못했습니다. 다시 시도하세요.");
            } finally {
                runOnUiThread(() -> loadingArtifact = false);
            }
        });
    }

    @android.annotation.TargetApi(29)
    private void saveToDownloads(GatewayClient.ChatArtifact file, String mime) throws IOException {
        ContentValues values = new ContentValues();
        values.put(MediaStore.Downloads.DISPLAY_NAME, file.name());
        values.put(MediaStore.Downloads.MIME_TYPE, mime);
        values.put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS);
        values.put(MediaStore.Downloads.IS_PENDING, 1);
        Uri destination = getContentResolver().insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values);
        if (destination == null) throw new IOException("Cannot create download");
        boolean published = false;
        try {
            try (OutputStream output = getContentResolver().openOutputStream(destination)) {
                if (output == null) throw new IOException("Cannot open download");
                file.save(output);
            }
            values.clear();
            values.put(MediaStore.Downloads.IS_PENDING, 0);
            published = getContentResolver().update(destination, values, null, null) == 1;
            if (!published) throw new IOException("Cannot publish download");
        } finally {
            if (!published) getContentResolver().delete(destination, null, null);
        }
    }

    private void saveToLegacyDownloads(GatewayClient.ChatArtifact file, String mime) throws IOException {
        File folder = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
        if (!folder.isDirectory() && !folder.mkdirs() && !folder.isDirectory()) throw new IOException("Downloads unavailable");
        String name = file.name();
        int dot = name.lastIndexOf('.');
        String stem = dot > 0 ? name.substring(0, dot) : name;
        String extension = dot > 0 ? name.substring(dot) : "";
        File destination = new File(folder, name);
        for (int n = 1; !destination.createNewFile(); n++) {
            destination = new File(folder, stem + " (" + n + ")" + extension);
        }
        try (FileOutputStream output = new FileOutputStream(destination)) {
            file.save(output);
        } catch (IOException error) {
            destination.delete();
            throw error;
        }
        MediaScannerConnection.scanFile(this, new String[]{destination.getPath()}, new String[]{mime}, null);
    }

    private static boolean youtubeResource(Uri uri) {
        String host = uri.getHost();
        if (!"https".equals(uri.getScheme()) || host == null || uri.getUserInfo() != null
                || (uri.getPort() != -1 && uri.getPort() != 443)) return false;
        for (String domain : new String[]{"youtube-nocookie.com", "youtube.com", "googlevideo.com",
                "ytimg.com", "ggpht.com", "gstatic.com", "doubleclick.net", "googlesyndication.com"}) {
            if (host.equals(domain) || host.endsWith("." + domain)) return true;
        }
        return false;
    }

    private final class ChatViewClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (sameGateway(uri)) {
                if ("/conversions/notification-settings".equals(uri.getPath())) {
                    Uri page = Uri.parse(view.getUrl() == null ? "" : view.getUrl());
                    if (request.isForMainFrame() && request.hasGesture() && sameGateway(page)
                            && "/conversions".equals(page.getPath()) && keyStore.hasKey()) configureAlerts();
                    return true;
                }
                if ("/conversions/file-action".equals(uri.getPath())) {
                    Uri page = Uri.parse(view.getUrl() == null ? "" : view.getUrl());
                    if (request.isForMainFrame() && request.hasGesture() && sameGateway(page)
                            && "/conversions".equals(page.getPath())) runArtifactAction(uri);
                    return true;
                }
                if (!"/conversions/image-action".equals(uri.getPath())) return false;
                Uri page = Uri.parse(view.getUrl() == null ? "" : view.getUrl());
                if (request.isForMainFrame() && request.hasGesture() && sameGateway(page)
                        && "/conversions".equals(page.getPath())) {
                    runImageAction(uri);
                }
                return true;
            }
            if (!request.isForMainFrame() && youtubeResource(uri)) return false;
            if (request.isForMainFrame() && request.hasGesture()
                    && ("https".equals(uri.getScheme()) || "http".equals(uri.getScheme()))) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE));
                } catch (ActivityNotFoundException ignored) {
                    // The device has no app registered to open this URL.
                }
            }
            return true;
        }

        @Override
        public WebResourceResponse shouldInterceptRequest(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (sameGateway(uri)) {
                if ("POST".equals(request.getMethod()) && GatewayClient.LOGOUT_PATH.equals(uri.getPath())) {
                    forgetKey();
                }
                return null;
            }
            if (!request.isForMainFrame() && youtubeResource(uri)) return null;
            if ("blob".equals(uri.getScheme()) || "about".equals(uri.getScheme())) return null;
            return new WebResourceResponse("text/plain", "UTF-8",
                    new ByteArrayInputStream("Blocked".getBytes(StandardCharsets.UTF_8)));
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            if (!active() || connecting) return;
            Uri uri = Uri.parse(url);
            if (!sameGateway(uri) || !"/conversions".equals(uri.getPath())) return;
            if (openingChat) {
                openingChat = false;
                view.clearHistory();
            }
            if (!keyStore.hasKey()) {
                forgetChatCookie();
                view.clearHistory();
                showWelcome("");
            }
        }

        @Override
        public void onReceivedHttpError(WebView view, WebResourceRequest request, WebResourceResponse response) {
            Uri uri = request.getUrl();
            if (sameGateway(uri) && "/v1/capabilities".equals(uri.getPath()) && response.getStatusCode() == 401
                    && !connecting && webView.getVisibility() == View.VISIBLE) {
                if (!keyStore.hasKey()) showWelcome("");
                else if (!refreshAttempted) {
                    refreshAttempted = true;
                    connect(null);
                } else showWelcome("세션을 열 수 없습니다. 다시 연결하세요.");
            } else if (request.isForMainFrame()) {
                showWelcome("Gateway를 열 수 없습니다. (HTTP " + response.getStatusCode() + ")");
            }
        }

        @Override
        public void onReceivedError(WebView view, WebResourceRequest request, WebResourceError error) {
            if (request.isForMainFrame()) showWelcome("서버에 접속할 수 없습니다. 네트워크 상태를 확인하세요.");
        }

        @Override
        public void onReceivedSslError(WebView view, SslErrorHandler handler, SslError error) {
            handler.cancel();
            showWelcome("서버의 HTTPS 인증서를 확인할 수 없습니다.");
        }
    }

    @Override
    public void onBackPressed() {
        if (returnToLoginButton.getVisibility() == View.VISIBLE) closeKeyPage();
        else if (webView.getVisibility() == View.VISIBLE && GatewayClient.CHAT_URL.equals(webView.getUrl())) {
            webView.evaluateJavascript("(() => { const viewer = document.getElementById('image-viewer');"
                    + "if (!viewer?.open) return false; viewer.close(); return true; })()", result -> {
                if (active() && !"true".equals(result)) goBack();
            });
        } else goBack();
    }

    private void goBack() {
        if (webView.getVisibility() == View.VISIBLE && webView.canGoBack()) webView.goBack();
        else super.onBackPressed();
    }

    @Override
    protected void onDestroy() {
        if (fileSelection != null) fileSelection.onReceiveValue(null);
        network.shutdown();
        webView.destroy();
        super.onDestroy();
    }

    private boolean active() {
        return !isFinishing() && !isDestroyed();
    }
}
