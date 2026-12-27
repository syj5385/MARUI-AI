package kr.marui.chat;

import android.content.*;
import android.content.pm.PackageManager;

/** Manages selectable Android launcher app icons via activity-alias switching. */
final class AppIcons {
    static final String PREF_KEY = "marui-app-icon";
    static final String DEFAULT_ID = "ivory";

    static final class Option {
        final String id, label, aliasName;
        final int previewRes, largeNotificationRes;

        Option(String id, String label, String aliasName, int previewRes, int largeNotificationRes) {
            this.id = id;
            this.label = label;
            this.aliasName = aliasName;
            this.previewRes = previewRes;
            this.largeNotificationRes = largeNotificationRes;
        }
    }

    static final Option[] OPTIONS = {
        new Option("ivory", "아이보리", "kr.marui.chat.LauncherIvory", R.drawable.app_icon_ivory, R.drawable.notification_cats),
        new Option("white", "화이트", "kr.marui.chat.LauncherWhite", R.drawable.app_icon_white, R.drawable.app_icon_white),
        new Option("sky", "스카이", "kr.marui.chat.LauncherSky", R.drawable.app_icon_sky, R.drawable.app_icon_sky),
        new Option("peach", "피치", "kr.marui.chat.LauncherPeach", R.drawable.app_icon_peach, R.drawable.app_icon_peach),
        new Option("lavender", "라벤더", "kr.marui.chat.LauncherLavender", R.drawable.app_icon_lavender, R.drawable.app_icon_lavender),
        new Option("sage", "세이지", "kr.marui.chat.LauncherSage", R.drawable.app_icon_sage, R.drawable.app_icon_sage),
        new Option("black", "블랙", "kr.marui.chat.LauncherBlack", R.drawable.app_icon_black, R.drawable.app_icon_black),
    };

    private static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("marui-chat-prefs", Context.MODE_PRIVATE);
    }

    static Option find(String id) {
        for (Option option : OPTIONS) if (option.id.equals(id)) return option;
        return OPTIONS[0];
    }

    static String currentId(Context c) {
        return find(prefs(c).getString(PREF_KEY, DEFAULT_ID)).id;
    }

    static Option current(Context c) {
        return find(currentId(c));
    }

    static int largeNotificationIcon(Context c) {
        return current(c).largeNotificationRes;
    }

    static void apply(Context c, String id) {
        Option chosen = find(id);
        prefs(c).edit().putString(PREF_KEY, chosen.id).apply();
        PackageManager pm = c.getPackageManager();
        String pkg = c.getPackageName();
        // Enable the chosen alias before disabling the others so the launcher always sees an active entry.
        pm.setComponentEnabledSetting(
                new ComponentName(pkg, chosen.aliasName),
                PackageManager.COMPONENT_ENABLED_STATE_ENABLED,
                PackageManager.DONT_KILL_APP);
        for (Option option : OPTIONS) {
            if (option == chosen) continue;
            pm.setComponentEnabledSetting(
                    new ComponentName(pkg, option.aliasName),
                    PackageManager.COMPONENT_ENABLED_STATE_DISABLED,
                    PackageManager.DONT_KILL_APP);
        }
    }
}
