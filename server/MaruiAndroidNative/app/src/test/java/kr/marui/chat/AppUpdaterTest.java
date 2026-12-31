package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import android.app.Dialog;
import android.content.Intent;
import android.os.Looper;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.TextView;

import org.json.JSONObject;
import org.junit.After;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowPackageManager;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Locale;
import java.util.function.Supplier;

@RunWith(RobolectricTestRunner.class)
@Config(sdk = 35, qualifiers = "ko-rKR-w390dp-h844dp")
public class AppUpdaterTest {
    private final Supplier<Gateway> originalFactory = AppUpdater.clientFactory;

    @After
    public void tearDown() {
        AppUpdater.clientFactory = originalFactory;
    }

    private static String sha256Hex(byte[] data) throws Exception {
        StringBuilder hex = new StringBuilder(64);
        for (byte b : MessageDigest.getInstance("SHA-256").digest(data)) {
            hex.append(String.format(Locale.ROOT, "%02x", b & 255));
        }
        return hex.toString();
    }

    private static void drain(MainActivity a) throws Exception {
        long deadline = System.currentTimeMillis() + 5000;
        while (System.currentTimeMillis() < deadline) {
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            Thread.sleep(20);
        }
    }

    private static void waitUntil(MainActivity a, java.util.function.BooleanSupplier condition)
            throws Exception {
        long deadline = System.currentTimeMillis() + 5000;
        while (System.currentTimeMillis() < deadline) {
            Shadows.shadowOf(Looper.getMainLooper()).idle();
            if (condition.getAsBoolean()) return;
            Thread.sleep(20);
        }
        Shadows.shadowOf(Looper.getMainLooper()).idle();
    }

    private static Button findButton(View root, String text) {
        if (root instanceof Button b && text.equals(b.getText().toString())) return b;
        if (root instanceof ViewGroup group) {
            for (int i = 0; i < group.getChildCount(); i++) {
                Button found = findButton(group.getChildAt(i), text);
                if (found != null) return found;
            }
        }
        return null;
    }

    private static boolean containsText(View root, String needle) {
        if (root instanceof TextView tv && tv.getText() != null
                && tv.getText().toString().contains(needle)) {
            return true;
        }
        if (root instanceof ViewGroup group) {
            for (int i = 0; i < group.getChildCount(); i++) {
                if (containsText(group.getChildAt(i), needle)) return true;
            }
        }
        return false;
    }

    private static final class FakeGateway extends Gateway {
        final JSONObject info;
        final byte[] apkPayload;

        FakeGateway(JSONObject info, byte[] apkPayload) {
            this.info = info;
            this.apkPayload = apkPayload;
        }

        @Override
        void verifyApk(android.content.pm.PackageManager pm,File file,long code) {
            assertEquals(999,code);
        }

        @Override
        JSONObject androidUpdateInfo() {
            return info;
        }

        @Override
        String downloadApk(String path, File destination, ApkProgress progress) throws Exception {
            assertEquals("/v1/android/update/apk", path);
            try (FileOutputStream out = new FileOutputStream(destination)) {
                out.write(apkPayload);
            }
            if (progress != null) progress.onProgress(apkPayload.length, apkPayload.length);
            return sha256Hex(apkPayload);
        }
    }

