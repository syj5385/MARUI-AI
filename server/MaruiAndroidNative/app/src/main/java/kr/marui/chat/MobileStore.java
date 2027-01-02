package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MobilePolicy.*;

import android.content.Context;
import android.database.Cursor;
import android.security.keystore.*;
import android.util.AtomicFile;
import java.io.*;
import java.security.*;
import java.util.*;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import net.zetetic.database.sqlcipher.SQLiteDatabase;
import org.json.*;

/** One installation, independent of login credentials and push registration. */
final class MobileStore {
    private static MobileStore instance;
    private final SQLiteDatabase db;
    private long timelineVersion;
    private static final String ALIAS = "marui.mobile.db.v1";

    static synchronized MobileStore open(Context c) throws Exception {
        if (instance == null) instance = new MobileStore(c.getApplicationContext());
        return instance;
    }

    private static byte[] passphrase(File dir, boolean existing) throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        AtomicFile wrapped = new AtomicFile(new File(dir, "mobile.key"));
        Cipher box = Cipher.getInstance("AES/GCM/NoPadding");
        if (wrapped.getBaseFile().exists()) {
            byte[] data = wrapped.readFully();
            box.init(Cipher.DECRYPT_MODE, ks.getKey(ALIAS, null), new GCMParameterSpec(128, data, 0, 12));
            return box.doFinal(data, 12, data.length - 12);
        }
        if (existing) throw new IOException("저장소 키를 찾을 수 없습니다.");
        KeyGenerator gen = KeyGenerator.getInstance("AES", "AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setKeySize(256).setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        box.init(Cipher.ENCRYPT_MODE, gen.generateKey());
        byte[] secret = new byte[32];
        new SecureRandom().nextBytes(secret);
        FileOutputStream out = wrapped.startWrite();
        try {
            out.write(box.getIV());
            out.write(box.doFinal(secret));
            wrapped.finishWrite(out);
        } catch (Exception e) {
            wrapped.failWrite(out);
            throw e;
        }
        return secret;
    }

    private MobileStore(Context c) throws Exception {
        System.loadLibrary("sqlcipher");
        File file = new File(c.getNoBackupFilesDir(), "mobile.db");
        byte[] key = passphrase(file.getParentFile(), file.exists());
        try {
            db = SQLiteDatabase.openOrCreateDatabase(file, key, null, null);
        } finally {
            Arrays.fill(key, (byte) 0);
        }
        db.execSQL("CREATE TABLE IF NOT EXISTS device_runs(seq INTEGER PRIMARY KEY AUTOINCREMENT,scope TEXT NOT NULL,task TEXT NOT NULL,kind TEXT NOT NULL,title TEXT,ready INTEGER NOT NULL,failed INTEGER NOT NULL,seen INTEGER DEFAULT 0,payload TEXT NOT NULL)");
        boolean missingSession, missingOrigin;
        try(Cursor columns=db.rawQuery("SELECT * FROM device_runs LIMIT 0",null)) {
            missingOrigin=columns.getColumnIndex("origin_turn")<0;
            missingSession=columns.getColumnIndex("sid")<0;
        }
        if(missingSession)db.execSQL("ALTER TABLE device_runs ADD COLUMN sid TEXT NOT NULL DEFAULT ''");
        db.execSQL("CREATE INDEX IF NOT EXISTS device_runs_session ON device_runs(scope,sid,ready,seq)");
        db.execSQL("CREATE INDEX IF NOT EXISTS device_runs_time ON device_runs(scope,ready DESC)");
        db.execSQL("CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT NOT NULL)");
        if(missingOrigin) migrateRunOrigins();
        db.execSQL("CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,origin TEXT UNIQUE,kind TEXT,at INTEGER,source TEXT,direction TEXT,body TEXT,hidden INTEGER NOT NULL DEFAULT 0)");
        db.execSQL("CREATE INDEX IF NOT EXISTS records_time ON records(kind,at)");
    }

