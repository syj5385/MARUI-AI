package kr.marui.chat;

import android.app.NotificationManager;
import android.content.Context;
import androidx.annotation.NonNull;
import androidx.work.*;
import java.util.concurrent.TimeUnit;

public final class DeliveryWorker extends Worker {
    public DeliveryWorker(@NonNull Context context, @NonNull WorkerParameters parameters) {
        super(context, parameters);
    }

    static void schedule(Context c, boolean refresh) {
        String id = Delivery.id(c);
        if (!Delivery.current(c,id)) return;
        WorkManager work = WorkManager.getInstance(c);
        Constraints online = new Constraints.Builder().setRequiredNetworkType(NetworkType.CONNECTED).build();
        Data data = new Data.Builder().putString("installation",id).putBoolean("refresh",refresh).build();
        if (refresh) {
            work.enqueueUniquePeriodicWork("renew-" + id, ExistingPeriodicWorkPolicy.KEEP,
                    new PeriodicWorkRequest.Builder(DeliveryWorker.class, 12, TimeUnit.HOURS)
                            .setInitialDelay(12,TimeUnit.HOURS).setConstraints(online)
                            .addTag(id).setInputData(data).build());
        }
        OneTimeWorkRequest.Builder request = new OneTimeWorkRequest.Builder(DeliveryWorker.class)
                .addTag(id).setConstraints(online).setInputData(data);
        if (!refresh && android.os.Build.VERSION.SDK_INT >= 31) request.setExpedited(OutOfQuotaPolicy.RUN_AS_NON_EXPEDITED_WORK_REQUEST);
        if (refresh) work.enqueueUniqueWork("refresh-" + id, ExistingWorkPolicy.KEEP, request.build());
        else work.enqueueUniqueWork("inbox-" + id, ExistingWorkPolicy.APPEND_OR_REPLACE, request.build());
    }

    @NonNull @Override public Result doWork() {
        Context c = getApplicationContext();
        String id = getInputData().getString("installation");
        if (id == null || !Delivery.current(c,id)) return Result.success();
        try {
            if (!c.getSystemService(NotificationManager.class).areNotificationsEnabled())
                throw new SecurityException();
            GatewayKeyStore.Login credential = new GatewayKeyStore(c).read();
            Delivery.sync(c,id,credential);
            if (getInputData().getBoolean("refresh",false) && Delivery.current(c,id)) {
                Delivery.register(c,id,credential);
                Delivery.sync(c,id,credential);
            }
            return Result.success();
        } catch (SecurityException unauthorized) {
            if (Delivery.current(c,id)) MessageService.disable(c);
            return Result.success();
        } catch (Exception unavailable) {
            return getRunAttemptCount() < 3 ? Result.retry() : Result.success();
        }
    }
}
