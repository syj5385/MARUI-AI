package kr.marui.chat;

import static kr.marui.chat.Json.*;
import android.widget.*;
import java.util.*;
import org.json.*;

final class MobileChat {
    final Chat chat;
    final MainActivity a;
    final String sid,scope;
    MobileChat(Chat c) {
        chat=c; a=c.a; sid=c.sid(); scope=a.mobileScope;
    }

    boolean eligible() {
        if (!chat.current.isNull("shared")) {
            a.notice("공유 대화에서는 스마트폰 알림과 문자 기록을 조회하거나 삭제할 수 없어요.");
            return false;
        }
        if (sid.isEmpty()) {
            a.notice("일반 대화에서 스마트폰 기록을 요청하세요.");
            return false;
        }
        return true;
    }

    private String localKey(String turn) { return "mobile-turn:"+scope+":"+sid+":"+turn; }

    void openRecords(String turn) {
        a.run(()->MobileStore.open(a).get(localKey(turn)),this::display);
    }

    void tool(RunWatcher watcher, JSONObject call) {
        if (!eligible() || !watcher.live() || !watcher.path.startsWith(chat.path()+"/turns/")) return;
        MobileTask task=new MobileTask(a,a.api,scope,sid,obj());
        String token=str(call,"call");
        String turn=watcher.id;
        if ("mobile_schedule".equals(str(call,"name"))) {
            MobileSchedules schedules=new MobileSchedules(chat);
            if(call.has("operation")) PhoneEdits.handle(schedules,watcher,task,call);
            else schedules.confirmFromChat(watcher,task,call);
            return;
        }
        a.run(()->{
            task.current();
            JSONObject collected=task.collect(obj("calls",new JSONArray().put(call)),false);
            if (collected.has("delete")) return collected;
            JSONArray refs=arr(collected,"refs");
            JSONArray batches=arr(collected,"results");
            if (batches.length()==0) throw new SecurityException();
            JSONObject result=obj("count",refs.length());
            if (str(call,"name").equals("mobile_summary")) {
                int count=0;
                JSONObject sources=obj();
                for (JSONObject batch:rows(batches)) {
                    JSONObject counts=child(batch,"rows");
                    for (Iterator<String> it=counts.keys();it.hasNext();) count+=counts.getInt(it.next());
                    set(sources,str(batch,"kind"),counts);
                }
                set(result,"sources",sources);
                set(result,"count",count);
            } else if (call.optBoolean("analyze")) {
                set(result,"rows",arr(batches.getJSONObject(0),"rows"));
            }
            for (JSONObject batch:rows(batches))
                if(batch.optBoolean("possibly_more")) set(result,"more",true);
            if (refs.length()>0) {
                MobileStore store=MobileStore.open(a);
                synchronized(store) {
                    String k=localKey(turn);
                    JSONArray all=arr(store.get(k),"refs");
                    for(JSONObject ref:rows(refs)) all.put(ref);
                    store.put(k,obj("refs",all,"answer","이 기기의 수집 기록 "+all.length()+"건"));
                }
            }
            return obj("response",result,"hasRefs",refs.length()>0);
        },result->{
            if (!watcher.live() || !scope.equals(a.mobileScope)) return;
            if (result.optBoolean("hasRefs")) a.account.edit().putBoolean("mobile:"+turn,true).apply();
            if (result.has("delete")) {
                confirmToolDelete(watcher,task,token,result);
            } else respond(task,turn,token,child(result,"response"));
        },e->respond(task,turn,token,obj("error",e instanceof SecurityException?
                "mobile_permission_denied":"mobile_unconfirmed")));
    }

    void respond(MobileTask task,String turn,String token,JSONObject response) {
        a.run(()->{task.respond(turn,token,response,false);return true;},ok->{},
                e->a.notice("기기 작업 결과를 전달하지 못했습니다. 실행 상태를 확인하세요."));
    }

