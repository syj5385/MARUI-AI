package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.*;
import android.text.TextUtils;
import android.view.*;
import android.widget.*;
import androidx.core.graphics.ColorUtils;
import androidx.recyclerview.widget.RecyclerView;
import org.json.*;

/** The adapter keeps the chronological turns. Only the presentation groups replies. */
final class IntentTimeline {
    static final String KEY = "marui-chat-style";

    static boolean active(Appearance t) {
        return "intent".equals(t.prefs.getString(KEY, "original"));
    }

    static void reset(MessageLayout row) {
        LinearLayout pin = row.findViewById(R.id.intentHeader);
        pin.removeAllViews();
        pin.setTranslationY(0);
        pin.setVisibility(View.GONE);
        row.<LinearLayout>findViewById(R.id.intentChildren).removeAllViews();
        row.restoreAnswer();
        row.findViewById(R.id.intentAsk).setVisibility(View.GONE);
        row.rail = null;
    }

    static void pin(RecyclerView list) {
        for (int i = 0; i < list.getChildCount(); i++)
            if (list.getChildAt(i) instanceof MessageLayout row) row.pinHeader();
    }

    private static TextView text(Chat c, String value, float scale, int color) {
        TextView v = new TextView(c.a);
        v.setText(value);
        v.setTextSize(c.a.theme.font * scale);
        v.setTextColor(color);
        v.setTypeface(c.a.theme.face, Typeface.BOLD);
        v.setGravity(Gravity.CENTER_VERTICAL);
        return v;
    }

    private static String symbol(String icon) {
        return switch (icon) {
            case "calendar" -> "▦";
            case "home" -> "⌂";
            case "money" -> "₩";
            case "document" -> "▤";
            case "code" -> "〈〉";
            case "weather" -> "☀︎";
            case "travel" -> "✈︎";
            case "search" -> "⚲";
            default -> "◫";
        };
    }

    static void bind(Chat c, MessageLayout row, JSONObject turn, String input) {
        Appearance t = c.a.theme;
        String id = str(turn, "turn_id");
        String key = "intent:" + id;
        JSONObject chip = child(turn, "intent_chip");
        String label = str(chip, "title", input.replace('\n',' ').trim());
        LinearLayout pin = row.findViewById(R.id.intentHeader);
        pin.setVisibility(View.VISIBLE);
        pin.setBackgroundColor(t.bgBase);
        pin.setPadding(0,t.dp(5),0,t.dp(5));
        LinearLayout card = new LinearLayout(c.a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(t.shape(t.secondarySoft, 17, false));
        card.setPadding(t.dp(7),t.dp(3),t.dp(12),t.dp(6));
        pin.addView(card,-1,-2);
        LinearLayout line = new LinearLayout(c.a);
        line.setGravity(Gravity.CENTER_VERTICAL);
        card.addView(line,-1,-2);
        TextView mark = text(c,"",1,t.primaryContrast);
        mark.setGravity(Gravity.CENTER);
        mark.setClickable(true); // consume taps without toggling
        mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        line.addView(mark,t.dp(22),t.dp(22));
        TextView title = text(c,"",1.04f,t.secondarySoftReadable);
        title.setPadding(t.dp(7),0,t.dp(5),0);
        title.setMinHeight(t.dp(42));
        title.setMaxLines(2);
        title.setEllipsize(TextUtils.TruncateAt.END);
        line.addView(title,-2,-2);
        String stamp = Transcript.time(str(turn,"created_at"));
        TextView time = text(c,stamp.substring(Math.max(0,stamp.length()-5)),.78f,t.secondarySoftReadable);
        time.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);
        time.setMinHeight(t.dp(42));
        time.setMinWidth(t.dp(46));
        line.addView(time,new LinearLayout.LayoutParams(0,-2,1));
        // Reserve room for time even when the title needs two lines.
        line.addOnLayoutChangeListener((v,l,y,r,b,ol,oy,or,ob)->{
            int width = Math.max(t.dp(50),r-l-t.dp(80));
            if (title.getMaxWidth()!=width) title.setMaxWidth(width);
        });
        JSONArray keywords = arr(chip,"keywords");
        if (keywords.length()>0) card.addView(new Tags(c,keywords),-1,-2);
        View raw = row.findViewById(R.id.user), photos = row.findViewById(R.id.userPhotos);
        boolean hasPhotos = photos.getVisibility()==View.VISIBLE;

        TextView ask = row.findViewById(R.id.intentAsk);
        ask.setVisibility("completed".equals(str(turn,"status")) && !RunWatcher.pending(turn) && str(turn,"intent_parent").isEmpty() ? View.VISIBLE : View.GONE);
        ask.setText("↳ 이어서 묻기");
        ask.setTextColor(t.approvalAction);
        ask.setOnClickListener(v -> c.intentReply(id, label.length() > 38 ? label.substring(0,38)+"…" : label));
        boolean protectedInput = Approvals.count(turn) > 0;
        for (JSONObject childTurn : c.transcript.items) {
            if (!id.equals(str(childTurn, "intent_parent"))) continue;
            for (JSONObject file : rows(child(childTurn, "message"), "attachments"))
                if ("secure-input.marui.json".equals(str(file, "name"))) protectedInput = true;
        }
        for(JSONObject file: rows(child(turn,"message"), "attachments"))
            if ("secure-input.marui.json".equals(str(file,"name"))) protectedInput = true;
        if (protectedInput) c.a.account.edit().remove(key+":fold").apply();
        Runnable refresh = () -> {
            boolean opened = c.a.account.getBoolean(key+":raw",false);
            boolean folded = c.a.account.getBoolean(key+":fold",false) && !RunWatcher.pending(turn);
            title.setText(symbol(str(chip,"icon"))+"  "+label+(opened?"  ⌃":"  ⌄"));
            title.setContentDescription(label+(opened?" 원문 접기":" 원문 펼치기"));
            raw.setVisibility(opened?View.VISIBLE:View.GONE);
            photos.setVisibility(opened && hasPhotos?View.VISIBLE:View.GONE);
            row.showAnswer(!folded,t.dp(33));
            mark.setText(folded?"＋":"−");
            mark.setTextColor(folded?t.approvalAction:t.primaryContrast);
            mark.setBackground(t.shape(folded?t.bgSurface:t.primary,12,false));
            card.setContentDescription(stamp+(folded?" AI 답변 펼치기":" AI 답변 접기"));
            pin.setPadding(0,t.dp(5),0,t.dp(folded?15:5));
        };
        title.setOnClickListener(v->{
            c.a.account.edit().putBoolean(key+":raw",raw.getVisibility()!=View.VISIBLE).apply();
            refresh.run();
        });
        card.setOnClickListener(v->{
            if (RunWatcher.pending(turn)) return;
            boolean sticky = pin.getTranslationY()>0;
            c.a.account.edit().putBoolean(key+":fold",!row.hiddenAnswer).apply();
            refresh.run();
            int pos = c.transcript.find(id);
            if (sticky && pos>=0) c.history.keepPosition(pos,0);
        });
        row.rail = t;
        row.captureAnswer();
        refresh.run();
    }

