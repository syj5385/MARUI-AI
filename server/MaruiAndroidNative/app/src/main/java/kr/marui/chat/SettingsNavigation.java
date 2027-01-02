package kr.marui.chat;

import android.app.Dialog;
import android.view.*;
import android.widget.*;

/** Reuse the settings list and the active page when a fold changes the window size. */
final class SettingsNavigation {
    private final Page menu;
    private final ScrollView scroll;
    private final LinearLayout menuPanel;
    private final int scrollIndex;
    private final ViewGroup.LayoutParams scrollParams;
    private Page detail;
    private View first, selected;
    private LinearLayout rail;
    private View divider;

    SettingsNavigation(Page menu) {
        this.menu=menu;
        menu.navigation=this;
        menuPanel=(LinearLayout)menu.page;
        scroll=menuPanel.findViewById(R.id.scroll);
        scrollIndex=menuPanel.indexOfChild(scroll);
        scrollParams=scroll.getLayoutParams();
    }

    static boolean split(int width,int height) {
        return width>640 || width>=600 && height>=480;
    }

    void row(LinearLayout card,String title,Runnable open) {
        View row=menu.cardRow(card,title,open);
        if(first==null)first=row;
        row.setOnClickListener(v->select(row,open));
    }

    void start() {
        var config=menu.a.getResources().getConfiguration();
        if(split(config.screenWidthDp,config.screenHeightDp) && menu.open() && detail==null && first!=null)
            first.performClick();
    }

    private void select(View row,Runnable open) {
        if(detail!=null && detail.open() && (detail.saving || selected==row))return;
        if(detail!=null) {
            Page old=detail;
            restore();
            old.close();
        }
        int count=menu.a.dialogs.size();
        open.run();
        if(menu.a.dialogs.size()<=count)return;
        Dialog dialog=menu.a.dialogs.get(count);
        View panel=dialog.findViewById(R.id.page);
        if(panel==null)return;
        detail=(Page)panel.getTag(R.id.page);
        selected=row;
        detail.navigation=this;
        panel.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            public void onViewAttachedToWindow(View v) {}
            public void onViewDetachedFromWindow(View v) {
                if(detail==null || detail.page!=v)return;
                boolean both=rail!=null && rail.getVisibility()==View.VISIBLE;
                restore();
                if(both)menu.close();
            }
        });
        Page.resize(menu.a,dialog);
    }

    private void restore() {
        if(rail!=null) {
            rail.removeView(scroll);
            scroll.setId(R.id.scroll);
            menu.body.setId(R.id.body);
            menuPanel.addView(scroll,scrollIndex,scrollParams);
            rail=null;
            divider=null;
        }
        selected.setTag(null);
        selected.setBackground(null);
        selected.setSelected(false);
        detail.navigation=null;
        detail=null;
    }

    private void attach() {
        LinearLayout panel=(LinearLayout)detail.page;
        LinearLayout content=new LinearLayout(menu.a);
        content.setOrientation(LinearLayout.VERTICAL);
        while(panel.getChildCount()>0) {
            View child=panel.getChildAt(0);
            panel.removeViewAt(0);
            content.addView(child);
        }
        panel.setOrientation(LinearLayout.HORIZONTAL);
        rail=new LinearLayout(menu.a);
        rail.setOrientation(LinearLayout.VERTICAL);
        TextView title=new TextView(menu.a);
        title.setText("설정");
        title.setTag("heading");
        title.setGravity(Gravity.CENTER_VERTICAL);
        title.setPadding(menu.t.dp(16),0,0,0);
        rail.addView(title,new LinearLayout.LayoutParams(-1,menu.t.dp(52)));
        View line=new View(menu.a);
        line.setTag("line");
        rail.addView(line,new LinearLayout.LayoutParams(-1,menu.t.dp(1)));
        menuPanel.removeView(scroll);
        // Keep findViewById on the active dialog scoped to the detail controls.
        scroll.setId(View.NO_ID);
        menu.body.setId(View.NO_ID);
        rail.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        panel.addView(rail,new LinearLayout.LayoutParams(0,-1));
        divider=new View(menu.a);
        divider.setTag("line");
        panel.addView(divider,new LinearLayout.LayoutParams(menu.t.dp(1),-1));
        panel.addView(content,new LinearLayout.LayoutParams(0,-1,1));
        selected.setTag("active");
        selected.setSelected(true);
        menu.t.paint(rail);
        menu.t.paint(divider);
    }

    boolean resize(Page owner,int width,int height) {
        boolean wide=split(width,height);
        if(owner==menu) {
            if(wide && detail==null)menu.page.post(this::start);
            return false;
        }
        if(wide && rail==null)attach();
        if(rail==null)return false;
        rail.getLayoutParams().width=menu.t.dp(Math.min(264,Math.max(212,width/3)));
        rail.setVisibility(wide?View.VISIBLE:View.GONE);
        divider.setVisibility(rail.getVisibility());
        detail.page.findViewById(R.id.back).setVisibility(wide?View.GONE:View.VISIBLE);
        detail.page.findViewById(R.id.pageTitle).setPadding(wide?menu.t.dp(16):0,0,0,0);
        return wide;
    }
}
