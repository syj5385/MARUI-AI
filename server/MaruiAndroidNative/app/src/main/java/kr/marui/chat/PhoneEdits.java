package kr.marui.chat;

import static kr.marui.chat.Json.*;
import java.util.*;
import org.json.*;

/** Device-only proposals. Only the signed bind followed by local persistence counts as a save. */
final class PhoneEdits {
    private static final String FIELDS="id session title goal kind clock notify rule date automate missed multiple hours skill revision";

    static JSONObject inventory(JSONObject jobs,int offset) {
        JSONArray items=new JSONArray();
        boolean more=false;
        for(Iterator<String> keys=jobs.keys();keys.hasNext();) {
            String id=keys.next();
            JSONObject job=child(jobs,id);
            if(!id.equals(str(job,"id")) || job.optBoolean("paused") || job.optLong("next")<=System.currentTimeMillis())continue;
            if(offset>0){offset--;continue;}
            if(items.length()==16){more=true;break;}
            items.put(pick(job,FIELDS));
        }
        return obj("items",items,"more",more);
    }

    static JSONObject change(JSONObject old,JSONObject item) throws JSONException {
        JSONObject before=child(item,"before"),spec=child(item,"schedule");
        if(old.optBoolean("paused") || old.optLong("next")<=System.currentTimeMillis()
                || !str(old,"id").equals(item.getString("id")) || !str(old,"id").equals(spec.getString("id"))
                || !pick(old,FIELDS).toString().equals(pick(before,FIELDS).toString())
                || old.optBoolean("automate")!=spec.optBoolean("automate"))
            throw new IllegalArgumentException();
        JSONObject next=new JSONObject(old.toString());
        next.put("title",item.getString("title")).put("goal",item.getString("goal"));
        next.put("clock",spec.getString("clock")).put("notify",spec.getBoolean("notify"));
        for(String k:new String[]{"rule","date"})next.put(k,spec.opt(k));
        if(!next.has("rule"))next.put("next",MobileSchedules.start(str(next,"date"),str(next,"clock"),System.currentTimeMillis()));
        return next;
    }

    static String summary(JSONObject job) {
        String timing=job.has("rule")?ScheduleTiming.describe(child(job,"rule")):
                (job.has("date")?str(job,"date")+" 한 번":"매일")+" "+str(job,"clock");
        return str(job,"title")+"\n"+timing+" · 한국 시간\n결과 알림 "+(job.optBoolean("notify")?"켜짐":"꺼짐")
                +"\n"+str(job,"goal");
    }

    static Page review(MainActivity a,boolean list,JSONObject preview,List<JSONObject> items) {
        Page p=new Page(a,list?"스마트폰 예약 조회":"스마트폰 예약 수정",Page.Size.SHEET);
        MobileUi ui=new MobileUi(p);
        if(list) {
            p.text("이 기기에서 같은 키로 저장한 활성 예약 "+arr(preview,"items").length()+"건의 이름, 일정, 알림 설정과 AI 검토 목표를 이 대화의 모델에 전달합니다. 이 대화는 기기 전용으로 바뀝니다.");
            if(preview.optBoolean("more"))p.text("다음 목록에 예약이 더 있습니다.");
            for(JSONObject item:rows(preview,"items"))p.text(str(item,"clock")+" · "+str(item,"title"));
        } else {
            for(JSONObject item:items) {
                JSONObject after=child(preview,str(item,"id"));
                p.heading("변경 전");
                p.text(summary(child(item,"before")));
                p.heading("변경 후");
                p.text(summary(after));
                if(after.optBoolean("automate"))p.text(MobileSchedules.AUTOMATION);
            }
        }
        return p;
    }

    static void handle(MobileSchedules schedules,RunWatcher watcher,MobileTask task,JSONObject call) {
        MobileChat mobile=schedules.mobile;
        MainActivity a=schedules.a;
        String turn=watcher.id,token=str(call,"call");
        boolean list="phone_list".equals(str(call,"operation"));
        List<JSONObject> items=rows(child(call,"arguments"),"items");
        a.run(()->{
            task.current();
            JSONObject jobs=MobileStore.open(a).schedules(mobile.scope);
            if(list)return inventory(jobs,child(call,"arguments").optInt("offset"));
            JSONObject previews=obj();
            for(JSONObject item:items) {
                String id=item.getString("id");
                previews.put(id,change(child(jobs,id),item));
            }
            return previews;
        },preview->{
            if(!watcher.live() || !mobile.scope.equals(a.mobileScope) || !mobile.sid.equals(mobile.chat.sid()))return;
            Page p=review(a,list,preview,items);
            MobileUi ui=new MobileUi(p);
            boolean[] decided={false};
            p.dialog.setOnDismissListener(dialog->{
                a.dialogs.remove(p.dialog);
                if(!decided[0] && watcher.live() && mobile.scope.equals(a.mobileScope))
                    mobile.respond(task,turn,token,obj("error","mobile_cancelled"));
            });
            ui.action("취소","btn-outline",p::close);
            ui.action(list?"조회 허용":"변경 저장","primary",()->{
                if(decided[0] || !watcher.live() || !mobile.scope.equals(a.mobileScope)
                        || !mobile.sid.equals(mobile.chat.sid())){p.close();return;}
                decided[0]=true;
                if(list){p.close();mobile.respond(task,turn,token,preview);return;}
                p.lock(true);
                a.run(()->{
                    JSONArray saved=new JSONArray();
                    for(JSONObject item:items) {
                        try {
                            synchronized(MobileSchedules.class) {
                                task.current();
                                String id=item.getString("id");
                                MobileStore db=MobileStore.open(a);
                                JSONObject next=change(child(db.schedules(mobile.scope),id),item);
                                if(!MobileSchedules.canRead(db.get("grant:"+mobile.scope),str(next,"kind")))continue;
                                next.put("edit",true).put("call",token).put("turn",turn);
                                schedules.persist(id,next,true);
                                saved.put(id);
                            }
                        } catch(Exception failed) {
                            // A lost bind response must never replay a possibly committed change.
                            break;
                        }
                    }
                    return obj("saved",saved);
                },result->{
                    p.lock(false);
                    p.close();
                    mobile.chat.transcript.device.refresh();
                    mobile.respond(task,turn,token,result);
                },error->{
                    p.lock(false);
                    p.close();
                    mobile.respond(task,turn,token,obj("error","mobile_unconfirmed"));
                });
            });
        },error->mobile.respond(task,turn,token,obj("error","mobile_unconfirmed")));
    }
}
