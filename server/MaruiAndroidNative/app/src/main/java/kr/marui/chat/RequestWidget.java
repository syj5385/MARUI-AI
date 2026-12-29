package kr.marui.chat;

import static kr.marui.chat.Json.*;
import android.app.PendingIntent;
import android.appwidget.*;
import android.content.*;
import android.net.Uri;
import android.os.Bundle;
import android.view.*;
import android.widget.RemoteViews;
import java.util.*;
import org.json.*;

public final class RequestWidget extends AppWidgetProvider {
    static final String NEXT="kr.marui.chat.widget.NEXT", OPEN="kr.marui.chat.widget.OPEN";
    static final String[] LAYOUTS={"비대칭 벤토","스마트 덱","필 플로우","퀵 도크"};
    static final String[] DECKS={"바로가기","일정","생활"};
    static int slots(int layout) {return layout==1?9:layout==2?5:3;}

    static SharedPreferences prefs(Context c) {
        return c.getSharedPreferences("request_widgets",Context.MODE_PRIVATE);
    }

    static JSONObject read(Context c,int id) {
        try {return new JSONObject(prefs(c).getString("widget"+id,"{}"));}
        catch(JSONException e){return obj();}
    }

    static boolean owns(Context c,int id) {
        AppWidgetProviderInfo info=AppWidgetManager.getInstance(c).getAppWidgetInfo(id);
        return info!=null && new ComponentName(c,RequestWidget.class).equals(info.provider);
    }

    static void save(Context c,int id,JSONObject cfg) {
        prefs(c).edit().putString("widget"+id,cfg.toString()).apply();
        update(c,id,cfg);
    }

    static void refresh(Context c,boolean clear) {
        AppWidgetManager m=AppWidgetManager.getInstance(c);
        for(int id:m.getAppWidgetIds(new ComponentName(c,RequestWidget.class))) {
            JSONObject cfg=read(c,id);
            if(clear) {cfg.remove("reply"); save(c,id,cfg);}
            else update(c,id,cfg);
        }
    }

    @Override public void onUpdate(Context c,AppWidgetManager m,int[] ids) {
        for(int id:ids)update(c,id,read(c,id));
    }

    @Override public void onAppWidgetOptionsChanged(Context c,AppWidgetManager m,int id,Bundle options) {
        update(c,id,read(c,id));
    }

    @Override public void onDeleted(Context c,int[] ids) {
        for(int id:ids)prefs(c).edit().remove("widget"+id).apply();
    }