    private void migrateRunOrigins() {
        db.beginTransaction();
        try {
            db.execSQL("ALTER TABLE device_runs ADD COLUMN origin_turn TEXT NOT NULL DEFAULT ''");
            // Recover only exact schedule links that still exist on this installation.
            try(Cursor rows=db.rawQuery("SELECT k,v FROM config WHERE k GLOB 'schedule:*'",null)) {
                while(rows.moveToNext()) {
                    String scope=rows.getString(0).substring("schedule:".length());
                    JSONObject jobs;
                    try { jobs=new JSONObject(rows.getString(1)); }
                    catch(JSONException malformed) { continue; }
                    for(Iterator<String> keys=jobs.keys();keys.hasNext();) {
                        String id=keys.next();
                        JSONObject job=child(jobs,id);
                        String turn=str(job,"originTurn"), sid=str(job,"session");
                        if(turn.isEmpty() || sid.isEmpty() || id.isEmpty() || !id.equals(str(job,"id")))continue;
                        db.execSQL("UPDATE device_runs SET origin_turn=? WHERE scope=? AND task=? AND sid=?",
                                new Object[]{turn,scope,id,sid});
                    }
                }
            }
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    synchronized JSONObject get(String name) throws Exception {
        try (Cursor r = db.rawQuery("SELECT v FROM config WHERE k=?", new String[]{name})) {
            return r.moveToFirst() ? new JSONObject(r.getString(0)) : obj();
        }
    }

    synchronized void put(String name, JSONObject value) {
        db.execSQL("INSERT OR REPLACE INTO config VALUES(?,?)", new Object[]{name,value.toString()});
        if(name.startsWith("schedule:"))timelineVersion++;
    }

    static boolean exists(Context c, String scope) {
        return scope!=null && !scope.isEmpty() && new File(c.getNoBackupFilesDir(),"mobile.db").exists();
    }

    // Earlier versions kept one latest result inside each schedule. Move it once,
    // without re-registering or executing the schedule, even when the inbox opens first.
    synchronized JSONObject schedules(String scope) throws Exception {
        String storage="schedule:"+scope;
        JSONObject jobs=get(storage);
        List<JSONObject> previous = new ArrayList<>();
        for (Iterator<String> it = jobs.keys(); it.hasNext();) {
            JSONObject job = child(jobs, it.next());
            if (job.optJSONObject("result") != null) previous.add(job);
        }
        if (!previous.isEmpty()) {
            db.beginTransaction();
            try {
                for (JSONObject job : previous) {
                    recordRun(scope, job, job.getJSONObject("result"), false);
                    job.remove("result");
                }
                put(storage, jobs);
                expireRuns(get("settings"), System.currentTimeMillis());
                db.setTransactionSuccessful();
            } finally {
                db.endTransaction();
            }
        }
        return jobs;
    }

    synchronized void recordRun(String scope,JSONObject job,JSONObject result,boolean failed) {
        db.execSQL("INSERT INTO device_runs(scope,task,kind,title,ready,failed,payload,sid,origin_turn) VALUES(?,?,?,?,?,?,?,?,?)",
                new Object[]{scope,str(job,"id"),str(job,"kind"),str(job,"title"),result.optLong("at",System.currentTimeMillis())/1000,
                        failed?1:0,result.toString(),str(job,"session"),str(job,"originTurn")});
        timelineVersion++;
    }

    // Earlier inbox entries only kept the random task ID. Never match by title or time.
    synchronized void linkLegacyRuns(String scope,String sid,JSONArray tasks) {
        if(scope.isEmpty() || sid.isEmpty() || tasks.length()==0)return;
        db.beginTransaction();
        try {
            for(int i=0;i<tasks.length();i++) {
                String id=tasks.optString(i);
                if(id.matches("[0-9a-f-]{36}"))
                    db.execSQL("UPDATE device_runs SET sid=? WHERE scope=? AND sid='' AND task=?",
                            new Object[]{sid,scope,id});
            }
            db.setTransactionSuccessful();
            timelineVersion++;
        } finally {db.endTransaction();}
    }

    synchronized DeviceTimeline.Snapshot timeline(String scope,String sid,long previous) throws Exception {
        if(scope.isEmpty() || sid.isEmpty() || previous==timelineVersion)return null;
        List<JSONObject> jobs=MobileSchedules.localRows(schedules(scope),sid);
        List<DeviceTimeline.Result> runs=new ArrayList<>();
        try(Cursor r=db.rawQuery("SELECT seq,ready,title,failed,payload,origin_turn FROM device_runs "+
                "WHERE scope=? AND sid=? ORDER BY ready,seq",new String[]{scope,sid})) {
            while(r.moveToNext()) {
                String answer=str(new JSONObject(r.getString(4)),"answer","결과가 없습니다.");
                runs.add(new DeviceTimeline.Result(r.getLong(0),r.getLong(1),r.getString(2),r.getInt(3)!=0,answer,r.getString(5)));
            }
        }
        return new DeviceTimeline.Snapshot(timelineVersion,jobs,runs);
    }

    synchronized void finishRun(String scope,JSONObject jobs,JSONObject job,JSONObject result,boolean failed) {
        db.beginTransaction();
        try {
            if(result!=null) recordRun(scope,job,result,failed);
            put("schedule:"+scope,jobs);
            db.setTransactionSuccessful();
        } finally { db.endTransaction(); }
    }

    synchronized long notificationRun(String scope, String task, String seq) {
        try (Cursor r = db.rawQuery("SELECT seq FROM device_runs WHERE scope=? AND task=? AND seq=?",
                new String[]{scope, task, seq})) {
            return r.moveToFirst() ? r.getLong(0) : 0;
        }
    }

    synchronized long unreadRuns(String scope) {
        try (Cursor r = db.rawQuery("SELECT COUNT(*) FROM device_runs WHERE scope=? AND seen=0", new String[]{scope})) {
            r.moveToFirst();
            return r.getLong(0);
        }
    }

    synchronized long latestRun(String scope,String task) {
        String sql="SELECT COALESCE(MAX(seq),0) FROM device_runs WHERE scope=?";
        String[] args={scope};
        if(task!=null) {
            sql+=" AND task=?";
            args=new String[]{scope,task};
        }
        try (Cursor r=db.rawQuery(sql,args)) {r.moveToFirst();return r.getLong(0);}
    }

    synchronized List<JSONObject> runRows(String scope,String category,long upper,long lower) throws Exception {
        String filter="failed".equals(category)?" AND failed=1":"unread".equals(category)?" AND seen=0":"";
        List<JSONObject> list=new ArrayList<>();
        try (Cursor r=db.rawQuery("SELECT seq,title,ready,seen,failed,payload FROM device_runs WHERE scope=? AND ready<? AND ready>=?"
                +filter+" ORDER BY ready DESC,seq DESC",new String[]{scope,String.valueOf(upper),String.valueOf(lower)})) {
            while (r.moveToNext()) {
                String text=str(new JSONObject(r.getString(5)),"answer");
                list.add(obj("turn_id","local:"+r.getLong(0),"title",r.getString(1),"ready",r.getLong(2),
                        "seen",r.getInt(3),"failed",r.getInt(4),"summary",text.substring(0,Math.min(140,text.length()))));
            }
        }
        return list;
    }

    synchronized void updateRuns(String scope,long seq,boolean through,boolean delete) {
        String op=delete?"DELETE FROM device_runs":"UPDATE device_runs SET seen=1";
        db.execSQL(op+" WHERE scope=? AND seq"+(through?"<=?":"=?"),new Object[]{scope,seq});
        if(delete)timelineVersion++;
    }

    synchronized JSONObject openRun(String scope,long seq) throws Exception {
        try (Cursor r=db.rawQuery("SELECT payload FROM device_runs WHERE scope=? AND seq=?",
                new String[]{scope,String.valueOf(seq)})) {
            if(!r.moveToFirst()) throw new IOException("이 기기의 실행 결과를 찾을 수 없습니다.");
            JSONObject result=new JSONObject(r.getString(0));
            updateRuns(scope,seq,false,false);
            return result;
        }
    }

    private void expireRuns(JSONObject cfg, long now) {
        timelineVersion++;
        for (String kind : new String[]{"sms", "notification"}) {
            db.execSQL("DELETE FROM device_runs WHERE kind IN (?, 'both') AND ready<=?",
                    new Object[]{kind, cutoff(cfg, kind, now) / 1000});
        }
    }

    synchronized void expire(long now) throws Exception {
        JSONObject cfg = get("settings");
        expireRuns(cfg, now);
        for (String kind : new String[]{"sms","notification"}) {
            db.execSQL("DELETE FROM records WHERE kind=? AND at<=?",new Object[]{kind,cutoff(cfg,kind,now)});
        }
    }

    enum Outcome { ADDED, DUPLICATE, DELETED, PROTECTED, FILTERED }

    synchronized Outcome ingest(String kind, String origin, long at, String source, String direction,
                             String text, boolean ongoing, boolean manual, boolean restore) throws Exception {
        JSONObject cfg = get("settings");
        if (!collect(cfg,kind,source,direction,ongoing) || text.trim().isEmpty()
                || at <= cutoff(cfg,kind,System.currentTimeMillis())) return Outcome.FILTERED;
        if (kind.equals("sms") && !manual && at < cfg.optLong("since"+direction,Long.MAX_VALUE)) return Outcome.FILTERED;
        String body = protect(cfg,text,false);
        String label = kind.equals("sms") ? protect(cfg,source,false) : source;
        if (body == null || label == null) return Outcome.PROTECTED;
        String tag = hash(kind + ":" + origin);
        // All mutations share this store monitor. Do not infer an insert from a global count.
        try (Cursor prior = db.rawQuery("SELECT hidden FROM records WHERE origin=?", new String[]{tag})) {
            if (prior.moveToFirst()) {
                if (prior.getInt(0) == 0) return Outcome.DUPLICATE;
                if (!restore) return Outcome.DELETED;
            }
        }
        // Never replace a visible record's opaque ID. Re-import and tombstone removal are atomic.
        db.beginTransaction();
        try {
            if (restore && kind.equals("sms"))
                db.execSQL("DELETE FROM records WHERE hidden=1 AND origin=?", new Object[]{tag});
            db.execSQL("INSERT INTO records VALUES(?,?,?,?,?,?,?,0)",
                    new Object[]{UUID.randomUUID().toString(),tag,kind,at,label,direction,body});
            db.setTransactionSuccessful();
            return Outcome.ADDED;
        } finally {
            db.endTransaction();
        }
    }

    // Local management is a separate entry point, never an option supplied by an AI tool.
    synchronized JSONArray manage(String kind, JSONObject filter) throws Exception {
        return select(kind,filter,null);
    }

    synchronized JSONArray read(String scope, String kind, JSONObject filter) throws Exception {
        JSONObject policy = get("grant:"+scope);
        if (!policy.optBoolean(kind+"Read")) throw new SecurityException();
        return select(kind,filter,policy);
    }

    private JSONArray select(String kind, JSONObject f, JSONObject grant) throws Exception {
        JSONObject cfg = get("settings");
        long now=System.currentTimeMillis();
        boolean combined=grant==null && "all".equals(kind);
        long floor=Math.max(f.optLong("from"),combined?0:cutoff(cfg,kind,now)+1);
        int skip = Math.max(0,f.optInt("offset"));
        int limit = Math.min(grant == null ? 200 : 50, f.optInt("limit",50));
        JSONArray list = new JSONArray();
        String end=String.valueOf(f.optLong("to",Long.MAX_VALUE));
        String[] args=combined?new String[]{String.valueOf(floor),end}:new String[]{kind,String.valueOf(floor),end};
        String sql="SELECT id,at,source,direction,body,kind FROM records WHERE hidden=0 "
                +(combined?"":"AND kind=? ")+"AND at>=? AND at<? ORDER BY at DESC,id";
        try (Cursor r = db.rawQuery(sql,args)) {
            while (list.length()<limit && r.moveToNext()) {
                String id=r.getString(0), src=r.getString(2), dir=r.getString(3), body=r.getString(4);
                if (grant!=null) {
                    if (!allowed(grant,kind,src,dir)) continue;
                    body = protect(cfg,body,true);
                    if (kind.equals("sms")) src = protect(cfg,src,true);
                    if (body==null || src==null) continue;
                }
                String actual=r.getString(5);
                if(combined && r.getLong(1)<=cutoff(cfg,actual,now))continue;
                String source=str(f,"source",src);
                if(combined && actual.equals("sms") && f.has("source"))source=phone(source);
                if (!src.equals(source) || !dir.equals(str(f,"direction",dir))
                        || !id.equals(str(f,"id",id)) || !body.contains(str(f,"query")) || skip-- > 0) continue;
                JSONObject record=obj("id",id,"at",r.getLong(1),"source",src,"direction",dir,"body",body);
                if (grant==null) record.put("kind",actual);
                list.put(record);
            }
        }
        return list;
    }

    synchronized int count(String kind,long before) {
        try (Cursor r=db.rawQuery("SELECT count(*) FROM records WHERE kind=? AND hidden=0 AND at<?",
                new String[]{kind,String.valueOf(before)})) {
            r.moveToFirst();
            return r.getInt(0);
        }
    }

    synchronized int remove(String kind, Set<String> ids, String source, String scope) throws Exception {
        if ("all".equals(kind) && scope==null && ids!=null) {
            db.beginTransaction();
            try {
                int count=remove("sms",ids,source,null)+remove("notification",ids,source,null);
                db.setTransactionSuccessful();
                return count;
            } finally { db.endTransaction(); }
        }
        JSONObject grant = scope==null ? null : get("grant:"+scope);
        if (grant!=null && (!grant.optBoolean(kind+"Delete") || ids==null)) throw new SecurityException();
        db.beginTransaction();
        try {
            List<String> targets=new ArrayList<>();
            try (Cursor r=db.rawQuery("SELECT id,source,direction FROM records WHERE hidden=0 AND kind=?",
                    new String[]{kind})) {
                while (r.moveToNext()) {
                    if (ids!=null && !ids.contains(r.getString(0))) continue;
                    if (source!=null && !source.equals(r.getString(1))) continue;
                    if (grant!=null && !allowed(grant,kind,r.getString(1),r.getString(2))) throw new SecurityException();
                    targets.add(r.getString(0));
                }
            }
            for (String id:targets) {
                db.execSQL(kind.equals("sms")
                        ? "UPDATE records SET hidden=1,body=NULL,source=NULL,direction=NULL WHERE id=?"
                        : "DELETE FROM records WHERE id=?",new Object[]{id});
            }
            db.setTransactionSuccessful();
            return targets.size();
        } finally {
            db.endTransaction();
        }
    }
}
