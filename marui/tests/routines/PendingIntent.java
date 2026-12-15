package android.app;
import android.content.*;
public class PendingIntent {
 public Intent intent;
 public static PendingIntent getBroadcast(Context c,int id, Intent intent,int flags){
  PendingIntent p=new PendingIntent();p.intent=intent;return p;
 }
 public void cancel(){}
}
