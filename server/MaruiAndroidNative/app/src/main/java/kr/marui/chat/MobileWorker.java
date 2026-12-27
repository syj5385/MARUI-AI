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

    static void scan(Context c,MobileStore db,long from,long until,boolean manual,boolean restore) throws Exception {
        if (c.checkSelfPermission(Manifest.permission.READ_SMS)!=PackageManager.PERMISSION_GRANTED)
            throw new IOException("이 기기에서 문자 읽기 권한을 확인하세요.");
        ContentResolver cr=c.getContentResolver();
        JSONObject cfg=db.get("settings");
        if (!cfg.optBoolean("sms")) return;
        for (boolean mms:new boolean[]{false,true}) {
            String box=mms?"msg_box":"type";
            String[] fields=mms ? new String[]{"_id","date",box}:new String[]{"_id","date",box,"address","body"};
            long unit=mms?1000L:1L;
            try (Cursor r=query(cr,mms?Telephony.Mms.CONTENT_URI:Telephony.Sms.CONTENT_URI,
                    fields,box+" IN (1,2) AND date>=? AND date<=?",String.valueOf(from/unit),String.valueOf(until/unit))) {
                while (r.moveToNext()) {
                    boolean sent=r.getInt(2)==2;
                    String dir=(sent?"sent":"received")+(mms?"Mms":"Sms");
                    long at=r.getLong(1)*unit;
                    if (at<from || !cfg.optBoolean(dir) || (!manual && at<cfg.optLong("since"+dir,Long.MAX_VALUE))) continue;
                    long id=r.getLong(0);
                    String source,body;
                    if (!mms) {
                        source=r.getString(3);
                        body=r.getString(4);
                    } else {
                        try (Cursor a=query(cr,Uri.parse("content://mms/"+id+"/addr"),
                                new String[]{"address"},"type=?",sent?"151":"137")) {
                            if (!a.moveToFirst() || a.getCount()!=1) continue;
                            source=a.getString(0);
                        }
                        StringBuilder text=new StringBuilder();
                        try (Cursor part=query(cr,Uri.parse("content://mms/"+id+"/part"),
                                new String[]{"text"},"ct=?","text/plain")) {
                            while (part.moveToNext()) if (!part.isNull(0)) text.append(part.getString(0)).append('\n');
                        }
                        body=text.toString().trim();
                    }
                    if (source==null || body==null) continue;
                    db.ingest("sms",dir+":"+id+":"+at,at,phone(source),dir,body,false,manual,restore);
                }
            }
        }
        if (!manual) synchronized (db) {
            JSONObject latest=db.get("settings");
            latest.put("checked",until);
            db.put("settings",latest);
        }
    }
}
