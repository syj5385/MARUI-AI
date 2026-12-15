import java.time.ZonedDateTime;
import java.lang.reflect.*;
import org.json.JSONObject;

public class CheckEdit {
    static String pkg="com.home.edjooyyjunmarui.schedule.";
    static ZonedDateTime now=ZonedDateTime.parse("2026-12-14T10:00:00+09:00");
    static JSONObject edit(Object base,String patch)throws Exception{
        Object edited=Class.forName(pkg+"ScheduleEditKt").getMethod("editedBy",base.getClass(),JSONObject.class,ZonedDateTime.class)
            .invoke(null,base,new JSONObject(patch),now);
        return (JSONObject)edited.getClass().getMethod("toJson").invoke(edited);
    }
    static void check(boolean b){if(!b) throw new AssertionError();}
    public static void main(String[] args)throws Exception{
        Object companion=Class.forName(pkg+"DeviceSchedule").getField("Companion").get(null);
        Object base=companion.getClass().getMethod("fromJson",JSONObject.class).invoke(companion,
            new JSONObject("{id:'test',deviceId:'dummy',deviceName:'demo',hour:11,minute:15,repeatDays:[1,3],levelPercent:50}"));
        JSONObject s=edit(base,"{hour:12}");
        check(s.getInt("hour")==12 && s.getInt("minute")==15 && s.getString("id").equals("test") && s.getString("deviceId").equals("dummy") && s.getInt("levelPercent")==50 && s.getJSONArray("repeatDays").length()==2);
        check(!edit(base,"{enabled:false}").getBoolean("enabled"));
        check(!edit(base,"{level:null}").has("levelPercent"));
        check(!edit(base,"{power:'off'}").getBoolean("turnOn"));
        JSONObject once=edit(base,"{repeat_days:[],after_minutes:45}");
        check(once.getLong("oneShotEpochMillis")==now.plusMinutes(45).toInstant().toEpochMilli());
        Object one=companion.getClass().getMethod("fromJson",JSONObject.class).invoke(companion,once);
        check(!edit(one,"{minute:30}").has("oneShotEpochMillis"));
        check(!edit(one,"{repeat_days:[1]}").has("oneShotEpochMillis"));
        check(edit(one,"{fan:'low'}").getLong("oneShotEpochMillis")==once.getLong("oneShotEpochMillis"));
        for(String invalid:new String[]{"{}","{hour:24}","{minute:-1}","{level:0}","{after_minutes:30}","{power:'bad'}","{enabled:1}","{repeat_days:[8]}","{device_name:'other'}","{hour:1.5}"}){
            try{edit(base,invalid);throw new AssertionError(invalid);}
            catch(InvocationTargetException e){check(e.getCause() instanceof IllegalArgumentException);}
        }
        System.out.println("PASS 18 schedule edit checks");
    }
}