    @Override public void onReceive(Context c,Intent intent) {
        if(!NEXT.equals(intent.getAction())) {super.onReceive(c,intent);return;}
        int id=intent.getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,0);
        if(!owns(c,id))return;
        JSONObject cfg=read(c,id);
        set(cfg,"deck",(cfg.optInt("deck")+1)%3);
        save(c,id,cfg);
    }

    static void update(Context c,int id,JSONObject cfg) {
        AppWidgetManager.getInstance(c).updateAppWidget(id,new Panel(c,id,cfg).render());
    }

    static String request(JSONObject cfg,int index) {
        if(index<0 || index>=slots(cfg.optInt("layout")))return "";
        return str(arr(cfg,"items").optJSONObject(index),"prompt");
    }

    static void reply(Context c,int id,String message) {
        if(id<=0 || message.isEmpty() || !owns(c,id))return;
        JSONObject cfg=read(c,id);
        if(cfg.optInt("layout")!=3 || !cfg.optBoolean("preview"))return;
        set(cfg,"reply",message.substring(0,Math.min(100,message.length())).replace('\n',' '));
        save(c,id,cfg);
    }

    static final int MIN_FONT=80, MAX_FONT=130, FONT_STEP=10;

    static int fontPercent(JSONObject cfg) {
        int percent=cfg.optInt("fontPercent",100);
        return percent>=MIN_FONT && percent<=MAX_FONT && percent%FONT_STEP==0 ? percent : 100;
    }

    static final class Panel {
        final Context c;
        final String pkg;
        final int id,layout,font;
        final JSONObject cfg;
        final Appearance t;
        Panel(Context context,int widgetId,JSONObject data) {
            c=context; pkg=c.getPackageName(); id=widgetId; cfg=data;
            font=fontPercent(cfg);
            layout=cfg.optInt("layout"); t=new Appearance(c);
        }

        PendingIntent tap(int index) {
            boolean next=index==-3,edit=index==-2;
            Intent i=new Intent(c,next?RequestWidget.class:edit?WidgetSettings.class:MainActivity.class)
                    .setAction(next?NEXT:edit?AppWidgetManager.ACTION_APPWIDGET_CONFIGURE:OPEN)
                    .setData(Uri.parse("marui-widget://request/"+id+"/"+index))
                    .putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,id)
                    .putExtra("slot",index);
            int flags=PendingIntent.FLAG_UPDATE_CURRENT|PendingIntent.FLAG_IMMUTABLE;
            if(next)return PendingIntent.getBroadcast(c,0,i,flags);
            if(!edit)i.addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP|Intent.FLAG_ACTIVITY_SINGLE_TOP);
            return PendingIntent.getActivity(c,0,i,flags);
        }

        void size(RemoteViews views,int viewId,int baseSp) {
            views.setTextViewTextSize(viewId,android.util.TypedValue.COMPLEX_UNIT_SP,baseSp*font/100f);
        }

        RemoteViews cell(String icon,String label,String detail,int bg,int fg,int action,boolean round) {
            RemoteViews v=new RemoteViews(pkg,R.layout.widget_cell);
            if(round)v.setImageViewResource(R.id.cell_background,R.drawable.widget_round_24);
            v.setInt(R.id.cell_background,"setColorFilter",bg);
            v.setTextViewText(R.id.cell_icon,icon);
            v.setTextViewText(R.id.cell_label,label);
            v.setTextViewText(R.id.cell_detail,detail);
            v.setViewVisibility(R.id.cell_icon,icon.isEmpty()?View.GONE:View.VISIBLE);
            v.setViewVisibility(R.id.cell_detail,detail.isEmpty()?View.GONE:View.VISIBLE);
            v.setViewVisibility(R.id.cell_send,action==-1?View.VISIBLE:View.GONE);
            v.setViewVisibility(R.id.send_circle,action==-1?View.VISIBLE:View.GONE);
            v.setInt(R.id.send_circle,"setColorFilter",t.primary);
            v.setTextColor(R.id.cell_send,t.primaryContrast);
            int labelSp=action<0 || layout==2 ? 11 : 12;
            size(v,R.id.cell_icon,12);
            size(v,R.id.cell_detail,10);
            if(layout==0 && action==0) {
                labelSp=14;
                v.setViewPadding(R.id.cell_icon,0,0,0,t.dp(10));
                v.setInt(R.id.cell_label,"setMaxLines",2);
            }
            v.setTextColor(R.id.cell_icon,fg);
            v.setTextColor(R.id.cell_label,fg);
            v.setTextColor(R.id.cell_detail,fg);
            size(v,R.id.cell_label,labelSp);
            if(action==-2 || action==-3 || action==-4 && icon.isEmpty() || layout==2 && action>=0)
                v.setInt(R.id.cell_label,"setGravity",Gravity.CENTER);
            if(action!=-4)v.setOnClickPendingIntent(R.id.widget_cell,tap(action));
            return v;
        }

        RemoteViews button(int i) {
            JSONObject item=arr(cfg,"items").optJSONObject(i);
            boolean empty=request(cfg,i).isEmpty();
            String icon=empty?"＋":str(item,"icon","✨");
            String title=empty?"요청 추가":str(item,"label");
            int target=empty?-2:i;
            if(layout==0 && i==0)
                return cell(icon+"     1순위",title,empty?"위젯 설정":"새 대화에서 확인",t.primary,t.primaryContrast,target,false);
            boolean accent=i==1&&(layout==0||layout==2),first=i==0&&layout==2;
            boolean inline=layout>=2;
            RemoteViews tile=cell(inline?"":icon,inline?icon+" "+title:title,"",
                    accent?t.secondarySoft:first?t.primarySoft:t.bgBase,
                    accent?t.secondarySoftReadable:first?t.approvalEmphasis:t.textMain,target,layout==2);
            if(layout==2) {
                // Insets leave an 8dp gap without shrinking the clickable cell.
                tile.setViewPadding(R.id.widget_cell,t.dp(4),t.dp(5),t.dp(4),t.dp(3));
                tile.setViewPadding(R.id.cell_line,t.dp(4),0,t.dp(4),0);
            }
            return tile;
        }

        RemoteViews group(boolean row,RemoteViews... children) {
            RemoteViews v=new RemoteViews(pkg,row?R.layout.widget_horizontal:R.layout.widget_vertical);
            v.removeAllViews(R.id.widget_container);
            for(RemoteViews child:children)v.addView(R.id.widget_container,child);
            return v;
        }

        RemoteViews render() {
            RemoteViews root=new RemoteViews(pkg,R.layout.widget_panel);
            root.setInt(R.id.widget_background,"setColorFilter",t.bgSurface);
            if(layout==2)root.setInt(R.id.widget_background,"setImageAlpha",235);
            else root.setInt(R.id.widget_background,"setImageAlpha",255);
            root.setTextViewText(R.id.widget_title,"마루이 AI");
            size(root,R.id.widget_title,13);
            root.setTextColor(R.id.widget_title,t.textMain);
            root.setOnClickPendingIntent(R.id.widget_title,tap(-1));
            int deck=cfg.optInt("deck");
            root.setViewPadding(R.id.widget_status,layout==1?0:t.dp(font>100?24:42),0,0,0);
            String status=layout==1?str(cfg,"deck"+deck,DECKS[deck])+" "+(deck+1)+"/3 ↻":"대기 중";
            for(int part:new int[]{R.id.widget_status,R.id.widget_edit,R.id.widget_body})root.removeAllViews(part);
            root.addView(R.id.widget_status,cell("",status,"",t.secondarySoft,t.secondarySoftReadable,layout==1?-3:-4,true));
            RemoteViews edit=cell("","✎","",t.bgSubtle,t.textMain,-2,true);
            edit.setContentDescription(R.id.widget_cell,"위젯 설정");
            root.addView(R.id.widget_edit,edit);
            RemoteViews input=cell("",layout==3?"메시지 입력":"마루이에게 바로 묻기…","",t.bgBase,t.textMuted,-1,true);
            // Leave room for the 24dp arrow even at the minimum widget height.
            if(layout==2)input.setViewPadding(R.id.widget_cell,t.dp(4),0,t.dp(4),t.dp(3));
            int body=R.id.widget_body;
            if(layout==0) {
                root.addView(body,group(true,group(false,button(0)),group(false,group(true,input),
                        group(true,group(false,button(1)),group(false,button(2))))));
            } else if(layout==3) {
                String msg=cfg.optBoolean("preview")?str(cfg,"reply","아직 응답이 없어요"):"미리보기 꺼짐";
                RemoteViews result=cell("최근 응답",msg,"",t.bgBase,t.textMain,-4,false);
                result.setInt(R.id.cell_label,"setMaxLines",2);
                result.setTextColor(R.id.cell_icon,t.secondaryReadable);
                root.addView(body,group(true,group(false,group(true,result),group(true,input)),
                        group(false,group(true,button(0)),group(true,button(1)),group(true,button(2)))));
            } else {
                root.addView(body,group(true,input));
                int i=layout==1?3*deck:0;
                root.addView(body,group(true,group(false,button(i)),group(false,button(i+1)),group(false,button(i+2))));
                if(layout==2)root.addView(body,group(true,group(false,button(3)),group(false,button(4))));
            }
            return root;
        }
    }
}
