package kr.marui.chat;

import static kr.marui.chat.Json.*;
import android.app.Activity;
import android.appwidget.AppWidgetManager;
import android.content.Intent;
import android.graphics.Typeface;
import android.os.Bundle;
import android.view.*;
import android.widget.*;
import androidx.core.view.*;
import org.json.*;

/** Launcher configuration is independent for each widget instance. */
public final class WidgetSettings extends Activity {
    private int id,layout;
    private Appearance t;
    private JSONObject cfg;
    private LinearLayout form;
    private ScrollView scroll;
    private final EditText[] labels=new EditText[9], prompts=new EditText[9], icons=new EditText[9], decks=new EditText[3];
    private final LinearLayout[] cards=new LinearLayout[9];
    private final Button[] choices=new Button[4];
    private Switch preview;
    private FrameLayout sample;
    private final Runnable previewUpdate=this::draw;

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        setResult(RESULT_CANCELED);
        id=getIntent().getIntExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,0);
        if(!RequestWidget.owns(this,id)){finish();return;}
        cfg=RequestWidget.read(this,id);
        if(state!=null) {
            try {cfg=new JSONObject(state.getString("draft","{}"));} catch(JSONException ignored){}
        }
        layout=cfg.optInt("layout");
        t=new Appearance(this);
        t.window(getWindow());
        LinearLayout root=new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(t.bgBase);
        setContentView(root);
        WindowCompat.setDecorFitsSystemWindows(getWindow(),false);
        ViewCompat.setOnApplyWindowInsetsListener(root,(v,insets)->{
            var bars=insets.getInsets(WindowInsetsCompat.Type.systemBars()|WindowInsetsCompat.Type.ime());
            v.setPadding(bars.left+t.dp(16),bars.top+t.dp(10),bars.right+t.dp(16),bars.bottom+t.dp(10));
            return insets;
        });
        heading(root,"마루이 위젯 설정");
        scroll=new ScrollView(this);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1));
        form=new LinearLayout(this);
        form.setOrientation(LinearLayout.VERTICAL);
        scroll.addView(form);
        sample=new FrameLayout(this);
        form.addView(sample,new LinearLayout.LayoutParams(-1,t.dp(190)));
        for(int i=0;i<4;i++) {
            if(i%2==0) form.addView(new LinearLayout(this));
            int position=i;
            choices[i]=button((LinearLayout)form.getChildAt(form.getChildCount()-1),RequestWidget.LAYOUTS[i],()->select(position));
        }
        fontControl();
        TextView note=heading(form,"버튼을 누르면 새 대화에 요청을 채웁니다. 내용을 확인한 뒤 직접 전송하세요.");
        note.setTextSize(14);
        note.setTextColor(t.textMuted);
        preview=new Switch(this);
        preview.setText("위젯으로 시작한 요청의 답변을 홈 화면에 표시");
        preview.setChecked(cfg.optBoolean("preview"));
        preview.setMinHeight(t.dp(52));
        t.paint(preview);
        form.addView(preview);
        for(int i=0;i<9;i++) {
            if(i%3==0) {
                int d=i/3;
                decks[d]=field(form,"덱 "+(d+1)+" 이름",str(cfg,"deck"+d,RequestWidget.DECKS[d]),12);
            }
            JSONObject item=arr(cfg,"items").optJSONObject(i);
            LinearLayout card=cards[i]=new LinearLayout(this);
            card.setOrientation(LinearLayout.VERTICAL);
            card.setPadding(t.dp(12),0,t.dp(12),t.dp(10));
            card.setBackground(t.shape(t.bgSurface,16,true));
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);
            lp.bottomMargin=t.dp(12);
            form.addView(card,lp);
            LinearLayout row=new LinearLayout(this);
            row.setGravity(Gravity.CENTER_VERTICAL);
            card.addView(row);
            heading(row,"버튼 "+(i+1)).setLayoutParams(new LinearLayout.LayoutParams(0,-2,2));
            int index=i;
            button(row,"비우기",()->{labels[index].setText("");prompts[index].setText("");icons[index].setText("");draw();});
            LinearLayout title=new LinearLayout(this);
            card.addView(title);
            icons[i]=field(title,"아이콘",str(item,"icon"),12);
            LinearLayout.LayoutParams iconSize=new LinearLayout.LayoutParams(t.dp(80),-2);
            iconSize.setMarginEnd(t.dp(6));
            icons[i].setLayoutParams(iconSize);
            labels[i]=field(title,"버튼 이름",str(item,"label"),60);
            labels[i].setLayoutParams(new LinearLayout.LayoutParams(0,-2,1));
            prompts[i]=field(card,"요청 내용",str(item,"prompt"),1000);
            ((LinearLayout.LayoutParams)prompts[i].getLayoutParams()).topMargin=t.dp(6);
            prompts[i].setMinLines(2);
            prompts[i].setGravity(Gravity.TOP);
        }
        LinearLayout footer=new LinearLayout(this);
        root.addView(footer);
        button(footer,"취소",this::finish);
        Button save=button(footer,"저장",this::save);
        save.setTag("primary");
        t.paint(save);
        preview.setOnCheckedChangeListener((v,on)->draw());
        select(layout);
    }

    private void fontControl() {
        LinearLayout row=new LinearLayout(this);
        row.setGravity(Gravity.CENTER_VERTICAL);
        form.addView(row);
        TextView label=heading(row,"위젯 글자 크기");
        label.setLayoutParams(new LinearLayout.LayoutParams(0,-2,2));
        SeekBar slider=new SeekBar(this);
        slider.setTag("widget-font");
        slider.setContentDescription("위젯 글자 크기");
        slider.setMax((RequestWidget.MAX_FONT-RequestWidget.MIN_FONT)/RequestWidget.FONT_STEP);
        int initial=RequestWidget.fontPercent(cfg);
        slider.setProgress((initial-RequestWidget.MIN_FONT)/RequestWidget.FONT_STEP);
        slider.setMinimumHeight(t.dp(44));
        slider.setKeyProgressIncrement(1);
        t.paint(slider);
        form.addView(slider,new LinearLayout.LayoutParams(-1,-2));
        button(row,"기본값",()->slider.setProgress((100-RequestWidget.MIN_FONT)/RequestWidget.FONT_STEP));
        label.setText("위젯 글자 크기  "+initial+"%");
        slider.setOnSeekBarChangeListener(new SeekBar.OnSeekBarChangeListener() {
            public void onProgressChanged(SeekBar bar,int progress,boolean fromUser) {
                int percent=RequestWidget.MIN_FONT+progress*RequestWidget.FONT_STEP;
                set(cfg,"fontPercent",percent);
                label.setText("위젯 글자 크기  "+percent+"%");
                draw();
            }
            public void onStartTrackingTouch(SeekBar bar) {}
            public void onStopTrackingTouch(SeekBar bar) {}
        });
    }

    private TextView heading(LinearLayout parent,String title) {
        TextView v=new TextView(this);
        v.setText(title); v.setTextColor(t.textMain); v.setTextSize(17);
        v.setTypeface(t.face,Typeface.BOLD);
        v.setPadding(0,t.dp(10),0,t.dp(12));
        parent.addView(v);
        return v;
    }

    private Button button(LinearLayout parent,String title,Runnable click) {
        Button v=new Button(this);
        v.setText(title);v.setAllCaps(false);v.setTag("btn-outline");
        v.setOnClickListener(b->click.run());
        LinearLayout.LayoutParams lp=MobileUi.weight();
        lp.setMargins(t.dp(2),t.dp(3),t.dp(2),t.dp(3));
        parent.addView(v,lp);
        t.paint(v);
        v.setMinHeight(t.dp(48));
        v.setTextSize(14);
        return v;
    }

    private EditText field(LinearLayout parent,String hint,String value,int max) {
        EditText e=(EditText)getLayoutInflater().inflate(R.layout.item_input,parent,false);
        e.setFilters(new android.text.InputFilter[]{new android.text.InputFilter.LengthFilter(max)});
        e.setHint(hint);e.setContentDescription(hint);e.setText(value);
        if(max!=1000)e.setSingleLine();
        e.setSaveEnabled(false);
        parent.addView(e);
        t.paint(e);
        e.setHintTextColor(t.textMuted);
        e.addTextChangedListener(new android.text.TextWatcher() {
            public void beforeTextChanged(CharSequence s,int start,int count,int after) {}
            public void onTextChanged(CharSequence s,int start,int before,int count) {}
            public void afterTextChanged(android.text.Editable s) {
                sample.removeCallbacks(previewUpdate);
                sample.postDelayed(previewUpdate,200);
            }
        });
        return e;
    }

    private void select(int index) {
        layout=index;
        for(int i=0;i<4;i++) {
            choices[i].setTag(i==index?"primary":"btn-outline");
            t.paint(choices[i]);
            choices[i].setTextSize(14);
        }
        for(int i=0;i<9;i++)cards[i].setVisibility(i<RequestWidget.slots(index)?View.VISIBLE:View.GONE);
        for(EditText deck:decks)deck.setVisibility(index==1?View.VISIBLE:View.GONE);
        preview.setVisibility(index==3?View.VISIBLE:View.GONE);
        draw();
    }

    private void collect() {
        JSONArray items=new JSONArray();
        for(int i=0;i<9;i++) {
            String icon=MobileSettings.value(icons[i]);
            items.put(obj("icon",icon.isEmpty()?"✨":icon,"label",MobileSettings.value(labels[i]),"prompt",MobileSettings.value(prompts[i])));
        }
        for(int i=0;i<3;i++) {
            String name=MobileSettings.value(decks[i]);
            set(cfg,"deck"+i,name.isEmpty()?RequestWidget.DECKS[i]:name);
        }
        set(cfg,"items",items);set(cfg,"layout",layout);set(cfg,"preview",preview.isChecked());
    }

    @Override protected void onDestroy() {
        if(sample!=null)sample.removeCallbacks(previewUpdate);
        super.onDestroy();
    }

    private void draw() {
        sample.removeCallbacks(previewUpdate);
        collect();
        sample.removeAllViews();
        View view=new RequestWidget.Panel(this,id,cfg).render().apply(this,sample);
        disableClicks(view);
        sample.addView(view);
    }

    private void disableClicks(View view) {
        view.setClickable(false);
        if(view instanceof ViewGroup group)
            for(int i=0;i<group.getChildCount();i++)disableClicks(group.getChildAt(i));
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        if(cards[8]!=null) {collect();state.putString("draft",cfg.toString());}
    }

    private void save() {
        if(!RequestWidget.owns(this,id)){finish();return;}
        collect();
        for(int i=0;i<RequestWidget.slots(layout);i++) {
            boolean name=MobileSettings.value(labels[i]).isEmpty(), request=MobileSettings.value(prompts[i]).isEmpty();
            if(name!=request) {
                EditText missing=name?labels[i]:prompts[i];
                missing.setError(name?"버튼 이름을 입력하세요.":"요청 내용을 입력하세요.");
                missing.requestFocus();
                return;
            }
        }
        if(layout!=3 || !preview.isChecked())cfg.remove("reply");
        else set(cfg,"reply",str(RequestWidget.read(this,id),"reply","아직 응답이 없어요"));
        RequestWidget.save(this,id,cfg);
        setResult(RESULT_OK,new Intent().putExtra(AppWidgetManager.EXTRA_APPWIDGET_ID,id));
        finish();
    }
}