    private static class Tags extends ViewGroup {
        Tags(Chat c, JSONArray tags) {
            super(c.a);
            Appearance t = c.a.theme;
            int[] colors = {t.primary,0xff4487db,t.secondary,0xff9661cb,0xff16a392};
            for(int i=0;i<Math.min(tags.length(),5);i++){
                int hue=colors[i];
                if(i==1||i==3||i==4) hue=ColorUtils.blendARGB(hue,i==3?t.secondary:t.primary,.18f);
                int bg=ColorUtils.blendARGB(t.bgSurface,hue,t.dark?.32f:.23f);
                TextView tag=text(c,tags.optString(i),.8f,Appearance.readable(hue,bg,t.textMain));
                tag.setPadding(t.dp(8),t.dp(3),t.dp(8),t.dp(3));
                tag.setBackground(t.shape(bg,8,false));
                addView(tag,-2,-2);
            }
            setPadding(t.dp(28),0,0,t.dp(5));
        }
        @Override protected void onMeasure(int w,int h){
            int width=MeasureSpec.getSize(w);
            for(int i=0;i<getChildCount();i++) measureChild(getChildAt(i),w,h);
            setMeasuredDimension(width,arrange(width,false));
        }
        @Override protected void onLayout(boolean changed,int l,int t,int r,int b){
            arrange(r-l,true);
        }
        private int arrange(int width,boolean layout){
            int y=0,gap=getPaddingBottom();
            for(int i=0;i<getChildCount();){
                int start=i,used=0,height=0;
                while(i<getChildCount()){
                    View v=getChildAt(i);
                    if(i>start && used+v.getMeasuredWidth()>width-getPaddingLeft()) break;
                    used+=v.getMeasuredWidth()+gap;
                    height=Math.max(height,v.getMeasuredHeight());
                    i++;
                }
                int x=width-used+gap;
                for(int j=start;layout && j<i;j++){
                    View v=getChildAt(j);
                    v.layout(x,y,x+v.getMeasuredWidth(),y+v.getMeasuredHeight());
                    x+=v.getMeasuredWidth()+gap;
                }
                y+=height+gap;
            }
            return y;
        }
    }
}
