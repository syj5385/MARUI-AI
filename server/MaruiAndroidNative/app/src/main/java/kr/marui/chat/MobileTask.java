package kr.marui.chat;

import static kr.marui.chat.Json.*;
import android.content.Context;
import android.security.keystore.*;
import android.util.Base64;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.security.*;
import java.security.spec.ECGenParameterSpec;
import java.util.*;
import org.json.*;

/** The phone initiates every step. No push receiver, job queue or replayable server command. */
final class MobileTask {
    private static final String ALIAS="marui.mobile.installation.v1";
    final Context context;
    final Gateway api;
    final String sid,scope;
    private final JSONObject job;

    MobileTask(Context context, Gateway api, String scope, String sid, JSONObject job) {
        this.context=context.getApplicationContext();
        this.api=api;
        this.scope=scope;
        this.sid=sid;
        this.job=job;
    }

    private static synchronized JSONObject sign(JSONObject data) throws Exception {
        KeyStore ks=KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (!ks.containsAlias(ALIAS)) {
            KeyPairGenerator gen=KeyPairGenerator.getInstance("EC","AndroidKeyStore");
            gen.initialize(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_SIGN)
                    .setAlgorithmParameterSpec(new ECGenParameterSpec("secp256r1"))
                    .setDigests(KeyProperties.DIGEST_SHA256).build());
            gen.generateKeyPair();
        }
        String raw=data.toString();
        Signature signature=Signature.getInstance("SHA256withECDSA");
        signature.initSign((PrivateKey)ks.getKey(ALIAS,null));
        signature.update(raw.getBytes(StandardCharsets.UTF_8));
        return obj("payload",raw,"signature",Base64.encodeToString(signature.sign(),Base64.NO_WRAP),
                "public",Base64.encodeToString(ks.getCertificate(ALIAS).getPublicKey().getEncoded(),Base64.NO_WRAP));
    }

    static void prove(javax.net.ssl.HttpsURLConnection connection, String method) throws IOException {
        String path=connection.getURL().getPath();
        if (!path.startsWith(Gateway.S) || path.endsWith("/mobile")) return;
        try {
            KeyStore ks=KeyStore.getInstance("AndroidKeyStore");
            ks.load(null);
            boolean chat = method.equals("POST") && path.endsWith("/chat");
            if (chat || path.startsWith(Gateway.A+"/tools/") || ks.containsAlias(ALIAS)) {
                JSONObject proof=sign(obj("native_chat",chat ? 1 : 0,"mobile_schedule",chat ? 3 : 0,"phone_edits",chat,"path",android.net.Uri.decode(path),"method",method,
                        "time",System.currentTimeMillis()/1000,"nonce",UUID.randomUUID().toString()));
                connection.setRequestProperty("X-Marui-Proof",proof.toString());
            }
        } catch (KeyStoreException ignored) {
            // No Android Keystore on host-side test clients. Private reads still fail closed.
        } catch (Exception e) {
            throw new IOException("기기 인증을 확인하세요.");
        }
    }

    void current() throws Exception {
        GatewayKeyStore.Login login=new GatewayKeyStore(context).read();
        if (login==null || !login.origin.equals(api.origin) || !login.scope().equals(scope)) throw new IOException("로그인한 키가 변경됐습니다.");
    }

    JSONObject request(String action,JSONArray results) throws Exception {
        current();
        JSONObject body=obj("session",sid,"goal",str(job,"goal"),"skill",str(job,"skill"),
                "time",System.currentTimeMillis()/1000,"nonce",UUID.randomUUID().toString(),"action",action,
                "revision",str(job,"revision"),"due",job.optLong("due",System.currentTimeMillis())/1000);
        if(job.optBoolean("manual") && job.has("id")) set(body,"schedule_id",job.getString("id"));
        if(job.has("days")) set(body,"days",job.getInt("days"));
        if(job.has("refs")) set(body,"refs",job.getJSONArray("refs"));
        set(body,"ticket",str(job,"ticket"));
        set(body,"kind",str(job,"kind"));
        set(body,"scheduled",job.has("kind") && !job.optBoolean("manual"));
        set(body,"manual",job.optBoolean("manual"));
        if(job.has("kind") && !job.optBoolean("manual")) {
            JSONObject descriptor=obj();
            for(String k:new String[]{"id","clock","missed","multiple","hours","notify"}) set(descriptor,k,job.get(k));
            if(job.optBoolean("automate"))set(descriptor,"automate",true);
            if(job.has("rule"))set(descriptor,"rule",job.getJSONObject("rule"));
            if(job.has("date"))set(descriptor,"date",job.getString("date"));
            set(body,"schedule",descriptor);
            set(body,"release_completed",true);
            if ("bind".equals(action) && job.has("call")) {
                set(body,"turn",job.getString("turn"));
                set(body,"call",job.getString("call"));
                if(job.optBoolean("edit"))set(body,"edit",true);
            }
        }

        if (results!=null) set(body,"results",results);
        JSONObject response=api.post(Gateway.S+"/"+sid+"/mobile",sign(body));
        current();
        return response;
    }

    void respond(String turn,String call,JSONObject result,boolean check) throws Exception {
        current();
        JSONObject data=obj("session",sid,"turn",turn,"call",call,"result",result,
                "goal","chat","action",check?"chat_check":"chat_result",
                "time",System.currentTimeMillis()/1000,"nonce",UUID.randomUUID().toString());
        if (data.toString().getBytes(StandardCharsets.UTF_8).length>145000)
            set(data,"result",obj("error","mobile_too_large"));
        api.post(Gateway.S+"/"+sid+"/mobile",sign(data));
    }

    static String kind(String op) {
        if (op.startsWith("sms_")) return "sms";
        if (op.startsWith("notification_")) return "notification";
        throw new IllegalArgumentException();
    }

    JSONObject run(boolean scheduled) throws Exception {
        if (!job.has("due")) set(job,"due",System.currentTimeMillis());

        JSONObject plan=request("plan",null);
        set(job,"ticket",str(plan,"ticket"));
        set(job,"revision",str(plan,"revision"));
        JSONObject collected=collect(plan,scheduled);
        if (collected.has("delete")) return collected;
        return review(plan,arr(collected,"results"),arr(collected,"refs"));
    }

    JSONObject collect(JSONObject plan,boolean scheduled) throws Exception {
        JSONArray results=new JSONArray(),refs=new JSONArray();
        MobileStore store=MobileStore.open(context);
        for (JSONObject call:rows(plan,"calls")) {
            current();
            String op=str(call,"name");
            JSONObject filter=child(call,"arguments");
            if (op.startsWith("sms_") && filter.has("source"))
                set(filter,"source",MobilePolicy.phone(str(filter,"source")));
            if (op.endsWith("_delete")) {
                if (scheduled || arr(plan,"calls").length()!=1)
                    throw new IOException("삭제 범위를 직접 확인해야 합니다.");
                if (!store.get("grant:"+scope).optBoolean(kind(op)+"Delete")) throw new SecurityException();
                JSONArray candidates=store.read(scope,kind(op),filter);
                return obj("delete",kind(op),"items",candidates);
            }
            boolean summary=op.equals("mobile_summary");
            String[] types=summary?new String[]{"sms","notification"}:new String[]{kind(op)};
            for (String type:types) {
                if (scheduled && !str(job,"kind").equals("both") && !str(job,"kind").equals(type)) continue;
                if (summary && !store.get("grant:"+scope).optBoolean(type+"Read")) continue;
                if (scheduled) {
                    set(filter,"from",Math.max(job.getLong("from"),filter.optLong("from")));
                    set(filter,"to",Math.min(job.getLong("due"),filter.optLong("to",Long.MAX_VALUE)));
                }
                JSONArray data=store.read(scope,type,filter);
                JSONObject counts=obj();
                for (JSONObject record:rows(data)) {
                    String source=str(record,"source");
                    set(counts,source,counts.optInt(source)+1);
                    if (!summary) refs.put(obj("id",str(record,"id"),"kind",type));
                    record.remove("id");
                }
                results.put(obj("name",op,"kind",type,"rows",summary?counts:data,
                        "possibly_more",data.length()==filter.optInt("limit",30)));
            }
        }
        return obj("results",results,"refs",refs);
    }

    private JSONObject review(JSONObject plan,JSONArray results,JSONArray refs) throws Exception {
        boolean preview=plan.optBoolean("preview"),failed=false;
        String answer=str(plan,"message");
        if (results.length()==0) {
            if(answer.isEmpty()) answer="조회 가능한 범위를 확인하세요.";
        } else if (preview) {
            answer="이 기기에서 확인할 수 있는 기록 "+refs.length()+"건";
        } else {
            if (results.toString().getBytes(StandardCharsets.UTF_8).length>120000)
                throw new IOException("기간이나 대상을 좁혀 주세요.");
            set(job,"refs",refs);
            JSONObject reviewed=request("review",results);
            answer=str(reviewed,"answer");
            failed=reviewed.optBoolean("failed");
            for(JSONObject batch:rows(results)) if (batch.optBoolean("possibly_more")) {
                answer+="\n일부 기록만 검토했을 수 있습니다. 기간이나 대상을 좁혀 확인하세요.";
                break;
            }
            for (JSONObject set:rows(results)) for (JSONObject record:rows(set,"rows")) {
                String body=str(record,"body").trim();
                if (!body.isEmpty() && answer.contains(body)) answer="원문은 이 기기에서만 확인할 수 있습니다.";
            }
        }
        return obj("answer",answer,"refs",refs,"at",System.currentTimeMillis(),"failed",failed);
    }
}
