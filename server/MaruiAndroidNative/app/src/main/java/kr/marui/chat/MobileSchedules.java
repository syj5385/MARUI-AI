package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MobilePolicy.*;
import static kr.marui.chat.MobileSettings.*;
import android.content.Context;
import android.widget.*;
import androidx.work.*;
import java.io.IOException;
import java.time.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.json.*;

/** Only the device dispatches these tool occurrences. WorkManager input never contains a goal or a record. */
final class MobileSchedules {
    static final List<String> MISSED=Arrays.asList("건너뛰기","가능할 때 실행","지정 시간 이내");
    static final List<String> MULTIPLE=Arrays.asList("시각순 개별 실행","최신만 실행","기간 통합 실행");
    final MobileChat mobile;
    final MainActivity a;
    final String storage;

    MobileSchedules(Chat c) {
        mobile=new MobileChat(c);
        a=c.a;
        storage="schedule:"+mobile.scope;
    }

    static long first(String clock,long now) {
        ZonedDateTime current=Instant.ofEpochMilli(now).atZone(KST);
        ZonedDateTime target=current.with(LocalTime.parse(clock));
        return (target.isAfter(current)?target:target.plusDays(1)).toInstant().toEpochMilli();
    }

    static long[] range(JSONObject job,long now) {
        long first=job.optLong("next");
        if (first<=0 || first>now) return null;
        long latest=first+(now-first)/DAY*DAY;
        long window=switch(job.optInt("missed")) {
            case 1 -> Long.MAX_VALUE;
            case 2 -> job.optLong("hours",6)*3600000L;
            default -> 60000L;
        };
        if (now-latest>window) return new long[]{0,0,latest+DAY};
        long valid=latest-Math.min((latest-first)/DAY,(window-(now-latest))/DAY)*DAY;
        int mode=job.optInt("multiple");
        long start=mode==1 ? latest:valid;
        long end=mode==0 ? valid:latest;
        return new long[]{start-DAY,end,end+DAY};
    }

    static void wake(Context c,long next) {
        WorkManager.getInstance(c).enqueue(new OneTimeWorkRequest.Builder(MobileWorker.class)
                .setInitialDelay(Math.max(0,next-System.currentTimeMillis()),TimeUnit.MILLISECONDS).build());
    }

    void list() {
        if (!mobile.eligible()) return;
        Page p=new Page(a,"스마트폰 도구 예약");
        p.load(()->MobileStore.open(a).get(storage),jobs->{
            p.text("이 기기에서 매일 최근 24시간의 기록을 검토합니다. 절전 상태에서는 지연될 수 있습니다.");
            for (Iterator<String> it=jobs.keys();it.hasNext();) {
                String id=it.next();
                JSONObject j=child(jobs,id);
                p.row(str(j,"clock")+" · "+str(j,"title"),j.optBoolean("paused")?"일시정지":str(j,"state","대기"),
                        ()->edit(p,id,j));
            }
            p.action("예약 추가",()->edit(p,UUID.randomUUID().toString(),obj()));
        });
    }

    void edit(Page parent,String id,JSONObject saved) {
        Page p=new Page(a,"도구 예약 · 이 기기");
        EditText title=p.input("예약 이름",str(saved,"title"),80);
        EditText clock=p.input("매일 실행할 시각 · 한국 시간",str(saved,"clock","23:00"),5);
        int[] choices={str(saved,"kind").equals("both")?2:str(saved,"kind").equals("sms")?1:0,saved.optInt("missed",2),saved.optInt("multiple",1)};
        p.select("조회 도구",Arrays.asList("앱 알림","문자","앱 알림과 문자"),choices[0],i->choices[0]=i);
        String[] goal={str(saved,"goal")};
        TextView preview=p.text(Markdown.display(goal[0]));
        p.row("AI 검토 목표 편집",()->Page.edit(a,"AI 검토 목표",goal[0],1600,(editor,text)->{
            goal[0]=text.trim();
            editor.close();
            preview.setText(Markdown.display(goal[0]));
        }));
        EditText skill=p.input("연결할 스킬 ID · 선택",str(saved,"skill"),120);
        p.select("놓친 예약 처리",MISSED,choices[1],i->choices[1]=i);
        EditText hours=p.input("지연 허용 시간",str(saved,"hours","6"),4);
        p.select("여러 회차 누락",MULTIPLE,choices[2],i->choices[2]=i);
        Switch notify=p.toggle("결과 알림",saved.optBoolean("notify",true),null);
        if(saved.has("next")) {
            p.text("최근 상태 · "+str(saved,"state","대기"));
            if(saved.has("result")) p.row("최근 실행 결과",()->mobile.display(child(saved,"result")));
            if(!saved.optBoolean("paused")) p.row("지금 실행",()->{
                JSONObject once=obj("goal",str(saved,"goal"),"skill",str(saved,"skill"),
                        "from",System.currentTimeMillis()-DAY,"due",System.currentTimeMillis(),
                        "kind",str(saved,"kind"),"revision",str(saved,"revision"),"manual",true);
                MobileTask task=new MobileTask(a,a.api,mobile.scope,str(saved,"session"),once);
                p.save(()->task.run(true),mobile::display);
            });
            if(!saved.optBoolean("paused")) p.row("일시정지",()->{
                set(saved,"paused",true);
                persist(parent,p,id,saved,false);
            });
            p.row("예약 삭제",()->Page.confirm(a,"이 기기에서 예약을 삭제할까요?","삭제",
                    ()->persist(parent,p,id,null,false)));
        }
        p.action("취소",p::close);
        p.action(saved.optBoolean("paused")?"확인 후 재개":"저장",()->{
            long next;
            try {next=first(value(clock),System.currentTimeMillis());}
            catch(DateTimeException invalid){a.notice("시각을 HH:mm 형식으로 입력하세요.");return;}
            if(value(title).isEmpty() || goal[0].isEmpty() || !value(hours).matches("[1-9][0-9]{0,3}")) {
                a.notice("이름, 검토 목표와 허용 시간을 확인하세요.");return;
            }
            JSONObject j=obj("id",id,"title",value(title),"clock",value(clock),"kind",new String[]{"notification","sms","both"}[choices[0]],
                    "goal",goal[0],"session",str(saved,"session",mobile.sid),"skill",value(skill),
                    "missed",choices[1],"multiple",choices[2],"hours",Integer.parseInt(value(hours)),
                    "notify",notify.isChecked(),"next",next);
            persist(parent,p,id,j,true);
        });
    }

