package kr.marui.chat;

import static kr.marui.chat.Gateway.*;
import static kr.marui.chat.Json.*;
import static kr.marui.chat.Tools.RPATH;

import android.graphics.Color;
import android.graphics.Outline;
import android.graphics.Typeface;
import android.net.Uri;
import android.text.format.Formatter;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewOutlineProvider;
import android.widget.*;
import androidx.core.graphics.ColorUtils;
import org.json.*;

import java.time.*;
import java.time.format.DateTimeFormatter;
import java.util.*;

final class ResultCenter {
    static final String INBOX = A + "/inbox", STORAGE = G + "/storage";
    static final float SWIPE_DELETE_RATIO = 0.38f;
    final Chat c;
    final MainActivity a;
    final Gateway api;
    final String scope;

    ResultCenter(Chat chat) {
        c = chat;
        a = c.a;
        api = a.api;
        scope = a.mobileScope;
    }

    static void badge(Chat chat, int n) {
        TextView mark = chat.view.findViewById(R.id.resultBadge);
        mark.setVisibility(n > 0 ? View.VISIBLE : View.GONE);
        mark.setText(n > 99 ? "99+" : Integer.toString(n));
        mark.setBackground(chat.a.theme.shape(chat.a.theme.danger, 12, false));
        mark.setTextSize(10);
        mark.setTextColor(chat.a.theme.primaryContrast);
        chat.view.findViewById(R.id.resultInbox).setContentDescription(
                "예약 실행 내역" + (n > 0 ? " · 읽지 않음 " + n + "건" : ""));
    }

    static String when(JSONObject o, String key) {
        return DateTimeFormatter.ofPattern("M월 d일 HH:mm").format(
                Instant.ofEpochSecond(o.optLong(key)).atZone(ZoneId.systemDefault()));
    }

    void list() {
        Page p = new Page(a, "예약 실행 내역");
        LinearLayout header = p.page.findViewById(R.id.pageHeader);
        LinearLayout headerActions = new LinearLayout(a);
        headerActions.setOrientation(LinearLayout.HORIZONTAL);
        headerActions.setGravity(Gravity.CENTER_VERTICAL);
        headerActions.setTag("result-header-actions");
        header.addView(headerActions, header.indexOfChild(p.page.findViewById(R.id.close)));
        p.tabs(List.of("전체", "읽지 않음", "실패", "스마트폰"),
                index -> load(p, headerActions, List.of("all", "unread", "failed", "device").get(index), 0));
    }

    private Button headerAction(LinearLayout host, String title, boolean danger, Runnable onClick) {
        Appearance t = a.theme;
        Button b = new Button(a);
        b.setAllCaps(false);
        b.setText(title);
        b.setMinWidth(0);
        b.setMinimumWidth(0);
        b.setMinHeight(t.dp(36));
        b.setMinimumHeight(t.dp(36));
        b.setPadding(t.dp(8), t.dp(4), t.dp(8), t.dp(4));
        b.setBackground(null);
        b.setStateListAnimator(null);
        b.setTag(danger ? "danger" : "action");
        b.setOnClickListener(v -> onClick.run());
        host.addView(b, new LinearLayout.LayoutParams(-2, -2));
        t.paint(b);
        b.setTextSize(Math.max(12f, t.font * .8f));
        b.setTypeface(t.face, Typeface.BOLD);
        return b;
    }

    void load(Page p, LinearLayout headerActions, String category, long before) {
        load(p,headerActions,category,before,Long.MAX_VALUE);
    }

    static List<JSONObject> merge(List<JSONObject> gateway,List<JSONObject> local) {
        List<JSONObject> combined=new ArrayList<>();
        for (JSONObject item : gateway)
            if (!str(item, "turn_id").startsWith("local:")) combined.add(item);
        combined.addAll(local);
        combined.sort(Comparator.comparingLong((JSONObject r)->r.optLong("ready")).reversed());
        return combined;
    }

