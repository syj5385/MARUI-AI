package kr.marui.chat;

import android.app.Application;
import org.json.JSONObject;

/** Keep launch checks independent of live releases. AppUpdaterTest supplies its own releases. */
public final class OfflineTestApplication extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        AppUpdater.clientFactory = () -> new Gateway() {
            @Override
            JSONObject androidUpdateInfo() {
                return Json.obj("available", false);
            }
        };
    }
}
