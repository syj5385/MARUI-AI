package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.widget.EditText;
import android.widget.Switch;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.util.*;
import org.json.*;

/** One recurrence editor for both execution locations. Gateway computes the actual slots. */
final class ScheduleTiming {
    static final List<String> TYPES=Arrays.asList("once","daily","weekdays","weekly","monthly","last","custom","interval");
    static final List<String> LABELS=Arrays.asList("한 번","매일","평일","매주","매월","매월 말일","요일 선택","간격 반복");
    private static final String WEEK="월화수목금토일";
    private final EditText at,interval,until,limit;
    private final List<Switch> days=new ArrayList<>();
    private String repeat;

    ScheduleTiming(Page p,JSONObject item,String first) {
        at=p.input("첫 실행 기준 (한국 시간, YYYY-MM-DDTHH:mm)",first.substring(0,Math.min(16,first.length())),16);
        repeat=str(item,"repeat","once");
        p.select("반복",LABELS,TYPES.indexOf(repeat),i->repeat=TYPES.get(i));
        interval=p.input("반복 간격 (분)",str(item,"interval_minutes","60"),6);
        p.heading("요일 선택");
        for(int i=0;i<7;i++)
            days.add(p.check(WEEK.substring(i,i+1),arr(item,"days").toString().contains(""+i),null));
        until=p.input("종료 시각 (선택)",str(item,"until"),40);
        limit=p.input("남은 실행 횟수 (선택)",str(item,"remaining",str(item,"limit")),5);
    }

    JSONObject read() {
        LocalDateTime first=LocalDateTime.parse(at.getText().toString());
        JSONObject rule=obj("at",first.toString(),"repeat",repeat);
        if("interval".equals(repeat)) {
            int minutes=Integer.parseInt(interval.getText().toString());
            if(minutes<1 || minutes>525600)throw new IllegalArgumentException();
            set(rule,"interval_minutes",minutes);
        }
        if("custom".equals(repeat)) {
            JSONArray selected=new JSONArray();
            for(int i=0;i<7;i++)if(days.get(i).isChecked())selected.put(i);
            if(selected.length()==0)throw new IllegalArgumentException();
            set(rule,"days",selected);
        }
        if(!"once".equals(repeat)) {
            if(until.length()>0) {
                String text=until.getText().toString();
                LocalDateTime end;
                try {end=LocalDateTime.parse(text);}
                catch(java.time.format.DateTimeParseException e) {
                    end=OffsetDateTime.parse(text).withOffsetSameInstant(ZoneOffset.ofHours(9)).toLocalDateTime();
                }
                if(end.isBefore(first))throw new IllegalArgumentException();
                set(rule,"until",end.toString());
            }
            if(limit.length()>0) {
                int count=Integer.parseInt(limit.getText().toString());
                if(count<1 || count>10000)throw new IllegalArgumentException();
                set(rule,"limit",count);
            }
        }
        return rule;
    }

    static String label(JSONObject rule) {
        String repeat=str(rule,"repeat");
        if("interval".equals(repeat))return str(rule,"interval_minutes")+"분마다";
        if("custom".equals(repeat)) {
            StringBuilder b=new StringBuilder();
            for(int i=0;i<7;i++)if(arr(rule,"days").toString().contains(""+i))b.append(WEEK.charAt(i));
            return b+"요일";
        }
        return LABELS.get(TYPES.indexOf(repeat));
    }

    static String describe(JSONObject rule) {
        String at=str(rule,"at").replace('T',' ');
        return label(rule)+" · "+at.substring(0,Math.min(16,at.length()))
                +(rule.has("until")?" · 종료 "+str(rule,"until"):"")
                +(rule.has("limit")?" · "+str(rule,"limit")+"회":"");
    }
}
