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

    static long start(String date,String clock,long now) {
        if(date.isEmpty())return first(clock,now);
        long due=LocalDate.parse(date).atTime(LocalTime.parse(clock)).atZone(KST).toInstant().toEpochMilli();
        if(due<=now)throw new DateTimeException("이미 지난 시각입니다.");
        return due;
    }

    static long[] range(JSONObject job,long now) {
        long first=job.optLong("next");
        if (first<=0 || first>now) return null;
        boolean once=job.has("date");
        long latest=once?first:first+(now-first)/DAY*DAY;
        long window=switch(job.optInt("missed")) {
            case 1 -> Long.MAX_VALUE;
            case 2 -> job.optLong("hours",6)*3600000L;
            default -> 60000L;
        };
        if(once)return now-first>window ? new long[]{0,0,0}:new long[]{first-DAY,first,0};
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
        boolean once=job.has("date");
        JSONObject rule=child(job,"rule");
        return obj("session_id",str(job,"session"), "schedule_id",str(job,"id"),
                "title",str(job,"title"),"tool_name","스마트폰 · "+label(str(job,"kind")),
                "kind","tool","notify",job.optBoolean("notify",true),
                "content",(job.optBoolean("automate")?"자동 실행 · ":"")+str(job,"goal"),"repeat",str(rule,"repeat",once?"once":"daily"),
                "repeat_label",job.has("rule")?ScheduleTiming.label(rule):once?"한 번":"매일",
                "remaining",job.opt("remaining"),"until",rule.opt("until"),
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
        p.text("간격 반복은 직전 한 주기, 그 외에는 직전 24시간의 기록을 검토합니다. 대화를 삭제해도 이 기기에서 계속 실행합니다. 절전 중에는 늦어질 수 있습니다.");
        EditText title=p.input("예약 이름",str(saved,"title"),80);
        String[] type={str(saved,"kind")};
        List<String> labels=new ArrayList<>();
        for(String t:choices) labels.add(label(t));
        p.select("실행 도구",labels,choices.indexOf(type[0]),i->type[0]=choices.get(i));
        JSONObject initial=pick(child(saved,"rule"),"at repeat interval_minutes days until limit");
        if(!saved.has("rule")) {
            long next=saved.optLong("next",first(str(saved,"clock","23:00"),System.currentTimeMillis()));
            initial=obj("at",Instant.ofEpochMilli(next).atZone(KST).toLocalDateTime().toString(),
                    "repeat",saved.has("date")?"once":"daily");
        }
        if(saved.has("remaining"))set(initial,"remaining",saved.opt("remaining"));
        ScheduleTiming timing=new ScheduleTiming(p,initial,str(initial,"at"));
        String[] goal={str(saved,"goal")};
        TextView preview=p.text(Markdown.display(goal[0]));
        p.row("AI 검토 목표 편집",()->Page.edit(a,"AI 검토 목표",goal[0],1600,(editor,text)->{
            goal[0]=text.trim();
            editor.close();
            preview.setText(Markdown.display(goal[0]));
        }));
        if(saved.optBoolean("automate"))p.text(AUTOMATION+" 지금 실행은 조회만 합니다.");
        EditText skill=p.input("연결할 스킬 ID · 선택",str(saved,"skill"),120);
        int[] missed={saved.optInt("missed",2)}, multiple={saved.optInt("multiple",1)};
        p.select("놓친 예약 처리",MISSED,missed[0],i->missed[0]=i);
        EditText hours=p.input("지연 허용 시간",str(saved,"hours","6"),4);
        p.select("여러 회차 누락",MULTIPLE,multiple[0],i->multiple[0]=i);
        Switch notify=p.toggle("결과 알림",saved.optBoolean("notify",true),null);
        boolean paused=saved.optBoolean("paused");
        if (paused) p.text("확인 후 재개하면 다음 예약 시각부터 실행합니다. 지난 회차는 건너뜁니다. 한 번 예약은 미래 시각을 지정하세요.");
        p.action("취소",p::close);
        p.action(paused?"확인 후 재개":"저장",()->{
            JSONObject rule;
            try {
                rule=timing.read();
                if("once".equals(str(rule,"repeat")) &&
                        !LocalDateTime.parse(str(rule,"at")).isAfter(LocalDateTime.now(KST)))
                    throw new DateTimeException("지난 시각");
            } catch(RuntimeException invalid) {
                a.notice("첫 실행 시각, 반복 간격, 요일과 종료 조건을 확인하세요.");return;
            }
            if(value(title).isEmpty() || goal[0].isEmpty() || goal[0].length()>1600 ||
                    !value(hours).matches("[1-9][0-9]{0,3}")) {
                a.notice("이름, 검토 목표(최대 1,600자)와 허용 시간을 확인하세요.");return;
            }
            String id=str(saved,"id",UUID.randomUUID().toString());
            JSONObject job=obj("id",id,"title",value(title),"clock",str(rule,"at").substring(11,16),"kind",type[0],
                    "goal",goal[0],"session",str(saved,"session"),"skill",value(skill),
                    "missed",missed[0],"multiple",multiple[0],"hours",Integer.parseInt(value(hours)),
                    "notify",notify.isChecked(),"rule",rule);
            if(saved.optBoolean("automate"))set(job,"automate",true);
            if(saved.has("originTurn"))set(job,"originTurn",str(saved,"originTurn"));
            p.save(()->persist(id,job,true),ok->{p.close();done.run();});
        });
    }

    void edit(JSONObject job,Runnable done) {
        Page p=new Page(a,"예약 수정");
        String sid=str(job,"session");
        MobileTask task=new MobileTask(a,a.api,mobile.scope,sid,job);
        p.load(()->task.request("options",null),result->{
            if (result.optBoolean("reconnect")) {
                reconnect(p,job,done);
                return;
            }
            List<String> kinds=available(arr(result,"device_tools"));
            if (!kinds.contains(str(job,"kind"))) {
                p.text("스마트폰 도구 권한을 확인하세요.");
                return;
            }
            editor(p,job,kinds,done);
        });
    }

    void reconnect(Page p,JSONObject job,Runnable done) {
        p.load(()->a.api.get(Gateway.A+"/overview"),overview->{
            p.text("이 기기에만 예약이 남아 있습니다. 실행 모델을 가져올 일반 대화를 고른 뒤 예약 내용을 확인하세요. 저장하면 다음 시각부터 독립 실행합니다.");
            boolean found=false;
            for(JSONObject row:rows(overview,"sessions")) {
                String status=str(row,"status");
                if (!("active".equals(status) || "idle".equals(status)) || row.optBoolean("detached")) continue;
                String sid=session(row);
                found=true;
                p.row(title(row),()->p.load(()->a.api.get(Gateway.A+"/tools/"+sid),tools->{
                    List<String> kinds=available(arr(tools,"device_tools"));
                    if (!kinds.contains(str(job,"kind"))) {
                        a.notice("일반 대화와 스마트폰 조회 권한을 확인하세요.");
                        return;
                    }
                    editor(p,recovered(job,sid),kinds,done);
                }));
            }
            if (!found) p.text("일반 대화를 하나 연 뒤 예약 관리에서 다시 재개하세요.");
        });
    }

    static JSONObject recovered(JSONObject job,String sid) {
        JSONObject copy=pick(job,"id title clock kind goal skill missed multiple hours notify rule remaining next date automate");
        set(copy,"session",sid);
        set(copy,"paused",true);
        return copy;
    }

    void action(JSONObject job,String verb,Runnable done) {
        if ("resume".equals(verb) || "edit".equals(verb)) {
            edit(job,done);
            return;
        }
        String id=str(job,"id");
        if ("run".equals(verb) && job.optBoolean("automate")) a.notice("지금 실행은 조회만 합니다. 후속 도구는 예약 시각에 실행합니다.");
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
                    JSONObject once=obj("id",id,"goal",str(job,"goal"),"skill",str(job,"skill"),
                            "from",now-child(job,"rule").optLong("interval_minutes",1440)*60000L,"due",now,"kind",str(job,"kind"),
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

    static JSONObject proposal(String sid,String turn,JSONObject call) {
        JSONObject args=child(call,"arguments");
        String kind=str(args,"kind"),clock=str(args,"clock"),id=str(call,"schedule_id");
        if(!TYPES.contains(kind) || !clock.matches("(?:[01][0-9]|2[0-3]):[0-5][0-9]")
                || !id.matches("[a-f0-9-]{36}") || str(args,"goal").trim().isEmpty()
                || str(args,"title").trim().isEmpty()) throw new IllegalArgumentException();
        boolean once="once".equals(str(args,"repeat"));
        JSONObject rule=child(args,"rule");
        if(args.has("rule")) {
            if(!ScheduleTiming.TYPES.contains(str(rule,"repeat")) || args.has("date") ||
                    !str(rule,"at").matches("[0-9]{4}-[0-9]{2}-[0-9]{2}T"+clock+":00[+]09:00"))
                throw new IllegalArgumentException();
        } else if(!once && !"daily".equals(str(args,"repeat")) || once!=args.has("date")
                || once && !str(args,"date").matches("[0-9]{4}-[0-9]{2}-[0-9]{2}"))
            throw new IllegalArgumentException();
        JSONObject proposal=obj("id",id,"turn",turn,"call",str(call,"call"),"session",sid,
                "title",str(args,"title"),"kind",kind,"clock",clock,"goal",str(args,"goal"),
                "notify",args.optBoolean("notify",true),"skill","","missed",2,"hours",6,"multiple",1);
        if(args.optBoolean("automate"))set(proposal,"automate",true);
        if(args.has("rule"))set(proposal,"rule",rule);
        if(once)set(proposal,"date",str(args,"date"));
        return proposal;
    }

    static boolean canRead(JSONObject grant,String kind) {
        return switch(kind) {
            case "sms" -> grant.optBoolean("smsRead");
            case "notification" -> grant.optBoolean("notificationRead");
            case "both" -> grant.optBoolean("smsRead") && grant.optBoolean("notificationRead");
            default -> false;
        };
    }

    static final String AUTOMATION="저장하면 AI가 예약마다 Gateway에서 예약 가능한 모든 도구 중 최대 5회까지 별도 확인 없이 실행합니다. 원문에서 추출한 값이 외부 서비스에 저장되거나 전송될 수 있습니다. 대상과 작업을 확인하세요.";

    void confirmFromChat(RunWatcher watcher,MobileTask task,JSONObject call) {
        String turn=watcher.id,token=str(call,"call");
        JSONObject job;
        try {job=proposal(mobile.sid,turn,call);}
        catch(IllegalArgumentException e) {
            mobile.respond(task,turn,token,obj("error","mobile_invalid_schedule"));
            return;
        }
        Page p=new Page(a,"스마트폰 예약 확인",Page.Size.SHEET);
        MobileUi ui=new MobileUi(p);
        String timing=job.has("date")?str(job,"date")+" 한 번":"매일";
        JSONObject rule=child(job,"rule");
        String detail=job.has("rule")?ScheduleTiming.describe(rule):timing+" "+str(job,"clock");
        ui.note(detail+" · 한국 시간",str(job,"title")+"\n"+label(str(job,"kind"))
                +" · 결과 알림 "+(job.optBoolean("notify")?"켜짐":"꺼짐"));
        if(job.optBoolean("automate"))p.text(AUTOMATION+" 지금 실행은 조회만 합니다.");
        p.heading(job.optBoolean("automate")?"자동화 조건과 작업":"AI 검토 목표");
        p.text(str(job,"goal"));
        ui.note("이 기기에서 실행","예약 시각 직전 "+(rule.has("interval_minutes")?str(rule,"interval_minutes")+"분":"24시간")+"의 허용된 기록을 검토합니다. 선택한 모델에 기록이 전달될 수 있습니다. "
                +"저장하면 이 대화가 기기 전용으로 바뀝니다. 절전 중에는 늦어질 수 있으며 6시간 이내의 최신 회차만 실행합니다.");
        boolean[] decided={false};
        p.dialog.setOnDismissListener(dialog->{
            a.dialogs.remove(p.dialog);
            if(!decided[0] && watcher.live() && mobile.scope.equals(a.mobileScope))
                mobile.respond(task,turn,token,obj("error","mobile_cancelled"));
        });
        ui.action("취소","btn-outline",p::close);
        ui.action("예약 저장","primary",()->{
            if(decided[0] || !watcher.live() || !mobile.scope.equals(a.mobileScope)
                    || !mobile.sid.equals(mobile.chat.sid())) {p.close();return;}
            try {if(!job.has("rule"))set(job,"next",start(str(job,"date"),str(job,"clock"),System.currentTimeMillis()));}
            catch(DateTimeException expired){a.notice("예약 시각이 지났습니다. 다시 요청하세요.");p.close();return;}
            decided[0]=true;
            p.lock(true);
            a.run(()->{
                task.current();
                JSONObject grant=MobileStore.open(a).get("grant:"+mobile.scope);
                if(!canRead(grant,str(job,"kind")))return obj("error","mobile_permission_denied");
                persist(str(job,"id"),job,true);
                return obj("saved",true,"id",str(job,"id"));
            },result->{
                p.lock(false);
                p.close();
                if(result.optBoolean("saved"))mobile.chat.transcript.device.refresh();
                mobile.respond(task,turn,token,result);
            },error->{
                p.lock(false);
                p.close();
                mobile.respond(task,turn,token,obj("error","mobile_unconfirmed"));
            });
        });
    }

    boolean persist(String id,JSONObject job,boolean bind) throws Exception {
        MobileStore db=MobileStore.open(a);
        if(!bind) {
            JSONObject old=child(db.schedules(mobile.scope),id);
            if(old.has("id")) {
                MobileTask task=new MobileTask(a,a.api,mobile.scope,str(old,"session"),old);
                task.request(job==null?"unbind":"pause",null);
            }
        } else {
            MobileTask t=new MobileTask(a,a.api,mobile.scope,str(job,"session"),job);
            JSONObject binding=t.request("bind",null);
            job.put("revision",binding.getString("revision"));
            if(job.has("rule")) {
                job.put("next",binding.getLong("next")*1000L);
                job.put("remaining",binding.has("remaining")?binding.opt("remaining"):child(job,"rule").opt("limit"));
            }
            job.remove("call");
            if(job.optBoolean("edit")) {
                job.remove("edit");
                job.remove("turn");
            } else if(job.has("turn"))job.put("originTurn",job.remove("turn"));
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

    static long[] times(JSONObject slot) throws JSONException {
        return new long[]{slot.getLong("start")*1000L,slot.getLong("due")*1000L,slot.getLong("next")*1000L};
    }

    static String failureMessage(Gateway.Failure error) {
        if ("mobile_revision_changed".equals(error.code)) return "도구 또는 스킬 변경 · 예약 관리에서 확인 후 재개";
        if (error.status==404) return "예약 연결 확인 필요 · 예약 관리에서 재개";
        if (error.status==403 || error.status==409) return "예약 설정·권한 확인 필요 · 예약 관리에서 재개";
        return "연결 재시도 대기";
    }

    static synchronized void tick(Context c,MobileStore db) throws Exception {
        GatewayKeyStore.Login login=new GatewayKeyStore(c).read();
        if(login==null) return;
        String scope=login.scope(), storage="schedule:"+scope;
        JSONObject jobs=db.schedules(scope);
        for(Iterator<String> it=jobs.keys();it.hasNext();) {
            String id=it.next();
            JSONObject j=child(jobs,id);
            long now=System.currentTimeMillis();
            if(j.optBoolean("paused") || j.optLong("next")<=0 || j.optLong("next")>now) continue;
            JSONObject run=new JSONObject(j.toString());
            String status="유효 시간 만료";
            JSONObject result=null,slot=null;
            boolean pause=false,retry=false;
            long[] window=null;
            Gateway gateway=new Gateway(login.origin);
            try {
                gateway.login(login.key);
                MobileTask task=new MobileTask(c,gateway,scope,str(j,"session"),run);
                if(j.has("rule")) {
                    slot=task.request("window",null);
                    window=times(slot);
                } else window=range(j,now);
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
                        run.put("from",window[0]).put("due",window[1]);
                        result=task.run(true);
                        status=result.optBoolean("failed")?"자동화 확인 필요":"완료";
                    }
                }
            } catch(Gateway.Failure e) {
                pause=e.status==409 || e.status==403 || e.status==404;
                status=failureMessage(e);
                retry=!pause;
            } catch(IOException e) {
                retry=true;
                status="연결 재시도 대기";
            } catch(Exception e) {
                pause=true;
                status="실행 조건 확인 필요";
            } finally { gateway.logout(); }
            long seq=0;
            synchronized(db) {
                JSONObject latest=db.get(storage);
                if(!child(latest,id).toString().equals(j.toString())) continue;
                if(!retry && !pause) {
                    j.put("next",window[2]);
                    if(slot!=null && !slot.isNull("remaining")) j.put("remaining",slot.getInt("remaining"));
                }
                j.put("state",status).put("paused",pause);

                if(!retry && !pause && window[2]==0) latest.remove(id);
                else latest.put(id,j);
                JSONObject entry = result;
                if (!retry && entry == null) entry = obj("answer",status);
                db.finishRun(scope, latest, j, entry, result == null || result.optBoolean("failed"));
                if (result != null) seq = db.latestRun(scope, id);
            }
            if(!retry && !pause && window[2]>0) wake(c,window[2]);
            GatewayKeyStore.Login current = new GatewayKeyStore(c).read();
            if(result!=null && j.optBoolean("notify") && current != null && scope.equals(current.scope()))
                Delivery.show(c,Delivery.id(c),"mobile-"+id+":"+seq,null,str(result,"answer"),true);
        }
    }
}