    private void confirmToolDelete(RunWatcher watcher,MobileTask task,String token,JSONObject result) {
        String turn=watcher.id, kind=str(result,"delete");
        List<JSONObject> items=rows(result,"items");
        if (items.isEmpty()) {respond(task,turn,token,obj("count",0));return;}
        Page p=new Page(a,"수집 기록 삭제",Page.Size.SHEET);
        MobileUi ui=new MobileUi(p);
        ui.note("","선택된 복사본은 이 기기의 모든 키에서 삭제됩니다. 원래 문자와 알림은 유지됩니다.");
        Set<String> ids=new HashSet<>();
        for (JSONObject row:items) {
            ids.add(str(row,"id"));
            ui.note(str(row,"source"),str(row,"body"));
        }
        boolean[] decided={false};
        p.dialog.setOnCancelListener(dialog->{
            if (!decided[0]) respond(task,turn,token,obj("error","mobile_cancelled"));
        });
        ui.action("취소","btn-outline",p.dialog::cancel);
        ui.action(ids.size()+"건 삭제","danger-btn",()->{
            if (!watcher.live() || !scope.equals(a.mobileScope)) {p.close();return;}
            decided[0]=true;
            p.close();
            a.run(()->{
                task.respond(turn,token,obj(),true);
                task.current();
                if (watcher.stopped) throw new SecurityException();
                return MobileStore.open(a).remove(kind,ids,null,scope);
            },n->respond(task,turn,token,obj("count",n)),
            e->respond(task,turn,token,obj("error","mobile_unconfirmed")));
        });
    }

    void show() {
        if (!eligible()) return;
        Page p=new Page(a,"스마트폰 데이터 · 기기 전용");
        MobileUi u=new MobileUi(p);
        u.note("📱 기기 전용 대화 전환 안내","처음 조회하면 이전 대화를 포함해 이 대화 전체가 이 기기 전용으로 전환됩니다. 허용한 기록은 선택한 모델에 전달될 수 있습니다.");
        LinearLayout questions=u.group("");
        EditText goal=u.field(questions,"질문","수집된 알림과 문자를 바탕으로 궁금한 내용을 물어보세요…","",4000);
        goal.setSingleLine(false);
        goal.setMinLines(4);
        goal.setGravity(android.view.Gravity.TOP);
        questions.setPadding(u.t.dp(4),0,u.t.dp(4),u.t.dp(12));
        u.chips(questions,Arrays.asList("💳 이번 주 결제 요약","📦 택배 알림 정리"),
                value->goal.setText(value.contains("결제")?"이번 주 결제 문자를 요약해 줘":"오늘 온 택배 알림을 정리해 줘"));
        LinearLayout skills=u.group("");
        EditText skill=u.field(skills,"연결할 스킬 ID · 선택","스킬 ID","",120);
        skills.setPadding(u.t.dp(4),0,u.t.dp(4),u.t.dp(12));
        LinearLayout suggestions=u.box(skills,false,0);
        u.chips(suggestions,Collections.singletonList("설치한 스킬 보기"),ignored->{
            Gateway api=a.api;
            p.save(()->api.get(Tools.SK),data->{
                List<String> ids=new ArrayList<>();
                for(JSONObject item:rows(data,"skills"))
                    if(!str(item,"id").isEmpty())ids.add(str(item,"id"));
                if(ids.isEmpty()){a.notice("설치한 스킬이 없습니다.");return;}
                suggestions.removeAllViews();
                u.chips(suggestions,ids,skill::setText);
            });
        });
        p.cardRow(u.group(""),"이 기기의 최근 결과","최근 조회된 기기 전용 분석 내역","",false,this::history);
        u.action("닫기","btn-outline",p::close);
        u.action("질문하기","primary",()->{
            String question=MobileSettings.value(goal);
            if (question.isEmpty()) return;
            MobileTask task=new MobileTask(a,a.api,scope,sid,obj("goal",question,"skill",MobileSettings.value(skill)));
            p.save(()->task.run(false),result->{
                if (result.has("delete")) confirmDelete(task,result);
                else {
                    display(result);
                    a.run(()->{MobileStore.open(a).put("last:"+scope+":"+sid,result);return true;},ok->{});
                }
            });
        });
    }

