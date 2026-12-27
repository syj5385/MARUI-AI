package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MobilePolicy.*;
import android.Manifest;
import android.content.*;
import android.content.pm.*;
import android.text.format.DateFormat;
import android.widget.*;
import androidx.core.app.NotificationManagerCompat;
import java.time.*;
import java.util.*;
import org.json.*;

final class MobileSettings {
    static final String[] DIRECTIONS={"receivedSms","sentSms","receivedMms","sentMms"};
    static final String[] TITLES={"수신 SMS","발신 SMS","수신 MMS 텍스트","발신 MMS 텍스트"};
    static final ZoneId KST=ZoneId.of("Asia/Seoul");
    final Chat chat;
    final MainActivity a;
    final String scope;
    MobileSettings(Chat chat) {
        this.chat=chat;
        a=chat.a;
        scope=a.mobileScope;
    }

    void show() {
        Page p=new Page(a,"스마트폰 데이터");
        p.load(() -> {
            MobileStore store=MobileStore.open(a);
            store.expire(System.currentTimeMillis());
            return store;
        }, db -> {
            p.text("수집 기록은 이 기기에 암호화해 보관합니다. 로그아웃해도 수집은 계속됩니다. AI를 사용하면 허용한 데이터가 선택한 외부 모델에 전달될 수 있습니다.");
            SharedPreferences health=a.getSharedPreferences("local_health",0);
            if (health.getBoolean("notification",false) || health.getBoolean("sms",false))
                p.text("최근 수집을 완료하지 못했습니다. 접근 권한과 저장 공간을 확인하세요.");
            LinearLayout box=p.cardList();
            p.cardRow(box,"앱 알림 수집",this::apps);
            p.cardRow(box,"문자 수집",this::messages);
            p.cardRow(box,"수집 데이터 관리",this::records);
            p.cardRow(box,"이 기기에서 AI에 질문",()->new MobileChat(chat).show());
            p.cardRow(box,"민감정보 보호",this::privacy);
            p.cardRow(box,"Gateway 키별 접근 권한",this::grants);
            p.cardRow(box,"저장 공간 관리",this::storage);
        });
    }

    void save(Page p, String key, JSONObject value) {
        save(p, key, value, () -> {});
    }

    void save(Page p, String key, JSONObject value, Runnable after) {
        p.save(() -> {
            MobileStore db=MobileStore.open(a);
            synchronized(db) {
                JSONObject latest=db.get(key);
                for (Iterator<String> it=value.keys();it.hasNext();) {
                    String k=it.next();
                    latest.put(k,value.get(k));
                }
                db.put(key,latest);
                db.expire(System.currentTimeMillis());
            }
            MobileWorker.schedule(a);
            return true;
        }, ok -> { p.close(); after.run(); });
    }

    void stop(Page p, JSONObject patch, String kind, String source) {
        Page q=new Page(a,"수집 중단");
        q.text("기존에 수집한 기록을 어떻게 할까요? 삭제하면 이 기기의 모든 키에서 사라집니다.");
        q.row("보관 기간까지 유지",()->{ q.close(); save(p,"settings",patch); });
        q.row("기존 기록 삭제",()->Page.confirm(a,"수집한 복사본을 모두 삭제할까요?","삭제",()->
                q.save(()->{
                    MobileStore db=MobileStore.open(a);
                    synchronized(db) {
                        JSONObject cfg=db.get("settings");
                        for (Iterator<String> it=patch.keys();it.hasNext();) {
                            String k=it.next();
                            cfg.put(k,patch.get(k));
                        }
                        db.put("settings",cfg);
                        return db.remove(kind,null,source,null);
                    }
                },n->{ q.close(); p.close(); a.notice(n+"건 삭제"); })));
        q.action("취소",q::close);
    }

