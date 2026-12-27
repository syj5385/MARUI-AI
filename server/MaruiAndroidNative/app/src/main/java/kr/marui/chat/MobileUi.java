package kr.marui.chat;

import android.graphics.Typeface;
import android.text.*;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.function.*;

/** Theme-aware controls shared by the device-only settings pages. */
final class MobileUi {
    final Page p;
    final MainActivity a;
    final Appearance t;
    MobileUi(Page page) {
        p=page; a=p.a; t=p.t;
        p.page.<TextView>findViewById(R.id.pageTitle).setGravity(Gravity.CENTER);
    }

    static LinearLayout.LayoutParams weight() { return new LinearLayout.LayoutParams(0,-2,1); }

    LinearLayout box(LinearLayout parent,boolean horizontal,int padding) {
        LinearLayout v=new LinearLayout(a);
        v.setOrientation(horizontal?LinearLayout.HORIZONTAL:LinearLayout.VERTICAL);
        if(horizontal) v.setGravity(Gravity.CENTER_VERTICAL);
        int x=t.dp(padding);
        v.setPadding(x,x,x,x);
        parent.addView(v,new LinearLayout.LayoutParams(-1,-2));
        return v;
    }

    TextView text(LinearLayout parent,String label,boolean small) {
        TextView v=new TextView(a);
        v.setText(label);
        v.setTypeface(t.face,small?Typeface.NORMAL:Typeface.BOLD);
        v.setTextSize(Math.max(12,t.font*(small?.8f:.94f)));
        v.setTextColor(small?t.textMuted:t.textMain);
        v.setGravity(parent.getGravity() & Gravity.HORIZONTAL_GRAVITY_MASK);
        v.setFontFeatureSettings("tnum");
        parent.addView(v);
        return v;
    }

    LinearLayout group(String title) {
        if(!title.isEmpty()) {
            TextView v=text(p.body,title,true);
            v.setPadding(t.dp(4),0,0,t.dp(7));
            v.setTypeface(t.face,Typeface.BOLD);
        }
        return p.cardList();
    }

    void note(String title,String body) {
        LinearLayout v=group("");
        v.setPadding(t.dp(16),t.dp(13),t.dp(14),t.dp(13));
        v.setBackground(title.isEmpty()?t.shape(t.bgSubtle,14,true):t.accentLeftCard(t.secondarySoft,t.secondary,16));
        if(!title.isEmpty()) text(v,title,false).setPadding(0,0,0,t.dp(4));
        TextView msg=text(v,body,true);
        msg.setTextColor(title.isEmpty()?t.textMuted:t.textMain);
        msg.setLineSpacing(0,1.12f);
    }

    LinearLayout row(LinearLayout parent,String label,String detail) {
        LinearLayout v=(LinearLayout)p.cardRow(parent,label,detail,"",false,null);
        v.setMinimumHeight(t.dp(56));
        v.<TextView>findViewById(R.id.label).setTextSize(t.font*.94f);
        return v;
    }

    Switch toggle(LinearLayout parent,String label,boolean checked,Consumer<Boolean> change) {
        LinearLayout row=row(parent,label,"");
        if(label.endsWith("삭제")) row.addView(p.dangerBadge("주의"));
        Switch v=switchView(row,label,checked,change);
        row.setOnClickListener(view->v.performClick());
        return v;
    }

    Switch switchView(LinearLayout row,String label,boolean checked,Consumer<Boolean> change) {
        Switch v=(Switch)a.getLayoutInflater().inflate(R.layout.item_switch,row,false);
        v.setLayoutParams(new LinearLayout.LayoutParams(-2,-2));
        v.setContentDescription(label);
        v.setChecked(checked);
        v.setMinHeight(t.dp(48));
        v.setMinWidth(t.dp(48));
        t.paint(v);
        v.jumpDrawablesToCurrentState();
        if(change!=null) v.setOnCheckedChangeListener((b,on)->change.accept(on));
        row.addView(v);
        return v;
    }

    EditText field(LinearLayout parent,String label,String hint,String value,int max) {
        LinearLayout section=box(parent,false,12);
        if(!label.isEmpty()) text(section,label,true).setPadding(0,0,0,t.dp(6));
        EditText e=(EditText)a.getLayoutInflater().inflate(R.layout.item_input,section,false);
        e.setContentDescription(label.isEmpty()?hint:label);
        e.setFilters(new InputFilter[]{new InputFilter.LengthFilter(max)});
        e.setSaveEnabled(false);
        e.setText(value);
        e.setHint(hint);
        section.addView(e);
        t.paint(e);
        e.setTextSize(t.font*.9f);
        e.setHintTextColor(t.textMuted);
        return e;
    }