    void load(Page p, LinearLayout headerActions, String category, long before, long upper) {
        boolean deviceOnly="device".equals(category);
        String path=INBOX+"?category="+category+(before==0?"":"&before="+before);
        headerActions.removeAllViews();
        p.load(()->{
            JSONObject result=deviceOnly?obj():api.get(path);
            List<JSONObject> remote=rows(result,"data");
            long lower=!result.isNull("before") && !remote.isEmpty()
                    ? Math.min(upper,remote.get(remote.size()-1).optLong("ready")):0;
            List<JSONObject> local=new ArrayList<>();
            long seq=0;
            if (MobileStore.exists(a,scope)) {
                MobileStore store=MobileStore.open(a);
                synchronized(store) {
                    store.schedules(scope);
                    seq=store.latestRun(scope,null);
                    local=store.runRows(scope,category,upper,lower);
                    set(result,"deviceUnread",store.unreadRuns(scope));
                }
            }
            set(result,"localThrough",seq);
            set(result,"boundary",lower);
            return android.util.Pair.create(result,merge(remote,local));
        },loaded->{
            JSONObject result=loaded.first;
            if (!deviceOnly) badge(c,result.optInt("unread")+result.optInt("deviceUnread"));
            List<JSONObject> items=loaded.second;
            Runnable refresh=()->load(p,headerActions,category,0);
            if(items.isEmpty()) p.emptyCard("📭","표시할 예약 실행 내역이 없습니다.",
                    "예약된 도구나 자동 메시지가 실행되면 여기에 기록됩니다.");
            for(JSONObject row:items) addResultCard(p,row,refresh);
            if(!result.isNull("before"))
                p.row("다음 목록",()->load(p,headerActions,category,result.optLong("before"),result.optLong("boundary")));
            if(before>0) p.row("처음으로",refresh);
            long through=result.optLong("through"), local=result.optLong("localThrough");
            if(through==0 && local==0) return;
            headerAction(headerActions,"모두 읽음",false,()->bulk(p,through,local,false,refresh));
            if("all".equals(category) || deviceOnly)
                headerAction(headerActions,"전체 삭제",true,()->Page.confirm(a,
                        (deviceOnly?"이 스마트폰의":"Gateway와 이 스마트폰의")+" 예약 실행 결과를 모두 삭제할까요? 예약은 유지됩니다.",
                        "삭제",()->bulk(p,through,local,true,refresh)));
        });
    }

    private void bulk(Page p,long through,long local,boolean delete,Runnable refresh) {
        p.save(()->{
            if (through>0) {
                JSONObject command=obj("action",delete?"delete":"read","through",through);
                if(delete) set(command,"confirm",true);
                api.post(INBOX,command);
            }
            if(local>0) MobileStore.open(a).updateRuns(scope,local,true,delete);
            return true;
        },ok->{
            if(delete && local>0)c.transcript.device.refresh();
            refresh.run();
        });
    }

    private void addResultCard(Page p, JSONObject row, Runnable refresh) {
        Appearance t = p.t;
        String id = str(row, "turn_id");
        boolean failed = row.optInt("failed") != 0;
        String caption = (id.startsWith("local:") ? "스마트폰 · " : "") + (row.optInt("seen") == 0 ? "● 읽지 않음 · " : "")
                + (failed ? "실패" : "완료") + " · " + when(row, "ready")
                + (row.optInt("files") > 0 ? " · 첨부" : "");

        FrameLayout wrapper = new FrameLayout(a);
        wrapper.setClipToOutline(true);
        wrapper.setOutlineProvider(new ViewOutlineProvider() {
            @Override
            public void getOutline(View view, Outline outline) {
                outline.setRoundRect(0, 0, view.getWidth(), view.getHeight(), t.dp(16));
            }
        });
        LinearLayout.LayoutParams wlp = new LinearLayout.LayoutParams(-1, -2);
        wlp.bottomMargin = t.dp(10);
        p.body.addView(wrapper, wlp);

        LinearLayout deleteBg = new LinearLayout(a);
        deleteBg.setOrientation(LinearLayout.HORIZONTAL);
        deleteBg.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        deleteBg.setPadding(t.dp(16), 0, t.dp(20), 0);
        deleteBg.setBackground(t.shape(t.danger, 16, false));
        ImageView trash = new ImageView(a);
        trash.setImageResource(R.drawable.ic_remove_item);
        trash.setColorFilter(Color.WHITE);
        LinearLayout.LayoutParams iconLp = new LinearLayout.LayoutParams(t.dp(18), t.dp(18));
        iconLp.setMarginEnd(t.dp(6));
        deleteBg.addView(trash, iconLp);
        TextView deleteLabel = new TextView(a);
        deleteLabel.setText("삭제");
        deleteLabel.setTextColor(Color.WHITE);
        deleteLabel.setTypeface(t.face, Typeface.BOLD);
        deleteLabel.setTextSize(Math.max(12f, t.font * .86f));
        deleteBg.addView(deleteLabel, new LinearLayout.LayoutParams(-2, -2));
        wrapper.addView(deleteBg, new FrameLayout.LayoutParams(-1, -1));

        LinearLayout card = (LinearLayout) a.getLayoutInflater().inflate(R.layout.item_setting, wrapper, false);
        card.setTag("card");
        card.setPadding(t.dp(16), t.dp(12), t.dp(14), t.dp(12));
        TextView titleView = card.findViewById(R.id.label);
        titleView.setText(str(row, "title"));
        titleView.setTypeface(t.face, Typeface.BOLD);
        TextView detailView = card.findViewById(R.id.detail);
        String summary = str(row, "summary");
        detailView.setText(summary.isEmpty() ? caption : caption + "\n" + summary);
        TextView badgeView = failed ? p.dangerBadge("실패") : p.badge("성공", true);
        LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
        blp.setMarginStart(t.dp(8));
        card.addView(badgeView, card.getChildCount() - 1, blp);
        card.setOnClickListener(v -> detail(id, refresh));
        wrapper.addView(card, new FrameLayout.LayoutParams(-1, -2));
        t.paint(card);
        titleView.setTypeface(t.face, Typeface.BOLD);

        attachSwipeDelete(p, card, titleView, detailView, id, refresh);
    }