    void persist(Page parent,Page p,String id,JSONObject job,boolean bind) {
        p.save(()->{
            MobileStore db=MobileStore.open(a);
            if(!bind) {
                JSONObject old=child(db.get(storage),id);
                if(old.has("id")) new MobileTask(a,a.api,mobile.scope,str(old,"session"),old).request("unbind",null);
            }
            if(bind) {
                MobileTask t=new MobileTask(a,a.api,mobile.scope,str(job,"session"),job);
                job.put("revision",t.request("bind",null).getString("revision"));
            }
            synchronized(db) {
                JSONObject jobs=db.get(storage);
                if(job==null) jobs.remove(id); else jobs.put(id,job);
                db.put(storage,jobs);
            }
            if(bind) {
                MobileWorker.schedule(a);
                wake(a,job.getLong("next"));
            }
            return true;
        },ok->{p.close();parent.close();list();});
    }

    static long floor(JSONObject cfg,String kind) {
        if (kind.equals("both")) return Math.max(floor(cfg,"sms"),floor(cfg,"notification"));
        return cutoff(cfg,kind,System.currentTimeMillis());
    }

    static synchronized void tick(Context c,MobileStore db) throws Exception {
        String key=new GatewayKeyStore(c).read();
        if(key==null) return;
        String scope=hash(key), storage="schedule:"+scope;
        JSONObject jobs=db.get(storage);
        for(Iterator<String> it=jobs.keys();it.hasNext();) {
            String id=it.next();
            JSONObject j=child(jobs,id);
            long[] window=range(j,System.currentTimeMillis());
            if(window==null || j.optBoolean("paused")) continue;
            JSONObject run=new JSONObject(j.toString());
            String status="유효 시간 만료";
            JSONObject result=null;
            boolean pause=false,retry=false;
            if(window[1]!=0) {
                String kind=str(j,"kind");
                android.content.SharedPreferences health=c.getSharedPreferences("local_health",0);
                if (health.getBoolean(kind,false) || kind.equals("both")
                        && (health.getBoolean("notification",false) || health.getBoolean("sms",false))) {
                    status="수집 공백 · 확인 필요";
                    pause=true;
                } else if(window[0]<floor(db.get("settings"),kind)) {
                    status="보관 기간 초과 · 확인 필요";
                    pause=true;
                } else {
                    Gateway gateway=new Gateway();
                    try {
                        gateway.login(key);
                        run.put("from",window[0]).put("due",window[1]);
                        MobileTask task=new MobileTask(c,gateway,scope,str(j,"session"),run);
                        result=task.run(true);
                        status="완료";
                    } catch(Gateway.Failure e) {
                        pause=e.status==409 || e.status==403 || e.status==404;
                        status=pause?"지침·도구·권한 확인 필요":"연결 재시도 대기";
                        retry=!pause;
                    } catch(IOException e) {
                        retry=true;
                        status="연결 재시도 대기";
                    } catch(Exception e) {
                        pause=true;
                        status="실행 조건 확인 필요";
                    } finally { gateway.logout(); }
                }
            }
            synchronized(db) {
                JSONObject latest=db.get(storage);
                if(!child(latest,id).toString().equals(j.toString())) continue;
                if(!retry && !pause) j.put("next",window[2]);
                j.put("state",status).put("paused",pause);
                if(result!=null) j.put("result",result);
                latest.put(id,j);
                db.put(storage,latest);
            }
            if(!retry && !pause) wake(c,window[2]);
            if(result!=null && j.optBoolean("notify") && key.equals(new GatewayKeyStore(c).read()))
                Delivery.show(c,Delivery.id(c),"mobile-"+id,str(j,"session"),str(result,"answer"),true);
        }
    }
}
