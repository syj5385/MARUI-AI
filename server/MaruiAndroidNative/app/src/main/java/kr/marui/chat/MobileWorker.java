package kr.marui.chat;

import static kr.marui.chat.MobilePolicy.*;
import android.Manifest;
import android.content.*;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.provider.Telephony;
import androidx.annotation.NonNull;
import androidx.work.*;
import java.io.IOException;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;

public final class MobileWorker extends Worker {
    public MobileWorker(@NonNull Context context, @NonNull WorkerParameters params) { super(context,params); }

    static void schedule(Context c) {
        WorkManager.getInstance(c).enqueueUniquePeriodicWork("mobile-local-maintenance",
                ExistingPeriodicWorkPolicy.KEEP,
                new PeriodicWorkRequest.Builder(MobileWorker.class,15,TimeUnit.MINUTES).build());
    }

    static void error(Context c,String key,boolean failed) {
        c.getSharedPreferences("local_health",0).edit().putBoolean(key,failed).apply();
    }

    @NonNull @Override public Result doWork() {
        Context c=getApplicationContext();
        try {
            MobileStore store=MobileStore.open(c);
            store.expire(System.currentTimeMillis());
            JSONObject cfg=store.get("settings");
            try {
                if (cfg.optBoolean("sms")) {
                    long start=Math.max(cfg.optLong("checked")-DAY,cutoff(cfg,"sms",System.currentTimeMillis()));
                    scan(c,store,start,System.currentTimeMillis(),false,false);
                }
                error(c,"sms",false);
            } catch(Exception failed) {
                error(c,"sms",true);
            }
            MobileSchedules.tick(c,store);
            return Result.success();
        } catch (Exception e) {
            error(c,"sms",true);
            return Result.failure();
        }
    }

    private static Cursor query(ContentResolver cr,Uri uri,String[] fields,String where,String... args) throws IOException {
        Cursor r=cr.query(uri,fields,where,args,null);
        if (r==null) throw new IOException("문자함을 열 수 없습니다.");
        return r;
    }

    static final class Report {
        int added, duplicates, deleted, protectedCount, filtered, empty, scanned;
        boolean smsFailed, mmsFailed;

        void record(MobileStore.Outcome outcome) {
            switch (outcome) {
                case ADDED -> added++;
                case DUPLICATE -> duplicates++;
                case DELETED -> deleted++;
                case PROTECTED -> protectedCount++;
                case FILTERED -> filtered++;
            }
        }

        String details(JSONObject cfg) {
            StringBuilder text = new StringBuilder("새로 가져온 문자 ").append(added).append("건");
            if (smsFailed) text.append("\nSMS 문자함을 읽지 못했습니다. 문자 읽기 권한을 확인하세요.");
            if (mmsFailed) text.append("\nMMS 문자함 또는 텍스트 일부를 읽지 못했습니다.");
            if (scanned == 0 && !smsFailed && !mmsFailed)
                text.append("\n선택한 유형과 기간에 읽을 수 있는 문자가 없습니다.");
            if (duplicates > 0) text.append("\n이미 수집한 문자 ").append(duplicates).append("건");
            if (deleted > 0) text.append("\n이전에 삭제한 문자 ").append(deleted).append("건");
            if (protectedCount > 0) text.append("\n민감정보 보호로 제외 ").append(protectedCount).append("건");
            if (filtered > 0) text.append("\n번호 또는 수집 조건에서 제외 ").append(filtered).append("건");
            if (empty > 0) text.append("\n번호 또는 본문을 확인할 수 없는 문자 ").append(empty).append("건");
            if (added == 0 && !cfg.optBoolean("receivedMms"))
                text.append("\n긴 문자는 ‘수신 MMS 텍스트’를 켠 뒤 다시 가져오세요.");
            if (added == 0) text.append("\nRCS 채팅은 문자함에서 가져올 수 없습니다.");
            return text.toString();
        }
    }

    static Report scan(Context c, MobileStore db, long from, long until, boolean manual,
                       boolean restore) throws Exception {
        if (c.checkSelfPermission(Manifest.permission.READ_SMS) != PackageManager.PERMISSION_GRANTED)
            throw new IOException("이 기기에서 문자 읽기 권한을 확인하세요.");
        JSONObject cfg = db.get("settings");
        Report report = new Report();
        if (!cfg.optBoolean("sms")) return report;
        for (String direction : MobileSettings.DIRECTIONS) {
            if (!cfg.optBoolean(direction)) continue;
            long start = manual ? from : Math.max(from, cfg.optLong("since"+direction,Long.MAX_VALUE));
            if (start > until) continue;
            try {
                readBox(c.getContentResolver(), cfg, direction, start, until, report,
                        (key, at, number, body) -> db.ingest("sms", key, at, number, direction,
                                body, false, manual, restore));
            } catch (SecurityException | IllegalArgumentException | IOException failure) {
                if (direction.endsWith("Mms")) report.mmsFailed = true;
                else report.smsFailed = true;
            }
        }
        if (!manual) synchronized (db) {
            if (report.smsFailed || report.mmsFailed) throw new IOException("문자함 접근을 확인하세요.");
            JSONObject latest = db.get("settings");
            latest.put("checked", Math.max(until, latest.optLong("checked")));
            db.put("settings", latest);
        }
        return report;
    }

    interface Sink {
        MobileStore.Outcome add(String key, long at, String number, String body) throws Exception;
    }

    static void readBox(ContentResolver cr, JSONObject cfg, String direction, long from,
                        long until, Report report, Sink sink) throws Exception {
        boolean sent = direction.startsWith("sent");
        boolean mms = direction.endsWith("Mms");
        Uri uri = mms ? (sent ? Telephony.Mms.Sent.CONTENT_URI : Telephony.Mms.Inbox.CONTENT_URI)
                : (sent ? Telephony.Sms.Sent.CONTENT_URI : Telephony.Sms.Inbox.CONTENT_URI);
        String[] fields = mms ? new String[]{"_id","date"} : new String[]{"_id","date","address","body"};
        long unit = mms ? 1000L : 1L;
        try (Cursor r = query(cr, uri, fields, "date>=? AND date<=?",
                String.valueOf(from/unit), String.valueOf(until/unit))) {
            while (r.moveToNext()) {
                long at = r.getLong(1)*unit;
                if (at < from || at > until) continue;
                report.scanned++;
                long id = r.getLong(0);
                String source;
                if (mms) {
                    try (Cursor a = query(cr, Uri.parse("content://mms/"+id+"/addr"),
                            new String[]{"address"}, "type=?", sent?"151":"137")) {
                        source = a.getCount()==1 && a.moveToFirst() ? a.getString(0) : null;
                    }
                } else source = r.getString(2);
                if (source == null || source.isEmpty()) {
                    report.empty++;
                    continue;
                }
                String number = phone(source);
                if (!collect(cfg, "sms", number, direction, false)) {
                    report.filtered++;
                    continue;
                }
                String body;
                if (mms) {
                    StringBuilder text = new StringBuilder();
                    try (Cursor part = query(cr, Uri.parse("content://mms/"+id+"/part"),
                            new String[]{"text"}, "ct=?", "text/plain")) {
                        while (part.moveToNext()) if (!part.isNull(0)) text.append(part.getString(0)).append('\n');
                    }
                    body = text.toString().trim();
                } else body = r.getString(3);
                if (body == null || body.trim().isEmpty()) {
                    report.empty++;
                    continue;
                }
                report.record(sink.add(direction+":"+id+":"+at, at, number, body));
            }
        }
    }
}
