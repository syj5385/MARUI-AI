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
        if (sid.isEmpty() || chat.isService()) {
            a.notice("기존 일반 또는 Instant 대화를 열어 주세요.");
            return false;
        }
        return true;
    }

    void show() { show(""); }

    void show(String initial) {
        if (!eligible()) return;
        Page p=new Page(a,"스마트폰 데이터 · 기기 전용");
        p.text("처음 조회하면 이전 대화를 포함해 이 대화 전체가 이 기기 전용으로 전환됩니다. 허용한 기록은 선택한 모델에 전달될 수 있습니다.");
        EditText goal=p.input("질문",initial,4000);
        EditText skill=p.input("연결할 스킬 ID · 선택","",120);
        p.row("이 기기의 최근 결과",this::history);
        p.action("닫기",p::close);
        p.action("질문하기",()->{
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
        Page p=new Page(a,"수집 기록 삭제");
        String kind=str(result,"delete");
        Set<String> ids=new HashSet<>();
        for (JSONObject r:rows(result,"items")) {
            ids.add(str(r,"id"));
            p.text(str(r,"source")+"\n"+str(r,"body"));
        }
        if (ids.isEmpty()) p.text("삭제할 기록이 없습니다.");
        p.action("취소",p::close);
        if(!ids.isEmpty()) p.action(ids.size()+"건 삭제",()->p.save(()->{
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
            p.row("서버 기록 자동 삭제",data.optInt("days")==0?"사용 안 함":data.optInt("days")+"일 미접속 시",()->{
                Page q=new Page(a,"서버 기록 자동 삭제");
                q.text("이 기기의 스마트폰 데이터 작업에 적용합니다. 앱을 삭제하지 않아도 장기간 사용하지 않으면 서버 기록이 삭제됩니다.");
                EditText days=q.input("미접속 일수 · 0은 사용 안 함",String.valueOf(data.optInt("days")),6);
                q.select("빠른 선택",Arrays.asList("직접 입력","30일","60일","90일","180일","사용 안 함"),0,
                        i->{if(i!=0) days.setText(String.valueOf(new int[]{0,30,60,90,180,0}[i]));});
                q.action("저장",()->{
                    String n=MobileSettings.value(days);
                    if(!n.matches("[0-9]{1,6}")){a.notice("일수를 확인하세요.");return;}
                    MobileTask edit=new MobileTask(a,api,scope,sid,obj("goal","settings","days",Integer.parseInt(n)));
                    q.save(()->edit.request("retention",null),ok->{q.close();p.close();history();});
                });
            });
            p.row("단말에 저장된 최근 결과",()->a.run(()->MobileStore.open(a).get("last:"+scope+":"+sid),this::display));
            for(JSONObject r:rows(data,"items")) p.row(android.text.format.DateFormat.format("yyyy-MM-dd HH:mm",r.optLong("at")).toString(),
                    str(r,"answer"),()->display(r));
        });
    }

    void display(JSONObject result) {
        Page p=new Page(a,"기기 전용 결과");
        p.text(str(result,"answer","아직 결과가 없습니다."));
        for (JSONObject ref:rows(result,"refs"))
            p.row("원문 보기",()->{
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