    static void conditional(Switch all,EditText e,Consumer<Boolean> change) {
        View field=(View)e.getParent();
        field.setVisibility(all.isChecked()?View.GONE:View.VISIBLE);
        all.setOnCheckedChangeListener((b,on)->{
            if(change!=null)change.accept(on);
            if(on) e.clearFocus();
            field.setVisibility(on?View.GONE:View.VISIBLE);
            if(!on) {field.setAlpha(0); field.animate().alpha(1).setDuration(150).start();}
        });
    }

    Button action(String title,String style,Runnable onClick) {
        LinearLayout bar=p.footer;
        bar.setBackground(t.strokeShape(t.bgSurface,0,t.border));
        bar.setPadding(t.dp(16),t.dp(11),t.dp(16),t.dp(14));
        Button b=p.action(title,onClick);
        LinearLayout.LayoutParams lp=weight();
        if(bar.getChildCount()>1) lp.setMarginStart(t.dp(8));
        b.setLayoutParams(lp);
        b.setTag(style);
        t.paint(b);
        b.setMinHeight(t.dp(48));
        b.setMinimumHeight(t.dp(48));
        b.setPadding(t.dp(5),t.dp(6),t.dp(5),t.dp(6));
        b.setTextSize(t.font*.91f);
        b.setTypeface(t.face,Typeface.BOLD);
        return b;
    }

    void save(Runnable click) { action("저장","primary",click); }

    void chips(LinearLayout parent,List<String> labels,Consumer<String> click) {
        HorizontalScrollView scroll=new HorizontalScrollView(a);
        scroll.setHorizontalScrollBarEnabled(false);
        LinearLayout line=new LinearLayout(a);
        scroll.addView(line);
        parent.addView(scroll,new LinearLayout.LayoutParams(parent.getOrientation()==LinearLayout.HORIZONTAL?-2:-1,-2));
        for(String label:labels) {
            Button b=p.action(line,label,()->click.accept(label));
            b.setTag("pill-surface");
            b.setAllCaps(false);
            t.paint(b);
            b.setTextSize(t.font*.8f);
            b.setMinWidth(0);
            b.setMinimumWidth(0);
            b.setMinHeight(t.dp(36));
            b.setMinimumHeight(t.dp(36));
            b.setPadding(t.dp(10),0,t.dp(10),0);
            ((LinearLayout.LayoutParams)b.getLayoutParams()).setMarginEnd(t.dp(6));
        }
    }

    void confirmDelete(String question,Runnable yes) {
        Page sheet=new Page(a,"삭제 확인",Page.Size.SHEET);
        MobileUi ui=new MobileUi(sheet);
        ui.note("",question+" 이 기기의 모든 키에서 사라지며 복구할 수 없습니다.");
        ui.action("취소","btn-outline",sheet::close);
        ui.action("삭제","danger-btn",()->{sheet.close();yes.run();});
    }

    void privacy(LinearLayout group,String label,int initial,IntConsumer apply) {
        if(group.getChildCount()>0) p.divider(group);
        LinearLayout section=box(group,false,14);
        LinearLayout head=box(section,true,0);
        text(head,label,false).setLayoutParams(weight());
        TextView state=p.badge("",false);
        head.addView(state);
        head.setPadding(0,0,0,t.dp(10));
        LinearLayout line=box(section,true,3);
        line.setBackground(t.shape(t.bgSubtle,10,true));
        // Keep the existing fourth policy accessible without converting stored values.
        int[] modes={0,1,3};
        Button[] buttons=new Button[3];
        IntConsumer select=mode->{
            state.setText(MobilePolicy.MODES.get(mode)+" ▾");
            state.setTag(mode==0?"badge-danger":mode==3?"badge-pri":"badge-sec");
            t.paint(state);
            for(int i=0;i<3;i++) {
                Button b=buttons[i];
                boolean active=modes[i]==mode;
                b.setSelected(active);
                b.setBackground(t.shape(!active?t.bgSubtle:i==0?t.dangerSoft:i==1?t.secondarySoft:t.primarySoft,8,false));
                b.setTextColor(!active?t.textMuted:i==0?t.danger:i==1?t.secondarySoftReadable:t.approvalEmphasis);
            }
            apply.accept(mode);
        };
        for(int i=0;i<3;i++) {
            int mode=modes[i];
            Button b=buttons[i]=p.action(line,MobilePolicy.MODES.get(mode),()->select.accept(mode));
            b.setLayoutParams(weight());
            b.setPadding(0,0,0,0);
            b.setMinHeight(t.dp(40));
            b.setTextSize(t.font*.78f);
        }
        state.setOnClickListener(v->{
            Page sheet=new Page(a,label,Page.Size.SHEET);
            for(int i=0;i<MobilePolicy.MODES.size();i++) {
                int mode=i;
                sheet.row(MobilePolicy.MODES.get(i),()->{select.accept(mode);sheet.close();});
            }
        });
        select.accept(initial);
    }
}