    void confirmDelete(MobileTask task,JSONObject result) {
        Page p=new Page(a,"수집 기록 삭제",Page.Size.SHEET);
        MobileUi ui=new MobileUi(p);
        ui.note("","선택된 복사본은 이 기기의 모든 키에서 삭제됩니다. 원래 문자와 알림은 유지됩니다.");
        String kind=str(result,"delete");
        Set<String> ids=new HashSet<>();
        for (JSONObject r:rows(result,"items")) {
            ids.add(str(r,"id"));
            ui.note(str(r,"source"),str(r,"body"));
        }
        if (ids.isEmpty()) p.text("삭제할 기록이 없습니다.");
        ui.action("취소","btn-outline",p::close);
        if(!ids.isEmpty()) ui.action(ids.size()+"건 삭제","danger-btn",()->p.save(()->{
            task.current();
            task.request("bind",null);
            return MobileStore.open(a).remove(kind,ids,null,scope);
        },count->{p.close();a.notice(count+"건 삭제");}));
    }

    void history() {
        Page p=new Page(a,"기기 전용 실행 내역");
        Gateway api=a.api;
        MobileTask task=new MobileTask(a,api,scope,sid,obj("goal","history"));
        p.load(()->task.request("history",null),data->{
            MobileUi ui=new MobileUi(p);
            LinearLayout list=ui.group("기록 관리");
            p.cardRow(list,"서버 기록 자동 삭제",data.optInt("days")==0?"사용 안 함":data.optInt("days")+"일 미접속 시","",false,()->{
                Page q=new Page(a,"서버 기록 자동 삭제",Page.Size.SHEET);
                MobileUi editUi=new MobileUi(q);
                editUi.note("","이 기기의 스마트폰 데이터 작업에 적용합니다. 앱을 삭제하지 않아도 장기간 사용하지 않으면 서버 기록이 삭제됩니다.");
                EditText days=q.input("미접속 일수 · 0은 사용 안 함",String.valueOf(data.optInt("days")),6);
                q.select("빠른 선택",Arrays.asList("직접 입력","30일","60일","90일","180일","사용 안 함"),0,
                        i->{if(i!=0) days.setText(String.valueOf(new int[]{0,30,60,90,180,0}[i]));});
                editUi.save(()->{
                    String n=MobileSettings.value(days);
                    if(!n.matches("[0-9]{1,6}")){a.notice("일수를 확인하세요.");return;}
                    MobileTask edit=new MobileTask(a,api,scope,sid,obj("goal","settings","days",Integer.parseInt(n)));
                    q.save(()->edit.request("retention",null),ok->{q.close();p.close();history();});
                });
            });
            p.cardRow(list,"단말에 저장된 최근 결과",()->a.run(()->MobileStore.open(a).get("last:"+scope+":"+sid),this::display));
            LinearLayout results=ui.group("최근 결과");
            for(JSONObject r:rows(data,"items")) p.cardRow(results,android.text.format.DateFormat.format("yyyy-MM-dd HH:mm",r.optLong("at")).toString(),
                    str(r,"answer"),"",false,()->display(r));
        });
    }

    void display(JSONObject result) {
        render(new Page(a,"기기 전용 결과"),result);
    }

    void render(Page p,JSONObject result) {
        MobileUi u=new MobileUi(p);
        u.note("기기 전용 결과",str(result,"answer","아직 결과가 없습니다."));
        LinearLayout refs=u.group("");
        int index=0;
        for (JSONObject ref:rows(result,"refs"))
            p.cardRow(refs,(++index)+" · "+("sms".equals(str(ref,"kind"))?"문자":"알림")+" 원문 보기",()->{
                Page detail=new Page(a,"수집 기록");
                detail.load(()->{
                    MobileStore db=MobileStore.open(a);
                    String type=str(ref,"kind");
                    JSONObject f=obj("id",str(ref,"id"));
                    if(db.read(scope,type,f).length()==0) return "보관 기간이 만료되었거나 삭제된 기록입니다.";
                    JSONObject item=db.manage(type,f).optJSONObject(0);
                    return item==null?"기록을 찾을 수 없습니다.":str(item,"source")+"\n"+str(item,"body");
                },detail::text);
            });
    }
}