    @android.annotation.SuppressLint("ClickableViewAccessibility")
    private void attachSwipeDelete(
            Page p,
            LinearLayout card,
            TextView titleView,
            TextView detailView,
            String id,
            Runnable refresh) {
        Appearance t = p.t;
        int slop = ViewConfiguration.get(a).getScaledTouchSlop();
        float[] down = {0f, 0f};
        boolean[] dragging = {false};
        boolean[] deleted = {false};

        Runnable resetAppearance = () -> {
            card.setBackground(t.shape(t.bgSurface, 16, true));
            titleView.setTextColor(t.textMain);
            detailView.setTextColor(t.textMuted);
        };

        card.setOnTouchListener((v, event) -> {
            if (deleted[0] || p.saving) return false;
            switch (event.getActionMasked()) {
                case MotionEvent.ACTION_DOWN -> {
                    down[0] = event.getRawX();
                    down[1] = event.getRawY();
                    dragging[0] = false;
                    return true;
                }
                case MotionEvent.ACTION_MOVE -> {
                    float dx = event.getRawX() - down[0];
                    float dy = event.getRawY() - down[1];
                    if (!dragging[0] && dx < -slop && Math.abs(dx) > Math.abs(dy) * 1.2f) {
                        dragging[0] = true;
                        if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(true);
                    }
                    if (!dragging[0]) return false;
                    float tx = Math.min(0f, dx);
                    v.setTranslationX(tx);
                    float threshold = Math.max(t.dp(96), v.getWidth() * SWIPE_DELETE_RATIO);
                    float ratio = Math.min(1f, Math.abs(tx) / threshold);
                    int fill = ColorUtils.blendARGB(t.bgSurface, t.danger, ratio * 0.9f);
                    int stroke = ColorUtils.blendARGB(t.border, t.danger, ratio);
                    card.setBackground(t.strokeShape(fill, 16, stroke));
                    titleView.setTextColor(ColorUtils.blendARGB(t.textMain, Color.WHITE, ratio));
                    detailView.setTextColor(ColorUtils.blendARGB(t.textMuted, Color.WHITE, ratio));
                    return true;
                }
                case MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                    if (v.getParent() != null) v.getParent().requestDisallowInterceptTouchEvent(false);
                    if (dragging[0]) {
                        dragging[0] = false;
                        float threshold = Math.max(t.dp(96), v.getWidth() * SWIPE_DELETE_RATIO);
                        boolean trigger = event.getActionMasked() == MotionEvent.ACTION_UP
                                && Math.abs(v.getTranslationX()) >= threshold;
                        if (trigger) {
                            deleted[0] = true;
                            v.animate()
                                    .translationX(-Math.max(v.getWidth(), t.dp(320)))
                                    .alpha(0f)
                                    .setDuration(180)
                                    .withEndAction(() -> deleteItemDirect(p, id, refresh))
                                    .start();
                        } else {
                            v.animate().translationX(0f).setDuration(180).start();
                            resetAppearance.run();
                        }
                        return true;
                    }
                    if (event.getActionMasked() == MotionEvent.ACTION_UP) {
                        v.performClick();
                        return true;
                    }
                    return false;
                }
            }
            return false;
        });
    }

    void deleteItemDirect(Page p, String id, Runnable after) {
        if (id.startsWith("local:")) {
            p.save(()->{
                MobileStore.open(a).updateRuns(scope,Long.parseLong(id.substring(6)),false,true);
                return true;
            },ok->{
                c.transcript.device.refresh();
                after.run();
            });
            return;
        }
        JSONObject body = obj("action", "delete", "confirm", true, "ids", new JSONArray().put(id));
        p.save(() -> api.post(INBOX, body), r -> {
            badge(c, r.optInt("unread"));
            a.notice("예약 실행 내역을 삭제했습니다.");
            after.run();
        });
    }

    void change(Page p, JSONObject body, Runnable after) {
        p.save(() -> api.post(INBOX, body), r -> { badge(c, r.optInt("unread")); after.run(); });
    }

    void remove(Page p, JSONObject body, Runnable after) {
        set(body,"action","delete");
        set(body,"confirm",true);
        String which = body.has("through") ? "모든" : "선택한";
        Page.confirm(a,which+" 예약 실행 결과와 결과 파일을 영구 삭제할까요? 예약은 유지됩니다.",
                "삭제",()->change(p,body,after));
    }

    void detail(String id, Runnable back) {
        if(id.startsWith("local:")) {
            Page local=new Page(a,"예약 실행 결과 · 스마트폰");
            local.load(()->MobileStore.open(a).openRun(scope,Long.parseLong(id.substring(6))),result->{
                new MobileChat(c).render(local,result);
                local.dialog.setOnDismissListener(d->{
                    a.dialogs.remove(local.dialog);
                    if(back!=null) back.run();
                });
                local.action("결과 삭제",()->Page.confirm(a,"이 기기의 실행 결과를 삭제할까요? 예약은 유지됩니다.",
                        "삭제",()->deleteItemDirect(local,id,local::close)));
            });
            return;
        }
        Page p=new Page(a,"예약 실행 결과");
        p.load(()->api.get(INBOX+"/"+id),result->{
            p.text((result.optInt("failed")>0?"실패":"완료")+" · "+when(result,"ready"));
            Transcript tr=new Transcript(c);
            tr.upsert(result,false);
            Transcript.Cell cell=tr.onCreateViewHolder(c.list,0);
            tr.onBindViewHolder(cell,0);
            p.body.addView(cell.itemView,new LinearLayout.LayoutParams(-1,-2));
            p.dialog.setOnDismissListener(d->{
                tr.previews.clear();
                a.dialogs.remove(p.dialog);
                if (back!=null) back.run();
            });
            p.action("결과 삭제",()->remove(p,obj("ids",new JSONArray().put(id)),p::close));
            a.run(()->api.post(INBOX,obj("action","read","ids",new JSONArray().put(id))),
                    r->badge(c,r.optInt("unread")),e->a.notice(a.error(e)));
        });
    }

    String size(long value) {
        return value<0 ? "연결 확인" : Formatter.formatFileSize(a,value);
    }

    void meter(Page p, String title, long amount, long max, Runnable open) {
        p.row(title,size(amount),open);
        ProgressBar bar=new ProgressBar(a,null,android.R.attr.progressBarStyleHorizontal);
        bar.setMax(1000);
        bar.setProgress((int)(Math.max(amount,0)*1000.0/Math.max(1,max)));
        bar.setProgressTintList(android.content.res.ColorStateList.valueOf(a.theme.accent));
        p.body.addView(bar,new LinearLayout.LayoutParams(-1,a.theme.dp(9)));
    }

    void storage() {
        Page p=new Page(a,"저장공간 관리");
        storage(p);
    }

    void storage(Page p) {
        p.load(()->api.get(STORAGE),data->{
            long chat=data.optLong("chat"), results=data.optLong("results"), cache=data.optLong("cache");
            long disk=data.optLong("workspace",-1), trash=data.optLong("trash",-1);
            long files=results+Math.max(disk,0), max=Math.max(Math.max(chat,files),Math.max(cache,trash));
            String channel=str(data,"channel");
            p.bar("확인된 데이터 "+size(chat+files+cache+Math.max(trash,0)),()->storage(p),null);
            p.text("현재 키의 대화와 파일 기준입니다. Ubuntu 시스템과 운영 로그는 제외합니다.");
            meter(p,"대화 및 첨부 파일",chat,max,()->{
                Page list=new Page(a,"대화 및 첨부 파일");
                List<JSONObject> sessions=rows(data,"sessions");
                long largest=sessions.stream().mapToLong(s->s.optLong("bytes")).max().orElse(0);
                for (JSONObject row:sessions) {
                    String name=str(row,"name");
                    if (c.sid().equals(str(row,"session_id"))) name+=" · 현재 대화";
                    meter(list,name,row.optLong("bytes"),largest,()->session(p,list,row));
                }
            });
            meter(p,"생성 결과 및 작업공간",files,max,()->{
                Page detail=new Page(a,"생성 결과 및 작업공간");
                meter(detail,"예약 실행 결과",results,files,this::list);
                meter(detail,"Task Runner · 워크스페이스",disk,files,()->files(channel,"",false,0));
            });
            meter(p,"캐시 및 임시 데이터",cache,max,()->Page.confirm(a,
                    "서비스 응답 캐시와 다시 생성할 수 있는 도구 색인을 비울까요?","비우기",
                    ()->p.save(()->api.post(STORAGE,obj("action","cache","confirm",true)),r->storage(p))));
            meter(p,"휴지통",trash,max,()->files(channel,"",true,0));
            if(data.optInt("skipped")>0) p.text("일부 보호 경로나 집계 한도를 넘은 항목은 제외했습니다.");
        });
    }

    void session(Page p,Page list,JSONObject row) {
        Page detail=new Page(a,str(row,"name"));
        String id=str(row,"session_id");
        boolean instant=row.optInt("instant")!=0;
        detail.text("최근 사용 "+when(row,"last_used_at"));
        detail.text("대화 "+row.optInt("turns")+"건 · "+size(row.optLong("text_bytes")));
        detail.text("첨부 및 생성 파일 "+size(row.optLong("file_bytes")));
        detail.text("유지되는 예약 "+row.optInt("reservations")+"개");
        if(row.optBoolean("busy")||row.optBoolean("protected")){
            detail.text(row.optBoolean("busy")?"작업 또는 승인 대기 중입니다.":"서비스 전용 대화입니다.");
            return;
        }
        if(row.optLong("file_bytes")>0)detail.action("첨부 정리",()->Page.confirm(a,
                "시각화 카드와 보호된 입력을 제외한 이 대화의 첨부·생성 파일을 영구 삭제할까요?","삭제",
                ()->detail.save(()->api.post(STORAGE,obj("action","attachments","session_id",id,"confirm",true)),
                    x->refresh(p,list,detail,id,false))));
        detail.action(instant?"Instant 기록 삭제":"대화 삭제",()->Page.confirm(a,
                "대화와 첨부 파일을 영구 삭제할까요? 예약과 실행 결과는 유지됩니다.","삭제",
                ()->detail.save(()->api.delete(S+(instant?"/instant/history":"/"+id)),
                    x->refresh(p,list,detail,id,!instant))));
    }

    void refresh(Page p,Page list,Page detail,String id,boolean deleted) {
        detail.close();list.close();storage(p);a.refresh();
        for(Chat chat:new Chat[]{a.primary,a.secondary})
            if(chat!=null && id.equals(chat.sid()))chat.open(deleted?"":id);
    }

    void files(String channel,String path,boolean bin,int offset) {
        if(channel.isEmpty()){new Tools(c).runnerStatus(new Page(a,"상태 보기"));return;}
        Page p=new Page(a,bin?"휴지통":"/workspace/"+path);
        files(p,channel,path,bin,offset);
    }

    void files(Page p,String channel,String path,boolean bin,int offset) {
        String query=RPATH+"files?channel="+channel+"&path="+Uri.encode(path)+"&trash="+bin+"&offset="+offset;
        p.load(()->api.get(query),r->{
            List<JSONObject> selected=new ArrayList<>();
            int count=r.optInt("count");
            p.text(count+"개 · "+(bin?"복원하거나 영구 삭제할 수 있습니다.":"파일 또는 폴더를 선택하세요."));
            for(JSONObject f:rows(r,"files")){
                String title=str(f,bin?"path":"name");
                if(f.optBoolean("directory")&&!bin)
                    p.row(title+"/",()->files(channel,str(f,"path"),false,0));
                p.check(title+(f.optBoolean("directory")?" · 폴더":" · "+size(f.optLong("size"))),
                        false,v->{if(v)selected.add(f);else selected.remove(f);});
            }
            if(count>offset+100)p.row("다음 목록",()->files(p,channel,path,bin,offset+100));
            if(offset>0)p.row("이전 목록",()->files(p,channel,path,bin,offset-100));
            if(!r.optBoolean("manage"))return;
            if(bin)p.action("복원",()->batch(p,channel,path,selected,"restore"));
            p.action(bin?"영구 삭제":"휴지통으로 이동",()->batch(p,channel,path,selected,bin?"purge":"trash"));
        });
    }

    void batch(Page p,String channel,String path,List<JSONObject> selected,String action) {
        if(selected.isEmpty()){a.notice("항목을 선택하세요.");return;}
        List<JSONObject> copy=new ArrayList<>(selected);
        String verb=action.equals("purge")?"영구 삭제":action.equals("trash")?"휴지통으로 이동":"복원";
        Page.confirm(a,"선택한 "+copy.size()+"개 항목을 "+verb+"할까요? 하위 파일도 포함됩니다."
                +(action.equals("purge")?" 복구할 수 없습니다.":""),verb,()->p.save(()->{
            int done=0;
            for(JSONObject f:copy){
                JSONObject ref=pick(f,"path token trash");
                try{
                    JSONObject info=api.post(RPATH+"files",obj("action","inspect","channel",channel,"item",ref));
                    JSONObject body=obj("action",action,"channel",channel,"item",ref,"tree",str(info,"tree"));
                    if(action.equals("purge"))set(body,"confirm","permanent");
                    if(action.equals("restore"))set(body,"target",str(f,"path"));
                    api.post(RPATH+"files",body);
                    done++;
                }catch(Gateway.Failure denied){if(denied.status==401)throw denied;}
            }
            return done;
        },done->{a.notice("처리 "+done+"개 · 제외 "+(copy.size()-done)+"개");
            files(p,channel,path,!action.equals("trash"),0);}));
    }

    void maintain(String channel,boolean reset,Runnable refresh) {
        String word=reset?"완전 초기화":"비우기";
        Page p=new Page(a,reset?"러너 완전 초기화":"워크스페이스 비우기");
        JSONObject params=obj("mode",reset?"reset":"empty","channel",channel);
        p.load(()->api.post(RPATH+"maintenance",params),info->{
            p.text(reset?"이 키의 Ubuntu 디스크 전체를 새로 만듭니다. 프로젝트, 설치 패키지, 휴지통도 삭제되며 복구할 수 없습니다. 대화와 예약은 유지합니다. 파일을 참조하는 예약은 일시정지되며 그 외 예약도 설치 환경을 확인하세요."
                    :"선택 가능한 최상위 항목을 휴지통으로 이동합니다. 연결된 프로젝트, 예약 파일과 보호 파일은 제외됩니다. 휴지통을 비워야 공간이 확보됩니다.");
            p.text("워크스페이스 "+info.optInt("count")+"개 · "+size(info.optLong("bytes"))+" · 예약 "+info.optInt("schedules")+"개");
            JSONArray linked=arr(info,"linked");
            for(int i=0;i<linked.length();i++)p.text("파일 예약 · "+linked.optString(i));
            EditText field=p.input("계속하려면 ‘"+word+"’ 입력","",24);
            p.action(word,()->{
                if(!field.getText().toString().equals(word)){a.notice("확인 문구가 일치하지 않습니다.");return;}
                set(params,"ticket",str(info,"ticket"));set(params,"confirm",word);
                p.save(()->api.post(RPATH+"maintenance",params),result->{
                    p.close();refresh.run();
                    a.notice(reset?"초기화 및 연결 완료 · 예약 "+result.optInt("paused")+"건 일시정지"
                            :"이동 "+result.optInt("moved")+"개 · 제외 "+result.optInt("skipped")+"개");
                });
            });
        });
    }
}