    @Test
    public void mandatoryUpdateBlocksBackAndInstallsAfterPermission() throws Exception {
        byte[] apkBytes = "PK\u0003\u0004marui-release-apk".getBytes(StandardCharsets.UTF_8);
        String sha = sha256Hex(apkBytes);
        JSONObject info =
                obj(
                        "available",
                        true,
                        "application_id",
                        "kr.marui.chat.nativeapp",
                        "version_code",
                        999,
                        "version_name",
                        "2.0.0",
                        "min_supported_version_code",
                        999,
                        "force_update",
                        true,
                        "release_notes",
                        "필수 보안 업데이트입니다.",
                        "sha256",
                        sha,
                        "size_bytes",
                        apkBytes.length,
                        "download_path",
                        "/v1/android/update/apk");
        AppUpdater.clientFactory = () -> new FakeGateway(info, apkBytes);

        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            ShadowPackageManager spm = Shadows.shadowOf(a.getPackageManager());
            spm.setCanRequestPackageInstalls(false);

            waitUntil(a, () -> a.updater.isBlocking());
            assertTrue(a.updater.isBlocking());
            assertEquals(1, a.dialogs.size());
            Dialog dialog = a.dialogs.get(0);
            View root = dialog.findViewById(R.id.page);
            assertEquals("앱 업데이트 필요", ((TextView) root.findViewById(R.id.pageTitle)).getText().toString());
            assertEquals(View.GONE, root.findViewById(R.id.close).getVisibility());
            assertEquals(View.GONE, root.findViewById(R.id.back).getVisibility());
            assertNull(findButton(root, "나중에"));
            assertTrue(containsText(root, "필수 보안 업데이트입니다."));

            // Back press and closeDialogs must not dismiss a mandatory update dialog.
            a.onBackPressed();
            a.closeDialogs();
            assertTrue(a.updater.isBlocking());
            assertTrue(dialog.isShowing());

            Button updateBtn = findButton(root, "업데이트");
            assertNotNull(updateBtn);
            updateBtn.performClick();

            waitUntil(
                    a,
                    () -> {
                        Intent started = Shadows.shadowOf(a).peekNextStartedActivity();
                        return started != null
                                && android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES.equals(
                                        started.getAction());
                    });
            Intent permIntent = Shadows.shadowOf(a).getNextStartedActivity();
            assertNotNull(permIntent);
            assertEquals(
                    android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                    permIntent.getAction());

            // User enables unknown-app install permission and returns to the app.
            spm.setCanRequestPackageInstalls(true);
            a.onResume();
            Shadows.shadowOf(Looper.getMainLooper()).idle();

            Intent installIntent = Shadows.shadowOf(a).getNextStartedActivity();
            assertNotNull(installIntent);
            assertEquals(Intent.ACTION_VIEW, installIntent.getAction());
            assertEquals("application/vnd.android.package-archive", installIntent.getType());
            assertNotNull(installIntent.getData());
            assertTrue(installIntent.getData().toString().contains("kr.marui.chat.nativeapp.apk-updates"));
            assertTrue((installIntent.getFlags() & Intent.FLAG_GRANT_READ_URI_PERMISSION) != 0);
        }
    }

    @Test
    public void rejectsTamperedApkChecksum() throws Exception {
        byte[] apkBytes = "corrupted-apk".getBytes(StandardCharsets.UTF_8);
        JSONObject info =
                obj(
                        "available",
                        true,
                        "application_id",
                        "kr.marui.chat.nativeapp",
                        "version_code",
                        999,
                        "version_name",
                        "2.0.0",
                        "force_update",
                        true,
                        "sha256",
                        "0000000000000000000000000000000000000000000000000000000000000000",
                        "size_bytes",
                        apkBytes.length,
                        "download_path",
                        "/v1/android/update/apk");
        AppUpdater.clientFactory = () -> new FakeGateway(info, apkBytes);

        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            Shadows.shadowOf(a.getPackageManager()).setCanRequestPackageInstalls(true);
            waitUntil(a, () -> a.updater.isBlocking());
            View root = a.dialogs.get(0).findViewById(R.id.page);
            findButton(root, "업데이트").performClick();

            waitUntil(a, () -> findButton(root, "다시 시도") != null);
            assertTrue(containsText(root, "SHA-256"));
            assertNull(Shadows.shadowOf(a).peekNextStartedActivity());
        }
    }

    @Test
    public void noDialogWhenAlreadyLatestVersion() throws Exception {
        JSONObject info =
                obj(
                        "available",
                        true,
                        "application_id",
                        "kr.marui.chat.nativeapp",
                        "version_code",
                        1,
                        "version_name",
                        "0.0.1",
                        "force_update",
                        true,
                        "sha256",
                        "0000000000000000000000000000000000000000000000000000000000000000",
                        "size_bytes",
                        10);
        AppUpdater.clientFactory = () -> new FakeGateway(info, new byte[0]);

        try (var controller = Robolectric.buildActivity(MainActivity.class).setup()) {
            MainActivity a = controller.get();
            drain(a);
            assertFalse(a.updater.isBlocking());
            assertTrue(a.dialogs.isEmpty());
        }
    }
}
