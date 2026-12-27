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

    static final List<String> TYPES=Arrays.asList("notification","sms","both");
    static final List<String> NAMES=Arrays.asList("앱 알림 조회","문자 조회","앱 알림과 문자 조회");

    static List<String> available(JSONArray tools) {
        List<String> options=new ArrayList<>();
        for (int i=0;i<tools.length();i++) {
            String name=tools.optString(i);
            if (("notification".equals(name) || "sms".equals(name)) && !options.contains(name))
                options.add(name);
        }
        if (options.size()==2) options.add("both");
        return options;
    }

    static String label(String kind) {
        int i=TYPES.indexOf(kind);
        return i<0 ? "스마트폰" : NAMES.get(i);
    }

    static JSONObject card(JSONObject job) {
        return obj("session_id",str(job,"session"), "schedule_id",str(job,"id"),
                "title",str(job,"title"),"tool_name","스마트폰 · "+label(str(job,"kind")),
                "kind","tool","notify",job.optBoolean("notify",true),
                "content",str(job,"goal"),"repeat","daily","repeat_label","매일",
                "next_run_at",Instant.ofEpochMilli(job.optLong("next")).toString(),
                "status",job.optBoolean("paused")?"paused":"active");
    }

    static List<JSONObject> localRows(JSONObject jobs,String sid) {
        List<JSONObject> rows=new ArrayList<>();
        for (Iterator<String> it=jobs.keys();it.hasNext();) {
            JSONObject j=child(jobs,it.next());
            if (sid.isEmpty() || sid.equals(str(j,"session"))) rows.add(j);
        }
        return rows;
    }

    List<JSONObject> load(String sid) throws Exception {
        if (!MobileStore.exists(a,mobile.scope)) return new ArrayList<>();
        return localRows(MobileStore.open(a).schedules(mobile.scope),sid);
    }

    void editor(Page p,JSONObject saved,List<String> choices,Runnable done) {
        p.clear();
        p.heading("도구 직접 실행 · 이 스마트폰");
        p.text("매일 한국 시간에 최근 24시간의 기록을 검토합니다. 이 기기에서만 실행하며 절전 중에는 늦어질 수 있습니다.");
        EditText title=p.input("예약 이름",str(saved,"title"),80);
        String[] type={str(saved,"kind")};
        List<String> labels=new ArrayList<>();
        for(String t:choices) labels.add(label(t));
        p.select("실행 도구",labels,choices.indexOf(type[0]),i->type[0]=choices.get(i));
        EditText clock=p.input("매일 실행할 시각 · HH:mm",str(saved,"clock","23:00"),5);
        String[] goal={str(saved,"goal")};
        TextView preview=p.text(Markdown.display(goal[0]));
        p.row("AI 검토 목표 편집",()->Page.edit(a,"AI 검토 목표",goal[0],1600,(editor,text)->{
            goal[0]=text.trim();
            editor.close();
            preview.setText(Markdown.display(goal[0]));
        }));
        EditText skill=p.input("연결할 스킬 ID · 선택",str(saved,"skill"),120);
        int[] missed={saved.optInt("missed",2)}, multiple={saved.optInt("multiple",1)};
        p.select("놓친 예약 처리",MISSED,missed[0],i->missed[0]=i);
        EditText hours=p.input("지연 허용 시간",str(saved,"hours","6"),4);
        p.select("여러 회차 누락",MULTIPLE,multiple[0],i->multiple[0]=i);
        Switch notify=p.toggle("결과 알림",saved.optBoolean("notify",true),null);
        boolean paused=saved.optBoolean("paused");
        if (paused) p.text("저장하면 현재 연결된 스킬과 도구를 다시 확인하고 예약을 재개합니다.");
        p.action("취소",p::close);
        p.action(paused?"확인 후 재개":"저장",()->{
            long next;
            try {next=first(value(clock),System.currentTimeMillis());}
            catch(DateTimeException invalid){a.notice("시각을 HH:mm 형식으로 입력하세요.");return;}
            if(value(title).isEmpty() || goal[0].isEmpty() || goal[0].length()>1600 ||
                    !value(hours).matches("[1-9][0-9]{0,3}")) {
                a.notice("이름, 검토 목표(최대 1,600자)와 허용 시간을 확인하세요.");return;
            }
            String id=str(saved,"id",UUID.randomUUID().toString());
            JSONObject job=obj("id",id,"title",value(title),"clock",value(clock),"kind",type[0],
                    "goal",goal[0],"session",str(saved,"session"),"skill",value(skill),
                    "missed",missed[0],"multiple",multiple[0],"hours",Integer.parseInt(value(hours)),
                    "notify",notify.isChecked(),"next",next);
            p.save(()->persist(id,job,true),ok->{p.close();done.run();});
        });
    }

    void edit(JSONObject job,Runnable done) {
        Page p=new Page(a,"예약 수정");
        String sid=str(job,"session");
        p.load(()->mobile.a.api.get(Gateway.A+"/tools/"+sid),result->{
            List<String> kinds=available(arr(result,"device_tools"));
            if (!kinds.contains(str(job,"kind"))) {
                p.text("현재 대화의 스마트폰 도구 권한을 확인하세요.");
                return;
            }
            editor(p,job,kinds,done);
        });
    }

    void action(JSONObject job,String verb,Runnable done) {
        if ("resume".equals(verb) || "edit".equals(verb)) {
            edit(job,done);
            return;
        }
        String id=str(job,"id");
        if ("run".equals(verb) && job.optBoolean("paused")) {
            a.notice("예약을 재개한 뒤 실행하세요.");
            return;
        }
        String label=Automation.actionLabel(verb);
        Page.confirm(a,str(job,"title")+" · "+label+"할까요?",label,()->{
            Page progress=new Page(a,label);
            progress.text("이 스마트폰에서 처리 중…");
            progress.save(()->{
                if ("run".equals(verb)) {
                    long now=System.currentTimeMillis();
                    JSONObject once=obj("goal",str(job,"goal"),"skill",str(job,"skill"),
                            "from",now-DAY,"due",now,"kind",str(job,"kind"),
                            "revision",str(job,"revision"),"manual",true);
                    MobileTask task=new MobileTask(a,a.api,mobile.scope,str(job,"session"),once);
                    MobileStore db=MobileStore.open(a);
                    JSONObject result;
                    try {
                        result=task.run(true);
                    } catch(Exception e) {
                        db.recordRun(mobile.scope,job,obj("answer","수동 실행 실패 · 권한과 연결을 확인하세요."),true);
                        throw e;
                    }
                    db.recordRun(mobile.scope,job,result,false);
                    return result;
                }
                if ("delete".equals(verb)) persist(id,null,false);
                else persist(id,new JSONObject(job.toString()).put("paused",true),false);
                return obj();
            },result->{
                progress.close();
                done.run();
                if ("run".equals(verb)) mobile.display(result);
            });
        });
    }

    boolean persist(String id,JSONObject job,boolean bind) throws Exception {
        MobileStore db=MobileStore.open(a);
        if(!bind) {
            JSONObject old=child(db.schedules(mobile.scope),id);
            if(old.has("id")) new MobileTask(a,a.api,mobile.scope,str(old,"session"),old).request("unbind",null);
        } else {
            MobileTask t=new MobileTask(a,a.api,mobile.scope,str(job,"session"),job);
            job.put("revision",t.request("bind",null).getString("revision"));
        }
        synchronized(db) {
            JSONObject jobs=db.schedules(mobile.scope);
            if(job==null) jobs.remove(id); else jobs.put(id,job);
            db.put(storage,jobs);
        }
        if(bind) {
            MobileWorker.schedule(a);
            wake(a,job.getLong("next"));
        }
        return true;
    }

    static long floor(JSONObject cfg,String kind) {
        if (kind.equals("both")) return Math.max(floor(cfg,"sms"),floor(cfg,"notification"));
        return cutoff(cfg,kind,System.currentTimeMillis());
    }

    static synchronized void tick(Context c,MobileStore db) throws Exception {
        String key=new GatewayKeyStore(c).read();
        if(key==null) return;
        String scope=hash(key), storage="schedule:"+scope;
        JSONObject jobs=db.schedules(scope);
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
            long seq=0;
            synchronized(db) {
                JSONObject latest=db.get(storage);
                if(!child(latest,id).toString().equals(j.toString())) continue;
                if(!retry && !pause) j.put("next",window[2]);
                j.put("state",status).put("paused",pause);

                latest.put(id,j);
                JSONObject entry = result;
                if (!retry && entry == null) entry = obj("answer",status);
                db.finishRun(scope, latest, j, entry, result == null);
                if (result != null) seq = db.latestRun(scope, id);
            }
            if(!retry && !pause) wake(c,window[2]);
            if(result!=null && j.optBoolean("notify") && key.equals(new GatewayKeyStore(c).read()))
                Delivery.show(c,Delivery.id(c),"mobile-"+id+":"+seq,str(j,"session"),str(result,"answer"),true);
        }
    }
}
