package android.content;
import java.util.*;
import java.lang.reflect.*;
public class Context {
 public final Map<String,Map<String,Object>> stores=new HashMap<>();
 public Context getApplicationContext(){return this;}
 public Object getSystemService(Class c){return new android.app.AlarmManager();}
 public Object getSystemService(String s){return new android.app.AlarmManager();}
 public SharedPreferences getSharedPreferences(String name,int mode){
  var data=stores.computeIfAbsent(name,k->new HashMap<>());
  return (SharedPreferences) Proxy.newProxyInstance(getClass().getClassLoader(),new Class[]{SharedPreferences.class},(o,m,a)->{
    switch(m.getName()){
     case "edit":return Proxy.newProxyInstance(getClass().getClassLoader(),new Class[]{SharedPreferences.Editor.class},(obj,method,args)->{
      switch(method.getName()){
       case "commit":return true;
       case "apply":return null;
       case "remove":data.remove(args[0]);break;
       default:data.put((String)args[0],args[1]);
      }return obj;
     });
     case "getAll":return new HashMap<>(data);
     case "contains":return data.containsKey(a[0]);
     default:return data.getOrDefault(a[0],a[1]);
    }
  });
 }
}
