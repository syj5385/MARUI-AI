package android.app;
public class AlarmManager {
 public static PendingIntent last;
 public static boolean inexact, fail;
 public void setExactAndAllowWhileIdle(int i,long t,PendingIntent pi){
  if(inexact) throw new SecurityException();
  if(fail) throw new IllegalStateException();
  last=pi;
 }
 public void setAndAllowWhileIdle(int i,long t,PendingIntent pi){
  if(fail) throw new IllegalStateException();
  last=pi;
 }
 public void cancel(PendingIntent pi){}
}
