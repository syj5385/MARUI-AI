package android.content;
public class Intent {
 public Intent putExtra(String k,long v){return this;}
 public Intent(Context c,Class cl){}
 public Intent setAction(String a){return this;}
 public Intent setData(android.net.Uri uri){return this;}
 java.util.Map<String,String> map=new java.util.HashMap<>();
 public Intent putExtra(String k,String v){map.put(k,v);return this;}
 public String getStringExtra(String k){return map.get(k);}
}
