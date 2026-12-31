package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.app.Dialog;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.content.pm.PackageInfo;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;

import androidx.core.content.FileProvider;

import org.json.JSONObject;

import java.io.File;
import java.io.IOException;
import java.util.Locale;
import java.util.function.Supplier;

final class AppUpdater {
    private static final long AUTO_CHECK_INTERVAL_MS = 5 * 60 * 1000L;
    static volatile Supplier<Gateway> clientFactory = Gateway::new;

    private final MainActivity a;
    private volatile Gateway activeClient;
    private volatile boolean closed;
    private boolean checking;
    private boolean downloading;
    private long lastCheckMs;

    private Page activePage;
    private boolean activeMandatory;
    private long activeVersionCode;
    private File readyApk;
    private File pendingInstallFile;
    private Button primaryButton;
    private Button secondaryButton;
    private ProgressBar progressBar;
    private TextView statusView;

    AppUpdater(MainActivity activity) {
        this.a = activity;
    }

    boolean isBlocking() {
        return activeMandatory && activePage != null && activePage.dialog != null && activePage.dialog.isShowing();
    }

    boolean isProtectedDialog(Dialog dialog) {
        return activeMandatory && activePage != null && activePage.dialog == dialog;
    }

    void checkOnLaunch() {
        check(false);
    }

    void checkManual() {
        check(true);
    }

    void onResume() {
        if (pendingInstallFile != null) {
            File target = pendingInstallFile;
            if (target.isFile() && canInstallPackages()) {
                pendingInstallFile = null;
                launchInstaller(target);
                return;
            }
            if (!target.isFile()) {
                pendingInstallFile = null;
            }
        }
        if (!isBlocking()
                && !checking
                && !downloading
                && lastCheckMs > 0
                && SystemClock.elapsedRealtime() - lastCheckMs >= AUTO_CHECK_INTERVAL_MS) {
            check(false);
        }
    }

    void close() {
        closed = true;
        Gateway client = activeClient;
        if (client != null) client.close();
        activeClient = null;
    }

