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
        db.execSQL("CREATE TABLE IF NOT EXISTS config(k TEXT PRIMARY KEY,v TEXT NOT NULL)");
        db.execSQL("CREATE TABLE IF NOT EXISTS records(id TEXT PRIMARY KEY,origin TEXT UNIQUE,kind TEXT,at INTEGER,source TEXT,direction TEXT,body TEXT,hidden INTEGER NOT NULL DEFAULT 0)");
        db.execSQL("CREATE INDEX IF NOT EXISTS records_time ON records(kind,at)");
    }

    synchronized JSONObject get(String name) throws Exception {
        try (Cursor r = db.rawQuery("SELECT v FROM config WHERE k=?", new String[]{name})) {
            return r.moveToFirst() ? new JSONObject(r.getString(0)) : obj();
        }
    }

    synchronized void put(String name, JSONObject value) {
        db.execSQL("INSERT OR REPLACE INTO config VALUES(?,?)", new Object[]{name,value.toString()});
    }

    synchronized void expire(long now) throws Exception {
        JSONObject cfg = get("settings");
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
        long floor = Math.max(f.optLong("from"),cutoff(cfg,kind,System.currentTimeMillis())+1);
        int skip = Math.max(0,f.optInt("offset"));
        int limit = Math.min(grant == null ? 200 : 50, f.optInt("limit",50));
        JSONArray list = new JSONArray();
        try (Cursor r = db.rawQuery("SELECT id,at,source,direction,body FROM records WHERE hidden=0 AND kind=? AND at>=? AND at<? ORDER BY at DESC,id",
                new String[]{kind,String.valueOf(floor),String.valueOf(f.optLong("to",Long.MAX_VALUE))})) {
            while (list.length()<limit && r.moveToNext()) {
                String id=r.getString(0), src=r.getString(2), dir=r.getString(3), body=r.getString(4);
                if (grant!=null) {
                    if (!allowed(grant,kind,src,dir)) continue;
                    body = protect(cfg,body,true);
                    if (kind.equals("sms")) src = protect(cfg,src,true);
                    if (body==null || src==null) continue;
                }
                if (!src.equals(str(f,"source",src)) || !dir.equals(str(f,"direction",dir))
                        || !id.equals(str(f,"id",id)) || !body.contains(str(f,"query")) || skip-- > 0) continue;
                list.put(obj("id",id,"at",r.getLong(1),"source",src,"direction",dir,"body",body));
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
