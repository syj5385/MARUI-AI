import android.content.*;
import android.app.AlarmManager;
import java.util.*;
import java.time.*;
import com.home.edjooyyjunmarui.ai.*;
import com.home.edjooyyjunmarui.routine.*;
import com.home.edjooyyjunmarui.schedule.*;
import com.home.edjooyyjunmarui.smarthome.data.*;
import com.home.edjooyyjunmarui.data.*;
import org.json.*;
import kotlin.coroutines.*;
public class CheckRoutines {
 static Context c=new Context();
 static AppPreferences p=new AppPreferences(c);
 static RoutineStore store=RoutineStore.INSTANCE;
 static int checks;
 static SmartHomeDevice device(String name){return new SmartHomeDevice(name,ProviderType.SMARTTHINGS,name,null,null,"거실",DeviceCategory.OTHER,true,false,null,"main");}
 static RoutineTools tools=new RoutineTools(c,p,cont->List.of(device("불"),device("팬")));
 static String rid="";
 static JSONObject call(String tool,String body){
   var input=new JSONObject(body);
   if(!rid.isEmpty()&&!tool.equals("create_routine"))input.put("routine_id",rid);
   return (JSONObject)tools.execute(tool,input,new Continuation<JSONObject>(){
     public CoroutineContext getContext(){return EmptyCoroutineContext.INSTANCE;}
     public void resumeWith(Object o){throw new AssertionError();}
   });
 }
 static void check(boolean ok){if(!ok)throw new AssertionError("check "+(checks+1));checks++;}
 static void reject(String tool,String body){
   try{call(tool,body);throw new AssertionError("accepted "+tool);}catch(IllegalArgumentException e){checks++;}
 }
 static Object pref(String method, Object...args)throws Exception{
   for(var m:AppPreferences.class.getMethods())if(m.getName().startsWith(method))return m.invoke(p,args);
   throw new AssertionError(method);
 }
 static Object take(Intent i)throws Exception{
   for(var m:ScheduleManager.class.getMethods())if(m.getName().startsWith("takeScheduledRoutine"))return m.invoke(ScheduleManager.INSTANCE,c,i);
   throw new AssertionError();
 }
 public static void main(String[] args)throws Exception{
   var old=DeviceSchedule.Companion.fromJson(new JSONObject("{id:'abc',deviceName:'전등',deviceId:'light',hour:7,minute:30,repeatDays:[1,2,3],levelPercent:75}"));
   var timer=DeviceSchedule.Companion.fromJson(old.toJson().put("id","routine_timer_light"));
   p.saveDeviceSchedules(List.of(old,timer));
   var legacy=(JSONObject)pref("exportBackupSettings");
   check(store.migrate(c));
   check(!store.migrate(c));
   check(p.getRoutines().size()==1 && !p.getRoutines().get(0).getManual());
   check(p.getRoutines().get(0).getActions().get(0).getLevelPercent()==75);
   check(store.plans(c).get(0).getTimes().size()==1);
   check(p.getDeviceSchedules().stream().anyMatch(t->t.getRoutineId()==null));
   reject("create_routine","{name:'누락',actions:[{device_name:'불',power:'on'},{device_name:'없는기기',power:'off'}]}");
   check(store.plans(c).size()==1);
   var result=call("create_routine","{name:'기상',manual:true,start_delay_minutes:10,actions:[{device_name:'불',power:'on'},{device_name:'팬',power:'on',duration_minutes:20}],triggers:[{hour:7,repeat_days:[1,2,3,4,5,6,7]}]}").getJSONObject("routine");
   rid=result.getString("routine_id");
   String action=result.getJSONArray("actions").getJSONObject(0).getString("action_id");
   String tid=result.getJSONArray("triggers").getJSONObject(0).getString("trigger_id");
   check(call("list_routines","{filter:'manual'}").getJSONArray("routines").length()==1);
   check(call("list_routine_triggers","{}").getJSONArray("triggers").length()==1);
   check(call("get_routine_details","{}").getJSONObject("routine").getJSONArray("actions").length()==2);
   var saved=store.plans(c);
   reject("update_routine","{edits:[{tool:'remove_routine_action',action_id:'"+action+"'},{tool:'update_routine_trigger',trigger_id:'"+tid+"',changes:{minute:60}}]}");
   check(saved.equals(store.plans(c)));
   reject("add_routine_trigger","{trigger:{hour:7,repeat_days:[3]}}");
   var stale=AlarmManager.last.intent;
   call("update_routine","{edits:[{tool:'update_routine_action',action_id:'"+action+"',changes:{level:45}},{tool:'update_routine_trigger',trigger_id:'"+tid+"',changes:{hour:9}}]}");
   check(take(stale)==null);
   var time=store.plans(c).get(1).getTimes().get(0);
   check(time.getHour()==9);
   check(store.plans(c).get(1).getRoutine().getActions().get(0).getLevelPercent()==45);
   var next=Instant.ofEpochMilli(ScheduleManager.INSTANCE.computeNextTriggerMillis(time,System.currentTimeMillis())).atZone(ZoneId.systemDefault()).toLocalDate();
   call("skip_routine_occurrence","{trigger_id:'"+tid+"',date:'"+next+"'}");
   check(call("list_routine_triggers","{date:'"+next+"'}").getJSONArray("triggers").length()==0);
   var intent=AlarmManager.last.intent;
   check(take(intent)!=null && take(intent)==null);
   var once=call("add_routine_trigger","{trigger:{after_minutes:8}}");
   check(once.getJSONObject("routine").getJSONArray("triggers").length()==2);
   var i=AlarmManager.last.intent;
   check(take(i)!=null && take(i)==null);
   call("remove_routine_trigger","{trigger_id:'"+tid+"'}");
   check(store.plans(c).get(1).getTimes().size()==1);
   p.setMonitorQuickDevices(List.of(new BoundTempSensor("routine:"+rid,"__routine__","기상")));
   call("update_routine","{name:'기상 변경'}");
   check(p.getMonitorQuickDevices().get(0).getDeviceName().equals("기상 변경"));
   call("update_routine","{manual:false}");
   check(p.getMonitorQuickDevices().isEmpty());
   reject("run_routine","{}");
   call("delete_routine","{}");
   check(store.plans(c).size()==1 && p.getDeviceSchedules().size()==2);
   check((boolean)pref("beginRemoteRequest","a/1"));
   check(!(boolean)pref("beginRemoteRequest","a/1"));
   check((boolean)pref("beginRemoteRequest","a/2"));
   var original=p.getRoutines().get(0);
   String aid=original.getActions().get(0).getActionId();
   var backup=(JSONObject)pref("exportBackupSettings");
   MaruiBackup.INSTANCE.restore(c,backup);
   check(!store.migrate(c));
   check(aid.equals(p.getRoutines().get(0).getActions().get(0).getActionId()));
   check(store.plans(c).get(0).getTimes().size()==1);
   MaruiBackup.INSTANCE.restore(c,legacy);
   check(!store.migrate(c) && p.getRoutines().size()==1);
   check(original.getId().equals(p.getRoutines().get(0).getId()));
   rid=original.getId();
   call("add_routine_action","{action:{device_name:'팬',power:'on'}}");
   var actions=call("get_routine_details","{}").getJSONObject("routine").getJSONArray("actions");
   check(actions.length()==2);
   String first=actions.getJSONObject(0).getString("action_id"), second=actions.getJSONObject(1).getString("action_id");
   call("reorder_routine_actions","{action_ids:['"+second+"','"+first+"']}");
   check(p.getRoutines().get(0).getActions().get(0).getDeviceName().equals("팬"));
   call("remove_routine_action","{action_id:'"+second+"'}");
   reject("remove_routine_action","{action_id:'"+first+"'}");
   reject("update_routine_action","{action_id:'"+first+"',changes:{level:0}}");
   check(p.getRoutines().get(0).getActions().size()==1);
   var r=p.getRoutines().get(0);
   RoutineHistory.INSTANCE.record(c,r,"automatic",List.of(new RoutineActionResult("전등",false,"테스트",false)));
   var events=call("get_routine_history","{failed_only:true}").getJSONArray("history");
   check(events.length()==1);
   var event=call("get_execution_details","{execution_id:'"+events.getJSONObject(0).getString("execution_id")+"'}").getJSONObject("execution");
   check(event.getInt("failed")==1 && event.getJSONArray("results").length()==1);
   call("update_routine","{manual:true,start_delay_minutes:15}");
   var pending=RoutineStartScheduler.INSTANCE.requestStart(c,rid);
   check(pending.getPendingStartMillis()!=null);
   call("cancel_pending_run","{}");
   check(p.getRoutines().get(0).getPendingStartMillis()==null);
   reject("cancel_pending_run","{}");
   var tomorrow=LocalDate.now().plusDays(1);
   call("add_routine_trigger","{trigger:{date:'"+tomorrow+"',hour:22,minute:15}}");
   var dateTime=store.plans(c).get(0).getTimes().stream().filter(t->!t.isRepeating()).findFirst().get();
   check(dateTime.getOneShotEpochMillis()==tomorrow.atTime(22,15).atZone(ZoneId.systemDefault()).toInstant().toEpochMilli());
   reject("add_routine_trigger","{trigger:{date:'2000-01-01',hour:22}}");
   System.out.println("PASS "+checks+" routine checks");
 }
}