    void apps() {
        Page p=new Page(a,"앱 알림 수집");
        p.load(()->{
            PackageManager pm=a.getPackageManager();
            Map<String,String> names=new LinkedHashMap<>();
            List<ResolveInfo> items=pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0);
            items.sort(new ResolveInfo.DisplayNameComparator(pm));
            for (ResolveInfo r:items) if (!r.activityInfo.packageName.equals(a.getPackageName()))
                names.put(r.activityInfo.packageName,r.loadLabel(pm).toString());
            return names;
        }, names->{
            boolean enabled=NotificationManagerCompat.getEnabledListenerPackages(a).contains(a.getPackageName());
            p.row("알림 접근 권한",enabled?"허용됨":"설정에서 허용",()->a.startActivity(new Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS)));
            p.row("알림 보관 기간",()->retention("notification"));
            p.text("선택한 앱만 수집합니다. 앱 이름을 눌러 수집을 설정하세요.");
            EditText search=p.input("앱 이름이나 패키지 검색","",150);
            List<android.view.View> displayed=new ArrayList<>();
            for (Map.Entry<String,String> entry:names.entrySet())
                displayed.add(p.row(entry.getValue(),entry.getKey(),()->app(entry.getKey(),entry.getValue())));
            search.addTextChangedListener(new android.text.TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
                public void onTextChanged(CharSequence s,int start,int before,int count) {}
                public void afterTextChanged(android.text.Editable text) {
                    String q=text.toString().trim().toLowerCase(Locale.ROOT);
                    int i=0;
                    for (Map.Entry<String,String> entry:names.entrySet()) {
                        boolean matches=(entry.getValue()+" "+entry.getKey()).toLowerCase(Locale.ROOT).contains(q);
                        displayed.get(i++).setVisibility(matches?android.view.View.VISIBLE:android.view.View.GONE);
                    }
                }
            });
        });
    }

    void app(String id,String name) {
        Page p=new Page(a,name);
        p.load(()->MobileStore.open(a).get("settings"),cfg->{
            JSONObject apps=child(cfg,"apps"),ongoing=child(cfg,"ongoing");
            boolean was=apps.optBoolean(id);
            Switch enabled=p.toggle("알림 수집",was,null);
            Switch live=p.toggle("지속성 알림 포함",ongoing.optBoolean(id),null);
            p.action("저장",()->{
                set(apps,id,enabled.isChecked());
                set(ongoing,id,live.isChecked());
                JSONObject patch=obj("apps",apps,"ongoing",ongoing);
                if (was && !enabled.isChecked()) stop(p,patch,"notification",id);
                else save(p,"settings",patch);
            });
        });
    }

    static String value(EditText input) { return input.getText().toString().trim(); }

    void phoneRules(Page p,JSONObject form,JSONObject saved) {
        Switch all=p.toggle("전체 번호 허용",saved.optBoolean("smsAll"),null);
        EditText allow=p.input("허용 번호 · 쉼표로 구분",str(saved,"smsAllow"),4000);
        EditText exclude=p.input("제외 번호 · 항상 우선",str(saved,"exclude"),4000);
        Switch[] dirs=new Switch[4];
        for (int i=0;i<4;i++) dirs[i]=p.toggle(TITLES[i],saved.optBoolean(DIRECTIONS[i],false),null);
        boolean grant=form.has("notificationRead");
        java.util.function.Consumer<Boolean> submit=importAfterSave->{
            set(form,"smsAll",all.isChecked());
            set(form,"smsAllow",phoneList(value(allow)));
            set(form,"exclude",phoneList(value(exclude)));
            boolean anyDirection=false;
            for (int i=0;i<4;i++) {
                String d=DIRECTIONS[i];
                set(form,d,dirs[i].isChecked());
                anyDirection |= dirs[i].isChecked();
                if (!grant && (!saved.optBoolean(d) || !saved.optBoolean("sms")))
                    set(form,"since"+d,System.currentTimeMillis());
            }
            if (importAfterSave) {
                if (!form.optBoolean("sms")) { a.notice("문자 수집을 먼저 켜세요."); return; }
                if (!anyDirection) { a.notice("수신 SMS 등 가져올 문자 유형을 선택하세요."); return; }
                if (!all.isChecked() && str(form,"smsAllow").isEmpty()) {
                    a.notice("허용 번호를 입력하거나 전체 번호 허용을 선택하세요.");
                    return;
                }
                save(p,"settings",form,this::importMessages);
            } else if (!grant && saved.optBoolean("sms") && !form.optBoolean("sms")) stop(p,form,"sms",null);
            else save(p,grant?"grant:"+scope:"settings",form);
        };
        if (!grant) p.action("저장 후 가져오기",()->submit.accept(true));
        p.action("저장",()->submit.accept(false));
    }

    void messages() {
        Page p=new Page(a,"문자 수집");
        p.load(()->MobileStore.open(a).get("settings"),cfg->{
            boolean ok=a.checkSelfPermission(Manifest.permission.READ_SMS)==PackageManager.PERMISSION_GRANTED;
            p.row("문자 읽기 권한",ok?"허용됨":"설치 방식에 따라 허용되지 않을 수 있습니다",()->{
                if (!ok) a.requestPermissions(new String[]{Manifest.permission.READ_SMS},417);
            });
            p.row("문자 보관 기간",()->retention("sms"));
            p.text("과거 문자는 아래에서 ‘저장 후 가져오기’를 누르세요. 긴 문자는 수신 MMS 텍스트를 켜야 합니다. RCS와 첨부파일은 제외됩니다.");
            JSONObject form=obj("sms",cfg.optBoolean("sms"));
            p.toggle("문자 수집",cfg.optBoolean("sms"),v->set(form,"sms",v));
            phoneRules(p,form,cfg);
        });
    }

    static long date(EditText field,boolean end) {
        if (value(field).isEmpty()) return end ? System.currentTimeMillis()+1 : 0;
        return LocalDate.parse(value(field)).plusDays(end?1:0).atStartOfDay(KST).toInstant().toEpochMilli();
    }

    void importMessages() {
        Page p=new Page(a,"과거 문자 가져오기");
        EditText start=p.input("시작일 · YYYY-MM-DD",LocalDate.now(KST).minusDays(7).toString(),10);
        EditText end=p.input("종료일 · YYYY-MM-DD",LocalDate.now(KST).toString(),10);
        Switch restore=p.toggle("이전에 삭제한 문자 포함",false,null);
        p.action("가져오기",()->{
            long from,to;
            try { from=date(start,false); to=date(end,true); }
            catch (DateTimeException bad) { a.notice("날짜 형식을 확인하세요."); return; }
            if (to<=from) { a.notice("기간을 확인하세요."); return; }
            boolean include=restore.isChecked();
            p.save(()->{
                MobileStore db=MobileStore.open(a);
                JSONObject cfg=db.get("settings");
                if (!cfg.optBoolean("sms")) throw new java.io.IOException("먼저 문자 수집을 켜고 저장하세요.");
                long now=System.currentTimeMillis();
                long first=Math.max(from,cutoff(cfg,"sms",now)+1);
                long last=Math.min(to-1,now);
                if (first>last) return "선택한 기간이 보관 기간을 벗어났습니다. 문자 보관 기간과 날짜를 확인하세요.";
                MobileWorker.Report report=MobileWorker.scan(a,db,first,last,true,include);
                return report.details(cfg);
            },message->{
                p.clear();
                p.text(message);
                p.action("닫기",p::close);
                p.action("수집 기록 보기",()->{
                    p.close();
                    results(new Page(a,"문자 기록"),"sms",obj("from",from,"to",to),0);
                });
            });
        });
    }

    void grants() {
        Page p=new Page(a,"Gateway 키별 접근 권한");
        p.load(()->MobileStore.open(a).get("grant:"+scope),cfg->{
            p.text("현재 로그인한 키에 적용합니다. 다른 키는 직접 로그인해 설정하세요. AI가 삭제하면 다른 키에서도 사라집니다.");
            JSONObject form=obj("notificationRead",cfg.optBoolean("notificationRead"));
            p.toggle("일반·Instant 질문에서 스마트폰 도구 제안",cfg.optBoolean("route"),v->set(form,"route",v));
            p.text("켜면 일반 텍스트 질문마다 현재 모델을 한 번 더 호출합니다. 기록은 제안을 확인한 뒤 조회합니다.");
            String[] flags={"notificationRead","notificationDelete","smsRead","smsDelete","notificationAll"};
            String[] labels={"알림 조회","알림 삭제","문자 조회","문자 삭제","모든 수집 앱 허용"};
            for (int i=0;i<flags.length;i++) {
                String k=flags[i];
                set(form,k,cfg.optBoolean(k));
                p.toggle(labels[i],cfg.optBoolean(k),v->set(form,k,v));
            }
            EditText apps=p.input("허용 앱 패키지명 · 쉼표로 구분",str(cfg,"notificationAllow"),4000);
            set(form,"notificationAllow",value(apps));
            apps.addTextChangedListener(new android.text.TextWatcher(){
                public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
                public void onTextChanged(CharSequence s,int start,int before,int count) {}
                public void afterTextChanged(android.text.Editable s){ set(form,"notificationAllow",s.toString()); }
            });
            phoneRules(p,form,cfg);
        });
    }

    void privacy() {
        Page p=new Page(a,"민감정보 보호");
        p.load(()->MobileStore.open(a).get("settings"),cfg->{
            p.text("자동 탐지는 일부 정보를 놓칠 수 있습니다. 저장 전 가림은 새 기록부터 적용됩니다.");
            JSONObject form=obj();
            for (int i=0;i<LABELS.length;i++) {
                String k="mask"+i;
                p.select(LABELS[i],MODES,cfg.optInt(k,DEFAULTS[i]),v->set(form,k,v));
            }
            p.action("저장",()->save(p,"settings",form));
        });
    }

    void retention(String kind) {
        Page p=new Page(a,"보관 기간");
        p.load(()->MobileStore.open(a).get("settings"),cfg->{
            String k=kind+"Days";
            EditText days=p.input("보관 일수 · 0은 무기한",String.valueOf(cfg.optInt(k,30)),6);
            p.select("빠른 선택",Arrays.asList("직접 입력","1일","3일","7일","14일","30일","90일","180일","365일","무기한"),0,
                    i->{if (i!=0) days.setText(String.valueOf(new int[]{0,1,3,7,14,30,90,180,365,0}[i]));});
            p.action("저장",()->{
                if (!value(days).matches("[0-9]{1,6}")) {a.notice("일수를 확인하세요.");return;}
                JSONObject patch=obj(k,Integer.parseInt(value(days)));
                long before=cutoff(patch,kind,System.currentTimeMillis());
                a.run(()->MobileStore.open(a).count(kind,before),n->{
                    if (n>0) Page.confirm(a,n+"건이 삭제됩니다. 적용할까요?","삭제 및 저장",()->save(p,"settings",patch));
                    else save(p,"settings",patch);
                });
            });
        });
    }

    void storage() {
        Page p=new Page(a,"저장 공간 관리");
        p.text("암호화 저장소  "+android.text.format.Formatter.formatFileSize(a,new java.io.File(a.getNoBackupFilesDir(),"mobile.db").length()));
        for (String kind:new String[]{"sms","notification"}) {
            String label=kind.equals("sms")?"문자":"앱 알림";
            a.run(()->MobileStore.open(a).count(kind,Long.MAX_VALUE),n->p.row(label+" · "+n+"건","전체 삭제",
                    ()->Page.confirm(a,label+" 수집 기록을 모두 삭제할까요?","삭제",
                            ()->p.save(()->MobileStore.open(a).remove(kind,null,null,null),count->{p.close();storage();}))));
        }
    }

    void records() {
        Page p=new Page(a,"수집 데이터 관리");
        String[] kinds={"notification","sms"};
        int[] k={0},d={0};
        p.select("유형",Arrays.asList("앱 알림","문자"),0,i->k[0]=i);
        p.select("문자 방향",Arrays.asList("전체","수신 SMS","발신 SMS","수신 MMS","발신 MMS"),0,i->d[0]=i);
        EditText query=p.input("제목·본문 검색","",300);
        EditText source=p.input("앱 패키지명 또는 전화번호","",200);
        EditText start=p.input("시작일 · YYYY-MM-DD","",10);
        EditText end=p.input("종료일 · YYYY-MM-DD","",10);
        p.action("조회",()->{
            String kind=kinds[k[0]];
            JSONObject f=obj("query",value(query));
            if (!value(source).isEmpty()) set(f,"source",k[0]==1?phone(value(source)):value(source));
            if (k[0]==1 && d[0]>0) set(f,"direction",DIRECTIONS[d[0]-1]);
            try { set(f,"from",date(start,false)); set(f,"to",date(end,true)); }
            catch(DateTimeException bad){a.notice("날짜 형식을 확인하세요.");return;}
            results(new Page(a,"수집 기록"),kind,f,0);
        });
    }

    void results(Page p,String kind,JSONObject f,int offset) {
        set(f,"offset",offset);
        p.load(()->MobileStore.open(a).manage(kind,f),list->{
            Set<String> ids=new HashSet<>();
            if (list.length()==0) p.text("기록이 없습니다.");
            for (JSONObject r:rows(list)) {
                String id=str(r,"id");
                p.toggle(str(r,"source")+" · "+DateFormat.format("MM-dd HH:mm",r.optLong("at")),false,
                        on->{if(on) ids.add(id);else ids.remove(id);});
                String body=str(r,"body");
                p.row(body.substring(0,Math.min(64,body.length())),()->{
                    Page detail=new Page(a,str(r,"source"));
                    detail.load(()->{
                        MobileStore db=MobileStore.open(a);
                        int days=db.get("settings").optInt(kind+"Days",30);
                        return db.manage(kind,obj("id",id)).length()==0?"삭제되었거나 만료되었습니다.":
                                body+"\n\n보관 만료  "+(days==0?"무기한":DateFormat.format("yyyy-MM-dd HH:mm",r.optLong("at")+days*DAY));
                    },detail::text);
                });
            }
            if (list.length()>0) p.row("검색 조건에 해당하는 기록 모두 삭제",()->{
                String snapshot=f.toString();
                p.save(()->{
                    MobileStore db=MobileStore.open(a);
                    Set<String> selected=new HashSet<>();
                    JSONObject filter=new JSONObject(snapshot).put("limit",200);
                    for(int i=0;;i+=200) {
                        JSONArray page=db.manage(kind,filter.put("offset",i));
                        for(JSONObject item:rows(page)) selected.add(str(item,"id"));
                        if(page.length()<200) break;
                    }
                    return selected;
                },selected->Page.confirm(a,selected.size()+"건을 삭제할까요?","삭제",
                        ()->p.save(()->MobileStore.open(a).remove(kind,selected,null,null),n->results(p,kind,f,0))));
            });
            if(offset>0) p.row("이전",()->results(p,kind,f,offset-50));
            if(list.length()==50) p.row("다음",()->results(p,kind,f,offset+50));
            p.action("선택 삭제",()->{
                if(!ids.isEmpty()) Page.confirm(a,ids.size()+"건을 삭제할까요?","삭제",
                        ()->p.save(()->MobileStore.open(a).remove(kind,ids,null,null),n->results(p,kind,f,0)));
            });
        });
    }
}
