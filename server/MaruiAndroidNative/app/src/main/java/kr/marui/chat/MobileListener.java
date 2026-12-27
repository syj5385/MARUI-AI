package kr.marui.chat;

import android.app.Notification;
import android.os.*;
import android.service.notification.*;
import org.json.JSONObject;
import java.util.*;
import java.util.concurrent.*;

public final class MobileListener extends NotificationListenerService {
    private static final ExecutorService IO = Executors.newSingleThreadExecutor();

    @Override public void onNotificationPosted(StatusBarNotification item) {
        if (item == null || item.getPackageName().equals(getPackageName())) return;
        IO.execute(() -> {
            try {
                MobileStore store = MobileStore.open(this);
                String source = item.getPackageName();
                Notification n = item.getNotification();
                if (!MobilePolicy.collect(store.get("settings"),"notification",source,"",item.isOngoing())) return;
                Bundle extras = n.extras;
                if (extras == null || (n.flags & Notification.FLAG_GROUP_SUMMARY)!=0) return;
                String key = item.getKey();
                Parcelable[] messages = extras.getParcelableArray(Notification.EXTRA_MESSAGES);
                if (messages!=null && messages.length>0) {
                    Map<String,Integer> repeats = new HashMap<>();
                    for (Parcelable part:messages) {
                        if (!(part instanceof Bundle b)) continue;
                        String body = b.getCharSequence("text","").toString();
                        if (body.isEmpty()) continue;
                        String sender = b.getCharSequence("sender","").toString();
                        long time = b.getLong("time");
                        String fingerprint = key+"|"+time+"|"+sender+"|"+body;
                        int occurrence = repeats.merge(fingerprint,1,Integer::sum);
                        store.ingest("notification",fingerprint+"|"+occurrence,
                                time>0 ? time:item.getPostTime(),source,"",sender+"\n"+body,item.isOngoing(),false,false);
                    }
                    return;
                }
                String title = extras.getCharSequence(Notification.EXTRA_TITLE,"").toString();
                String text = extras.getCharSequence(Notification.EXTRA_BIG_TEXT,
                        extras.getCharSequence(Notification.EXTRA_TEXT,"")).toString();
                String body=(title+"\n"+text).trim();
                JSONObject live = store.get("active");
                String id=MobilePolicy.hash(key);
                String signature=MobilePolicy.hash(body);
                if (signature.equals(live.optString(id))) return;
                store.ingest("notification",key+"|"+item.getPostTime()+"|"+body,
                        item.getPostTime(),source,"",body,item.isOngoing(),false,false);
                live.put(id,signature);
                store.put("active",live);
            } catch (Exception e) {
                MobileWorker.error(this,"notification",true);
            }
        });
    }

    @Override public void onNotificationRemoved(StatusBarNotification item) {
        IO.execute(() -> {
            try {
                MobileStore db=MobileStore.open(this);
                JSONObject live=db.get("active");
                live.remove(MobilePolicy.hash(item.getKey()));
                db.put("active",live);
            } catch (Exception e) {
                MobileWorker.error(this,"notification",true);
            }
        });
    }

    @Override public void onListenerConnected() {
        MobileWorker.error(this,"notification",false);
    }

    @Override public void onListenerDisconnected() {
        MobileWorker.error(this,"notification",true);
    }
}
