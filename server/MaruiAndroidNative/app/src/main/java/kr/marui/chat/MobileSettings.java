package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MobilePolicy.*;
import android.Manifest;
import android.content.*;
import android.content.pm.*;
import android.text.format.DateFormat;
import android.widget.*;
import android.view.*;
import android.graphics.Typeface;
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

    Page hub;
    void show() {
        hub=new Page(a,"스마트폰 데이터");
        refresh();
    }

    String keyLabel() {
        String name=a.account==null?"":a.account.getString("profile_display_name","");
        String key=name.isEmpty()?"현재 로그인 키":name;
        return scope.isEmpty()?key:key+" · "+scope.substring(0,Math.min(8,scope.length()))+"…";
    }

    static int enabled(JSONObject apps) {
        int n=0;
        for(Iterator<String> i=apps.keys();i.hasNext();) if(apps.optBoolean(i.next())) n++;
        return n;
    }

    JSONObject stats() throws Exception {
        MobileStore db=MobileStore.open(a);
        synchronized(db) {
            db.expire(System.currentTimeMillis());
            return obj("settings",db.get("settings"),"sms",db.count("sms",Long.MAX_VALUE),
                    "notification",db.count("notification",Long.MAX_VALUE),
                    "size",android.text.format.Formatter.formatFileSize(a,new java.io.File(a.getNoBackupFilesDir(),"mobile.db").length()));
        }
    }

    void refresh() {
        if(hub==null || !hub.open()) return;
        hub.load(this::stats,data->renderHub(hub,data));
    }

    void renderHub(Page p,JSONObject data) {
        MobileUi u=new MobileUi(p);
        JSONObject cfg=child(data,"settings");
        u.note("🔒 기기 내 암호화 보관","수집 기록은 이 기기에 암호화해 보관합니다. 로그아웃해도 수집은 계속되며, AI 사용 시 허용한 데이터만 선택한 외부 모델에 전달될 수 있습니다.");
        SharedPreferences health=a.getSharedPreferences("local_health",0);
        if (health.getBoolean("notification",false) || health.getBoolean("sms",false))
            u.note("","최근 수집을 완료하지 못했습니다. 접근 권한과 저장 공간을 확인하세요.");
        LinearLayout strip=u.box(p.body,true,0);
        strip.setPadding(0,0,0,u.t.dp(16));
        String[] labels={"앱 알림","문자","암호화 저장소"};
        String[] values={data.optInt("notification")+"건",data.optInt("sms")+"건",str(data,"size")};
        for(int i=0;i<3;i++) {
            LinearLayout tile=u.box(strip,false,8);
            LinearLayout.LayoutParams lp=MobileUi.weight();
            if(i>0)lp.setMarginStart(u.t.dp(7));
            tile.setLayoutParams(lp);
            tile.setGravity(Gravity.CENTER);
            tile.setBackground(u.t.shape(u.t.bgSurface,16,true));
            u.text(tile,values[i],false).setGravity(Gravity.CENTER);
            u.text(tile,labels[i],true).setGravity(Gravity.CENTER);
        }
        LinearLayout box=u.group("수집 설정");
        p.cardRow(box,"앱 알림 수집","선택한 앱의 알림만 기록",enabled(child(cfg,"apps"))+"개 수집 중",false,this::apps);
        p.cardRow(box,"문자 수집","SMS · MMS 텍스트",cfg.optBoolean("sms")?"ON":"OFF",false,this::messages);
        box=u.group("조회 및 AI 활용");
        p.cardRow(box,"수집 데이터 관리","기간 · 키워드 · 번호별 기록 조회","",false,this::records);
        p.cardRow(box,"이 기기에서 AI에 질문","로컬 기록을 바탕으로 바로 분석","기기 전용",true,()->new MobileChat(chat).show());
        box=u.group("보안 및 저장소");
        int[] counts=new int[4];
        for(int i=0;i<DEFAULTS.length;i++) counts[cfg.optInt("mask"+i,DEFAULTS[i])]++;
        p.cardRow(box,"민감정보 보호","제외 "+counts[0]+" · 가림 "+(counts[1]+counts[2])+" · 원문 "+counts[3],"",false,this::privacy);
        p.cardRow(box,"Gateway 키별 접근 권한",keyLabel(),"",false,this::grants);
        p.cardRow(box,"저장 공간 관리","암호화 기록 관리",str(data,"size"),false,this::storage);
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
        }, ok -> { p.close(); refresh(); after.run(); });
    }

    void stop(Page p, JSONObject patch, String kind, String source) {
        Page q=new Page(a,"수집 중단",Page.Size.SHEET);
        MobileUi ui=new MobileUi(q);
        ui.note("","기존에 수집한 기록을 어떻게 할까요? 삭제하면 이 기기의 모든 키에서 사라집니다.");
        LinearLayout choices=ui.group("");
        q.cardRow(choices,"보관 기간까지 유지",()->{ if(p!=null)q.close(); save(p==null?q:p,"settings",patch); });
        q.cardRow(choices,"기존 기록 삭제",()->ui.confirmDelete("수집한 복사본을 모두 삭제할까요?",()->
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
                },n->{ q.close(); if(p!=null)p.close(); refresh(); a.notice(n+"건 삭제"); })));
        ui.action("취소","btn-outline",q::close);
    }

    void permissions(MobileUi u,String kind,JSONObject cfg) {
        boolean sms=kind.equals("sms");
        LinearLayout box=u.group("");
        View row=u.p.cardRow(box,sms?"문자 읽기 권한":"알림 접근 권한","","확인 중",false,()->{
            if(!sms) a.startActivity(new Intent(android.provider.Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
            else if(a.checkSelfPermission(Manifest.permission.READ_SMS)!=PackageManager.PERMISSION_GRANTED)
                a.requestPermissions(new String[]{Manifest.permission.READ_SMS},417);
        });
        LinearLayout line=(LinearLayout)row;
        TextView badge=(TextView)line.getChildAt(line.getChildCount()-2);
        Runnable update=()->{
            boolean allowed=sms?a.checkSelfPermission(Manifest.permission.READ_SMS)==PackageManager.PERMISSION_GRANTED:
                    NotificationManagerCompat.getEnabledListenerPackages(a).contains(a.getPackageName());
            badge.setText(allowed?"허용됨":"권한 요청");
            badge.setTag(allowed?"badge-pri":"badge-sec");
            u.t.paint(badge);
        };
        update.run();
        row.getViewTreeObserver().addOnWindowFocusChangeListener(focus->{if(focus)update.run();});
        TextView[] days={null};
        View period=u.p.cardRow(box,sms?"문자 보관 기간":"알림 보관 기간",sms?"":"만료된 기록 자동 삭제",
                period(cfg.optInt(kind+"Days",30)),false,()->retention(kind,days[0]));
        days[0]=(TextView)((LinearLayout)period).getChildAt(1);
    }

    static String period(int days) {return days==0?"무제한":days+"일";}

    void apps() {
        Page p=new Page(a,"앱 알림 수집");
        p.load(()->{
            PackageManager pm=a.getPackageManager();
            Map<String,String> names=new LinkedHashMap<>();
            List<ResolveInfo> items=pm.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER),0);
            items.sort(new ResolveInfo.DisplayNameComparator(pm));
            for(ResolveInfo r:items) if(!r.activityInfo.packageName.equals(a.getPackageName()))
                names.put(r.activityInfo.packageName,r.loadLabel(pm).toString());
            return android.util.Pair.create(names,MobileStore.open(a).get("settings"));
        },pair->renderApps(p,pair.first,pair.second));
    }

    void renderApps(Page p,Map<String,String> names,JSONObject cfg) {
        MobileUi u=new MobileUi(p);
        permissions(u,"notification",cfg);
        EditText search=p.input("","",150);
        search.setHint("앱 이름이나 패키지명 검색…");
        LinearLayout tabs=u.box(p.body,true,0);
        LinearLayout list=u.group("");
        boolean[] only={false};
        JSONObject apps=child(cfg,"apps");
        Runnable[] repaint={null};
        Runnable draw=()->{
            list.removeAllViews();
            String q=value(search).toLowerCase(Locale.ROOT);
            for(Map.Entry<String,String> entry:names.entrySet()) {
                String id=entry.getKey(),name=entry.getValue();
                if(only[0]&&!apps.optBoolean(id) || !(name+" "+id).toLowerCase(Locale.ROOT).contains(q)) continue;
                LinearLayout row=u.row(list,name,id);
                TextView initial=p.badge(name.isEmpty()?"?":name.substring(0,name.offsetByCodePoints(0,1)),false);
                LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(u.t.dp(36),u.t.dp(36));
                lp.setMarginEnd(u.t.dp(10));
                initial.setGravity(Gravity.CENTER);
                row.addView(initial,0,lp);
                TextView pkg=row.findViewById(R.id.detail);
                pkg.setTypeface(Typeface.MONOSPACE);
                pkg.setSingleLine();
                pkg.setEllipsize(android.text.TextUtils.TruncateAt.END);
                pkg.setTextSize(12);
                row.setOnClickListener(v->app(id,name));
                Switch toggle=u.switchView(row,name,apps.optBoolean(id),null);
                toggle.setOnCheckedChangeListener((v,on)->{
                    if(on==apps.optBoolean(id))return;
                    v.setChecked(!on);
                    if(on) p.save(()->{
                        MobileStore db=MobileStore.open(a);
                        synchronized(db) {
                            JSONObject current=db.get("settings"),map=child(current,"apps");
                            map.put(id,true);
                            db.put("settings",current.put("apps",map));
                        }
                        MobileWorker.schedule(a);
                        return true;
                    },ok->{set(apps,id,true);refresh();repaint[0].run();});
                    else {
                        JSONObject changed=obj();
                        for(Iterator<String> it=apps.keys();it.hasNext();) {
                            String k=it.next();set(changed,k,apps.optBoolean(k));
                        }
                        set(changed,id,false);
                        stop(null,obj("apps",changed),"notification",id);
                    }
                });
            }
            if(list.getChildCount()==0)u.text(list,"표시할 앱이 없습니다.",true).setPadding(u.t.dp(12),u.t.dp(12),u.t.dp(12),u.t.dp(12));
        };
        Runnable filters=()->{
            tabs.removeAllViews();
            HorizontalScrollView filtersRow=p.pillRow(tabs,
                    Arrays.asList("전체 "+names.size(),"수집 중 "+enabled(apps)),
                    only[0]?1:0,i->{only[0]=i==1;draw.run();});
            LinearLayout.LayoutParams margins=(LinearLayout.LayoutParams)filtersRow.getLayoutParams();
            margins.topMargin=margins.bottomMargin;
            draw.run();
        };
        repaint[0]=filters;
        filters.run();
        search.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(android.text.Editable text){draw.run();}
        });
        p.page.getViewTreeObserver().addOnWindowFocusChangeListener(focus->{
            if(focus && p.open()) a.run(()->child(MobileStore.open(a).get("settings"),"apps"),fresh->{
                if(!p.open()||apps.toString().equals(fresh.toString()))return;
                for(String id:names.keySet())set(apps,id,fresh.optBoolean(id));
                filters.run();
            });
        });
    }

    void app(String id,String name) {
        Page p=new Page(a,name);
        p.load(()->MobileStore.open(a).get("settings"),cfg->{
            JSONObject apps=child(cfg,"apps"),ongoing=child(cfg,"ongoing");
            boolean was=apps.optBoolean(id);
            MobileUi u=new MobileUi(p);
            LinearLayout group=u.group("수집 설정");
            Switch enabled=u.toggle(group,"알림 수집",was,null);
            Switch live=u.toggle(group,"지속성 알림 포함",ongoing.optBoolean(id),null);
            u.save(()->{
                set(apps,id,enabled.isChecked());
                set(ongoing,id,live.isChecked());
                JSONObject patch=obj("apps",apps,"ongoing",ongoing);
                if (was && !enabled.isChecked()) stop(p,patch,"notification",id);
                else save(p,"settings",patch);
            });
        });
    }

    static String value(EditText input) { return input.getText().toString().trim(); }

    void phoneRules(Page p,JSONObject form,JSONObject saved,LinearLayout box) {
        MobileUi u=new MobileUi(p);
        Switch all=u.toggle(box,"전체 번호 허용",saved.optBoolean("smsAll"),null);
        EditText allow=u.field(box,"허용 번호 · 쉼표로 구분","수집할 번호",str(saved,"smsAllow"),4000);
        MobileUi.conditional(all,allow,null);
        EditText exclude=u.field(box,"제외 번호 · 항상 우선","허용하지 않을 번호 (쉼표로 구분)",str(saved,"exclude"),4000);
        Switch[] dirs=new Switch[4];
        LinearLayout types=u.group("메시지 유형");
        for(int i=0;i<4;i++) dirs[i]=u.toggle(types,TITLES[i],saved.optBoolean(DIRECTIONS[i]),null);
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
        if (!grant) u.action("저장 후 가져오기","secondary-soft",()->submit.accept(true));
        u.save(()->submit.accept(false));
    }

    void messages() {
        Page p=new Page(a,"문자 수집");
        p.load(()->MobileStore.open(a).get("settings"),cfg->renderMessages(p,cfg));
    }

    void renderMessages(Page p,JSONObject cfg) {
        MobileUi u=new MobileUi(p);
        permissions(u,"sms",cfg);
        u.note("","과거 문자는 하단 ‘저장 후 가져오기’를 누르세요. 긴 문자는 수신 MMS 텍스트를 켜야 하며, RCS와 첨부파일은 제외됩니다.");
        JSONObject form=obj("sms",cfg.optBoolean("sms"));
        LinearLayout box=u.group("");
        u.toggle(box,"문자 수집",cfg.optBoolean("sms"),v->set(form,"sms",v));
        phoneRules(p,form,cfg,box);
    }

    static long date(EditText field,boolean end) {
        if (value(field).isEmpty()) return end ? System.currentTimeMillis()+1 : 0;
        return LocalDate.parse(value(field)).plusDays(end?1:0).atStartOfDay(KST).toInstant().toEpochMilli();
    }

    void importMessages() {
        Page p=new Page(a,"과거 문자 가져오기");
        MobileUi ui=new MobileUi(p);
        LinearLayout box=ui.group("가져올 기간");
        EditText start=ui.field(box,"시작일","YYYY-MM-DD",LocalDate.now(KST).minusDays(7).toString(),10);
        EditText end=ui.field(box,"종료일","YYYY-MM-DD",LocalDate.now(KST).toString(),10);
        Switch restore=ui.toggle(ui.group("가져오기 옵션"),"이전에 삭제한 문자 포함",false,null);
        ui.action("가져오기","primary",()->{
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
                refresh();
                ui.note("문자 가져오기 결과",message);
                ui.action("닫기","btn-outline",p::close);
                ui.action("수집 기록 보기","primary",()->{
                    p.close();
                    results(new Page(a,"문자 기록"),"sms",obj("from",from,"to",to),0);
                });
            });
        });
    }

    void grants() {
        Page p=new Page(a,"Gateway 키별 접근 권한");
        p.load(()->MobileStore.open(a).get("grant:"+scope),cfg->renderGrants(p,cfg));
    }

    void renderGrants(Page p,JSONObject cfg) {
        MobileUi u=new MobileUi(p);
        u.note("🔑 "+keyLabel(),"다른 키는 직접 로그인해 설정하세요. AI가 삭제하면 다른 키에서도 사라지며, 기록을 사용한 대화는 기기 전용으로 바뀝니다.");
        JSONObject form=obj();
        for(String kind:new String[]{"notification","sms"}) {
            String name=kind.equals("sms")?"문자":"알림";
            LinearLayout group=u.group(name+" 접근 권한");
            for(String suffix:new String[]{"Read","Delete"}) {
                String key=kind+suffix;
                set(form,key,cfg.optBoolean(key));
                u.toggle(group,name+(suffix.equals("Read")?" 조회":" 삭제"),cfg.optBoolean(key),v->set(form,key,v));
            }
        }
        LinearLayout box=u.group("허용 범위 필터");
        Switch all=u.toggle(box,"모든 수집 앱 허용",cfg.optBoolean("notificationAll"),null);
        EditText apps=u.field(box,"허용 앱 패키지명 · 쉼표로 구분","앱 패키지명",str(cfg,"notificationAllow"),4000);
        MobileUi.conditional(all,apps,on->set(form,"notificationAll",on));
        set(form,"notificationAll",all.isChecked());
        set(form,"notificationAllow",value(apps));
        apps.addTextChangedListener(new android.text.TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(android.text.Editable s){ set(form,"notificationAllow",s.toString()); }
        });
        phoneRules(p,form,cfg,box);
    }

    void privacy() {
        Page p=new Page(a,"민감정보 보호");
        p.load(()->MobileStore.open(a).get("settings"),cfg->renderPrivacy(p,cfg));
    }

    void renderPrivacy(Page p,JSONObject cfg) {
        MobileUi u=new MobileUi(p);
        u.note("","자동 탐지는 일부 정보를 놓칠 수 있습니다. 저장 전 가림은 새 기록부터 적용됩니다. 상태 배지에서 AI 전달 전 가림도 선택할 수 있습니다.");
        JSONObject form=obj();
        LinearLayout box=u.group("");
        for(int i=0;i<LABELS.length;i++) {
            String k="mask"+i;
            u.privacy(box,LABELS[i],cfg.optInt(k,DEFAULTS[i]),v->set(form,k,v));
        }
        u.save(()->save(p,"settings",form));
    }

    void retention(String kind,TextView label) {
        Page p=new Page(a,kind.equals("sms")?"문자 보관 기간":"알림 보관 기간",Page.Size.SHEET);
        MobileUi u=new MobileUi(p);
        String k=kind+"Days";
        java.util.function.IntConsumer apply=days->{
            JSONObject patch=obj(k,days);
            long before=cutoff(patch,kind,System.currentTimeMillis());
            p.save(()->MobileStore.open(a).count(kind,before),n->{
                Runnable commit=()->save(p,"settings",patch,()->label.setText(period(days)));
                if(n>0) u.confirmDelete(n+"건이 삭제됩니다. 보관 기간을 바꿀까요?",commit);
                else commit.run();
            });
        };
        LinearLayout box=u.group("");
        for(int days:new int[]{7,30,90,180,0})
            p.cardRow(box,period(days),"",period(days).contentEquals(label.getText())?"선택됨":"",false,()->apply.accept(days));
        u.chips(p.body,Arrays.asList("1일","3일","14일","365일"),v->apply.accept(Integer.parseInt(v.substring(0,v.length()-1))));
        EditText custom=p.input("직접 입력 · 일수","",6);
        custom.setInputType(android.text.InputType.TYPE_CLASS_NUMBER);
        u.action("취소","btn-outline",p::close);
        u.action("직접 적용","primary",()->{
            if(value(custom).matches("[0-9]{1,6}"))apply.accept(Integer.parseInt(value(custom)));
            else custom.setError("일수를 확인하세요.");
        });
    }

    void storage() {
        Page p=new Page(a,"저장 공간 관리");
        p.load(this::stats,data->renderStorage(p,data));
    }

    void renderStorage(Page p,JSONObject data) {
        MobileUi u=new MobileUi(p);
        Appearance t=u.t;
        LinearLayout summary=u.group("");
        summary.setPadding(t.dp(16),t.dp(16),t.dp(16),t.dp(16));
        LinearLayout head=u.box(summary,true,0);
        u.text(head,"암호화 저장소",true).setLayoutParams(MobileUi.weight());
        head.addView(p.badge("로컬 암호화",true));
        TextView size=u.text(summary,str(data,"size"),false);
        size.setTextSize(29);
        size.setPadding(0,t.dp(4),0,t.dp(10));
        LinearLayout bar=u.box(summary,true,0);
        bar.setBackground(t.pill(t.bgSubtle,0));
        bar.setClipToOutline(true);
        bar.setMinimumHeight(t.dp(10));
        LinearLayout legend=u.box(summary,true,0);
        legend.setPadding(0,t.dp(8),0,0);
        LinearLayout list=u.group("");
        for(String kind:new String[]{"notification","sms"}) {
            boolean sms=kind.equals("sms");
            String label=sms?"문자":"앱 알림";
            int count=data.optInt(kind);
            if(count>0) {
                View segment=new View(a);
                segment.setBackgroundColor(sms?t.secondary:t.primary);
                bar.addView(segment,new LinearLayout.LayoutParams(0,t.dp(10),count));
            }
            TextView key=u.text(legend,"● "+label+" "+count+"건",true);
            key.setLayoutParams(MobileUi.weight());
            key.setTextColor(sms?t.secondaryReadable:t.approvalEmphasis);
            if(sms)key.setGravity(Gravity.END);
            LinearLayout line=u.row(list,label+" · "+count+"건",sms?"수집된 SMS · MMS 암호화 기록":"수집된 앱 알림 암호화 기록");
            Button remove=p.action(line,"전체 삭제",()->{
                Page sheet=new Page(a,label+" 기록을 모두 삭제할까요?",Page.Size.SHEET);
                MobileUi confirm=new MobileUi(sheet);
                sheet.text("이 기기에 저장된 "+label+" "+count+"건이 모든 키에서 삭제되며 복구할 수 없습니다.");
                confirm.action("취소","btn-outline",sheet::close);
                confirm.action("전체 삭제","danger-btn",()->sheet.save(()->{
                    MobileStore db=MobileStore.open(a);
                    synchronized(db) {
                        if(db.count(kind,Long.MAX_VALUE)!=count)throw new java.io.IOException("건수가 변경되었습니다. 다시 확인하세요.");
                        return db.remove(kind,null,null,null);
                    }
                },removed->{sheet.close();refresh();p.load(this::stats,next->renderStorage(p,next));}));
            });
            remove.setTag(count==0?"btn-outline":"danger-btn");
            t.paint(remove);
            remove.setEnabled(count>0);
            if(count==0)remove.setAlpha(.45f);
        }
    }

    void records() {
        Page p=new Page(a,"수집 데이터 관리");
        MobileUi u=new MobileUi(p);
        String[] kinds={"all","notification","sms"};
        int[] k={0},d={0};
        LinearLayout box=u.group("");
        LinearLayout filters=u.box(box,false,12);
        u.text(filters,"유형",true);
        LinearLayout direction=new LinearLayout(a);
        direction.setOrientation(LinearLayout.VERTICAL);
        p.pillRow(filters,Arrays.asList("전체","앱 알림","문자"),0,i->{
            k[0]=i;
            direction.setVisibility(i==1?View.GONE:View.VISIBLE);
        });
        p.select(direction,"문자 방향",Arrays.asList("전체","수신 SMS","발신 SMS","수신 MMS","발신 MMS"),0,i->d[0]=i);
        filters.addView(direction);
        EditText query=u.field(box,"제목 · 본문 검색","키워드 입력 (예: 결제, 택배)","",300);
        EditText source=u.field(box,"앱 패키지명 또는 전화번호","패키지명 또는 번호","",200);
        LinearLayout dates=u.box(box,true,0);
        LinearLayout range=u.box(box,true,0);
        EditText start=u.field(range,"시작일","YYYY-MM-DD","",10);
        EditText end=u.field(range,"종료일","YYYY-MM-DD","",10);
        for(EditText e:new EditText[]{start,end}) {
            ((View)e.getParent()).setLayoutParams(MobileUi.weight());
            e.setSingleLine();
            e.setTextSize(13);
            e.setFontFeatureSettings("tnum");
        }
        dates.setPadding(u.t.dp(12),0,u.t.dp(8),0);
        u.text(dates,"조회 기간",true).setLayoutParams(MobileUi.weight());
        u.chips(dates,Arrays.asList("오늘","7일","30일"),v->{
            LocalDate today=LocalDate.now(KST);
            start.setText(today.minusDays(v.equals("오늘")?0:v.equals("7일")?6:29).toString());
            end.setText(today.toString());
        });
        u.action("조회","primary",()->{
            String kind=kinds[k[0]];
            JSONObject f=obj("query",value(query));
            if (!value(source).isEmpty()) set(f,"source",k[0]==2?phone(value(source)):value(source));
            if (k[0]!=1 && d[0]>0) set(f,"direction",DIRECTIONS[d[0]-1]);
            try { set(f,"from",date(start,false)); set(f,"to",date(end,true)); }
            catch(DateTimeException bad){a.notice("날짜 형식을 확인하세요.");return;}
            if(!value(end).isEmpty() && f.optLong("from")>=f.optLong("to")){a.notice("기간을 확인하세요.");return;}
            results(p,kind,f,0);
        });
    }

    void results(Page p,String kind,JSONObject f,int offset) {
        set(f,"offset",offset);
        p.save(()->MobileStore.open(a).manage(kind,f),list->{
            int keep=p.body.getTag() instanceof Integer?(Integer)p.body.getTag():p.body.getChildCount();
            p.body.setTag(keep);
            p.body.removeViews(keep,p.body.getChildCount()-keep);
            while(p.footer.getChildCount()> (keep>0?1:0))p.footer.removeViewAt(p.footer.getChildCount()-1);
            Set<String> ids=new HashSet<>();
            MobileUi u=new MobileUi(p);
            if(offset>0 && list.length()==0){results(p,kind,f,Math.max(0,offset-50));return;}
            if (list.length()==0) {u.note("","기록이 없습니다.");return;}
            LinearLayout box=u.group("조회 결과 · 현재 "+list.length()+"건");
            if(keep>0) box.post(()->p.page.<ScrollView>findViewById(R.id.scroll).smoothScrollTo(0,Math.max(0,box.getTop()-u.t.dp(40))));
            for (JSONObject r:rows(list)) {
                String id=str(r,"id");
                String actual=str(r,"kind",kind);
                u.toggle(box,str(r,"source")+" · "+DateFormat.format("MM-dd HH:mm",r.optLong("at")),false,
                        on->{if(on) ids.add(id);else ids.remove(id);});
                String body=str(r,"body");
                TextView preview=u.text(box,body,true);
                preview.setMaxLines(2);
                preview.setEllipsize(android.text.TextUtils.TruncateAt.END);
                preview.setPadding(u.t.dp(16),0,u.t.dp(16),u.t.dp(14));
                preview.setOnClickListener(v->{
                    Page detail=new Page(a,str(r,"source"));
                    detail.load(()->{
                        MobileStore db=MobileStore.open(a);
                        int days=db.get("settings").optInt(actual+"Days",30);
                        return db.manage(actual,obj("id",id)).length()==0?"삭제되었거나 만료되었습니다.":
                                body+"\n\n보관 만료  "+(days==0?"무기한":DateFormat.format("yyyy-MM-dd HH:mm",r.optLong("at")+days*DAY));
                    },detail::text);
                });
            }
            p.cardRow(u.group(""),"이 조회 결과 모두 삭제",()->{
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
                },selected->u.confirmDelete(selected.size()+"건을 삭제할까요?",
                        ()->p.save(()->MobileStore.open(a).remove(kind,selected,null,null),n->{refresh();results(p,kind,f,0);})));
            });
            if(offset>0) p.row("이전",()->results(p,kind,f,offset-50));
            if(list.length()==50) p.row("다음",()->results(p,kind,f,offset+50));
            u.action("선택 삭제","danger-btn",()->{
                if(ids.isEmpty()){a.notice("삭제할 기록을 선택하세요.");return;}
                u.confirmDelete(ids.size()+"건을 삭제할까요?",
                        ()->p.save(()->MobileStore.open(a).remove(kind,ids,null,null),n->{refresh();results(p,kind,f,0);}));
            });
        });
    }
}