    long currentVersionCode() {
        try {
            PackageInfo info = a.getPackageManager().getPackageInfo(a.getPackageName(), 0);
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                return info.getLongVersionCode();
            }
            @SuppressWarnings("deprecation")
            long legacy = info.versionCode;
            return legacy;
        } catch (Exception ignored) {
            return 0;
        }
    }

    boolean canInstallPackages() {
        try {
            return a.getPackageManager().canRequestPackageInstalls();
        } catch (Exception ignored) {
            return false;
        }
    }

    void check(boolean manual) {
        if (closed || checking || downloading) return;
        if (isBlocking()) return;
        checking = true;
        lastCheckMs = SystemClock.elapsedRealtime();
        if (manual) a.notice("최신 버전을 확인하는 중입니다…");
        Gateway client = clientFactory.get();
        activeClient = client;
        a.pool.execute(
                () -> {
                    try {
                        JSONObject info = client.androidUpdateInfo();
                        a.ui.post(
                                () -> {
                                    checking = false;
                                    if (closed || a.isFinishing() || a.isDestroyed()) return;
                                    handleUpdateInfo(info, manual);
                                });
                    } catch (Exception e) {
                        a.ui.post(
                                () -> {
                                    checking = false;
                                    if (closed || a.isFinishing() || a.isDestroyed()) return;
                                    if (manual) a.notice("업데이트 확인 실패: " + a.error(e));
                                });
                    } finally {
                        client.close();
                        if (activeClient == client) activeClient = null;
                    }
                });
    }

    private void handleUpdateInfo(JSONObject info, boolean manual) {
        if (info == null || !info.optBoolean("available", false)) {
            if (manual) a.notice("현재 최신 버전입니다 (v" + a.appVersion() + ").");
            return;
        }
        String appId = str(info, "application_id");
        if (!appId.isEmpty() && !appId.equals(a.getPackageName())) {
            if (manual) a.notice("현재 앱과 일치하는 업데이트가 없습니다.");
            return;
        }
        long latestCode = info.optLong("version_code", 0);
        long currentCode = currentVersionCode();
        if (latestCode <= 0 || latestCode <= currentCode) {
            if (manual) a.notice("현재 최신 버전입니다 (v" + a.appVersion() + ").");
            return;
        }
        if (!str(info,"sha256").matches("[0-9a-fA-F]{64}") || info.optLong("size_bytes")<=0
                || info.optLong("size_bytes")>AndroidReleases.MAX_BYTES) {
            if (manual) a.notice("업데이트 검증 정보가 올바르지 않습니다.");
            return;
        }
        long minSupported = info.optLong("min_supported_version_code", latestCode);
        boolean mandatory = info.optBoolean("force_update", true) || currentCode < minSupported;
        showDialog(info, mandatory);
    }

    private void showDialog(JSONObject info, boolean mandatory) {
        long latestCode = info.optLong("version_code", 0);
        if (activePage != null && activePage.dialog != null && activePage.dialog.isShowing()) {
            if (activeVersionCode == latestCode) {
                activeMandatory = activeMandatory || mandatory;
                return;
            }
            activeMandatory = false;
            activePage.close();
        }
        String latestName = str(info, "version_name");
        if (latestName.isEmpty()) latestName = Long.toString(latestCode);
        String releaseNotes = str(info, "release_notes");
        String sha256 = str(info, "sha256").toLowerCase(Locale.ROOT);
        String downloadPath = str(info, "download_path");
        if (downloadPath.isEmpty()) downloadPath = "/v1/android/update/apk";
        long sizeBytes = info.optLong("size_bytes", 0);

        activeVersionCode = latestCode;
        activeMandatory = mandatory;
        if (readyApk != null && !readyApk.getName().equals(apkFileName(latestCode))) {
            readyApk = null;
        }

        Page page = new Page(a, mandatory ? "앱 업데이트 필요" : "새 버전 안내", Page.Size.COMPACT);
        activePage = page;
        if (mandatory) {
            page.dialog.setCancelable(false);
            page.dialog.setCanceledOnTouchOutside(false);
            View back = page.page.findViewById(R.id.back);
            View close = page.page.findViewById(R.id.close);
            if (back != null) back.setVisibility(View.GONE);
            if (close != null) close.setVisibility(View.GONE);
        }
        page.dialog.setOnDismissListener(
                d -> {
                    a.dialogs.remove(page.dialog);
                    if (activePage == page) {
                        activePage = null;
                        activeMandatory = false;
                        primaryButton = null;
                        secondaryButton = null;
                        progressBar = null;
                        statusView = null;
                    }
                });

        String summary =
                "현재 버전: v"
                        + a.appVersion()
                        + "\n최신 버전: v"
                        + latestName
                        + (sizeBytes > 0 ? " (" + formatSize(sizeBytes) + ")" : "");
        if (mandatory) {
            summary += "\n\n서비스를 계속 사용하려면 최신 버전으로 업데이트해야 합니다.";
        }
        TextView summaryView = page.text(summary);
        summaryView.setTag("body");
        a.theme.paint(summaryView);

        if (!releaseNotes.isEmpty()) {
            page.sectionLabel("변경 내역");
            LinearLayout notesCard = page.card();
            TextView notesView = new TextView(a);
            notesView.setTag("body");
            notesView.setText(releaseNotes);
            notesView.setLineSpacing(a.theme.dp(3), 1.15f);
            notesCard.addView(notesView, new LinearLayout.LayoutParams(-1, -2));
            a.theme.paint(notesView);
        }

        progressBar = new ProgressBar(a, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setMax(100);
        progressBar.setIndeterminate(false);
        progressBar.setVisibility(View.GONE);
        LinearLayout.LayoutParams plp = new LinearLayout.LayoutParams(-1, -2);
        plp.topMargin = a.theme.dp(12);
        page.body.addView(progressBar, plp);

        statusView = new TextView(a);
        statusView.setTag("muted");
        statusView.setVisibility(View.GONE);
        LinearLayout.LayoutParams slp = new LinearLayout.LayoutParams(-1, -2);
        slp.topMargin = a.theme.dp(6);
        page.body.addView(statusView, slp);
        a.theme.paint(statusView);

        if (!mandatory) {
            secondaryButton =
                    page.action(
                            page.footer,
                            "나중에",
                            () -> {
                                if (!downloading) page.close();
                            });
        } else {
            secondaryButton = null;
        }
        final String targetPath = downloadPath;
        primaryButton =
                page.action(
                        page.footer,
                        readyApk != null && readyApk.isFile() ? "설치하기" : "업데이트",
                        () -> startDownloadOrInstall(targetPath, latestCode, sha256, sizeBytes));
        primaryButton.setTag("primary");
        a.theme.paint(primaryButton);
    }

    private void startDownloadOrInstall(
            String downloadPath, long versionCode, String expectedSha256, long expectedSize) {
        if (downloading || closed) return;
        if (readyApk != null && readyApk.isFile()) {
            launchInstaller(readyApk);
            return;
        }
        downloading = true;
        if (primaryButton != null) {
            primaryButton.setEnabled(false);
            primaryButton.setText("다운로드 중…");
        }
        if (secondaryButton != null) secondaryButton.setEnabled(false);
        if (progressBar != null) {
            progressBar.setVisibility(View.VISIBLE);
            progressBar.setIndeterminate(expectedSize <= 0);
            progressBar.setProgress(0);
        }
        setStatus("업데이트 파일을 내려받는 중입니다…");

        Gateway client = clientFactory.get();
        activeClient = client;
        a.pool.execute(
                () -> {
                    File staging = null;
                    try {
                        File dir = updateDir();
                        cleanOldApks(dir);
                        staging = new File(dir, "downloading-" + versionCode + ".apk");
                        String actualSha =
                                client.downloadApk(
                                        downloadPath,
                                        staging,
                                        (downloaded, total) -> {
                                            long denom = total > 0 ? total : expectedSize;
                                            a.ui.post(() -> updateProgress(downloaded, denom));
                                        });
                        if (expectedSize != staging.length() || !expectedSha256.equalsIgnoreCase(actualSha)) {
                            throw new IOException("업데이트 파일 무결성 검증(SHA-256)에 실패했습니다.");
                        }
                        client.verifyApk(a.getPackageManager(),staging,versionCode);
                        File finalFile = new File(dir, apkFileName(versionCode));
                        if (finalFile.exists() && !finalFile.delete()) {
                            throw new IOException("기존 임시 업데이트 파일을 정리할 수 없습니다.");
                        }
                        if (!staging.renameTo(finalFile)) {
                            throw new IOException("업데이트 파일을 저장하지 못했습니다.");
                        }
                        staging = null;
                        a.ui.post(
                                () -> {
                                    downloading = false;
                                    readyApk = finalFile;
                                    if (progressBar != null) {
                                        progressBar.setIndeterminate(false);
                                        progressBar.setProgress(100);
                                    }
                                    if (primaryButton != null) {
                                        primaryButton.setEnabled(true);
                                        primaryButton.setText("설치하기");
                                    }
                                    if (secondaryButton != null) secondaryButton.setEnabled(true);
                                    if (!closed && !a.isFinishing() && !a.isDestroyed()) {
                                        launchInstaller(finalFile);
                                    }
                                });
                    } catch (Exception e) {
                        if (staging != null) staging.delete();
                        a.ui.post(
                                () -> {
                                    downloading = false;
                                    if (progressBar != null) progressBar.setVisibility(View.GONE);
                                    if (primaryButton != null) {
                                        primaryButton.setEnabled(true);
                                        primaryButton.setText("다시 시도");
                                    }
                                    if (secondaryButton != null) secondaryButton.setEnabled(true);
                                    setStatus("다운로드 실패: " + a.error(e));
                                });
                    } finally {
                        client.close();
                        if (activeClient == client) activeClient = null;
                    }
                });
    }

    private void updateProgress(long downloaded, long total) {
        if (progressBar == null || statusView == null) return;
        if (total > 0) {
            int pct = (int) Math.min(100L, (downloaded * 100L) / total);
            progressBar.setIndeterminate(false);
            progressBar.setProgress(pct);
            setStatus(
                    String.format(
                            Locale.KOREA,
                            "다운로드 중… %d%% (%s / %s)",
                            pct,
                            formatSize(downloaded),
                            formatSize(total)));
        } else {
            progressBar.setIndeterminate(true);
            setStatus("다운로드 중… " + formatSize(downloaded));
        }
    }

    void launchInstaller(File apkFile) {
        if (apkFile == null || !apkFile.isFile()) {
            readyApk = null;
            setStatus("설치 파일을 찾을 수 없습니다. 다시 다운로드해 주세요.");
            if (primaryButton != null) primaryButton.setText("다시 시도");
            return;
        }
        if (!canInstallPackages()) {
            pendingInstallFile = apkFile;
            setStatus("설정에서 '이 출처 허용'을 켠 뒤 돌아오면 설치를 이어갑니다.");
            try {
                Intent perm =
                        new Intent(
                                android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                                Uri.parse("package:" + a.getPackageName()));
                a.startActivity(perm);
            } catch (ActivityNotFoundException e) {
                setStatus("알 수 없는 앱 설치 권한 설정 화면을 열 수 없습니다.");
            }
            return;
        }
        try {
            Uri uri = FileProvider.getUriForFile(a, a.getPackageName() + ".apk-updates", apkFile);
            Intent install = new Intent(Intent.ACTION_VIEW);
            install.setDataAndType(uri, "application/vnd.android.package-archive");
            install.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
            setStatus("설치 화면을 열었습니다. 설치를 완료해 주세요.");
            a.startActivity(install);
        } catch (Exception e) {
            setStatus("설치 화면을 열지 못했습니다: " + a.error(e));
        }
    }

    private File updateDir() throws IOException {
        File dir = new File(a.getCacheDir(), "apk-updates");
        if (!dir.exists() && !dir.mkdirs()) {
            throw new IOException("업데이트 임시 폴더를 만들 수 없습니다.");
        }
        return dir;
    }

    private void cleanOldApks(File dir) {
        File[] files = dir.listFiles();
        if (files == null) return;
        for (File file : files) {
            file.delete();
        }
    }

    private static String apkFileName(long versionCode) {
        return "marui-update-" + versionCode + ".apk";
    }

    private void setStatus(String message) {
        if (statusView == null) return;
        statusView.setText(message);
        statusView.setVisibility(View.VISIBLE);
    }

    private static String formatSize(long bytes) {
        if (bytes < 1024) return bytes + " B";
        if (bytes < 1024 * 1024) return String.format(Locale.US, "%.1f KB", bytes / 1024.0);
        return String.format(Locale.US, "%.1f MB", bytes / (1024.0 * 1024.0));
    }
}
