package android.net;
public class Uri {
 public static Uri parse(String s){return new Uri();}
 public static class Builder {
 public Builder scheme(String s){return this;}
 public Builder authority(String s){return this;}
 public Builder appendPath(String s){return this;}
 public Uri build(){return new Uri();}
 }
}
