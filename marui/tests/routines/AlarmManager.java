package android.app;
public class AlarmManager {
 public static PendingIntent last;
 public void setExactAndAllowWhileIdle(int i,long t,PendingIntent pi){last=pi;}
 public void cancel(PendingIntent pi){}
}
