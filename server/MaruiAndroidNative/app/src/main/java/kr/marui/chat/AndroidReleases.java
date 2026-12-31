package kr.marui.chat;

import java.io.*;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.util.*;
import javax.net.ssl.HttpsURLConnection;
import org.json.*;

/** Only public GitHub URLs use this transport. Never send a Gateway cookie or device proof. */
final class AndroidReleases {
    static final String API="https://api.github.com/repos/syj5385/MARUI-AI/releases";
    static final String BASE="https://github.com/syj5385/MARUI-AI/releases/download/";
    static final String MANIFEST="android-update.json";
    static final String FALLBACK="/v1/android/update/apk";
    static final String APP="kr.marui.chat.nativeapp";
    static final long MAX_BYTES=512L*1024*1024;
    static final class Unavailable extends IOException {}
    interface Fetch { String get(String url,int limit) throws IOException; }

    static JSONObject latest(Fetch fetch) throws IOException, JSONException {
        for (int page=1;page<=10;page++) {
            JSONArray list=new JSONArray(fetch.get(API+"?per_page=30&page="+page,4*1024*1024));
            for (int i=0;i<list.length();i++) {
                JSONObject release=list.getJSONObject(i);
                if (release.getBoolean("draft") || release.getBoolean("prerelease")) continue;
                JSONArray assets=release.getJSONArray("assets");
                Set<String> names=new HashSet<>();
                for (int j=0;j<assets.length();j++) names.add(assets.getJSONObject(j).getString("name"));
                if (!names.contains(MANIFEST)) continue;
                String tag=release.getString("tag_name");
                if (!tag.matches("[A-Za-z0-9][A-Za-z0-9_.-]*")) throw new SecurityException();
                String folder=BASE+tag+"/";
                JSONObject info=new JSONObject(fetch.get(folder+MANIFEST,65536));
                String version=info.getString("version_name");
                long code=info.getLong("version_code"),size=info.getLong("size_bytes");
                String file="marui-native-"+version+"-"+code+".apk";
                if (!version.matches("[0-9]+[.][0-9]+[.][0-9]+") || code<=0 || size<=0 || size>MAX_BYTES
                        || !APP.equals(info.getString("application_id")) || !file.equals(info.getString("apk_filename"))
                        || !names.contains(file) || !info.getString("sha256").matches("[0-9a-f]{64}")
                        || !(info.get("force_update") instanceof Boolean)
                        || info.getLong("min_supported_version_code")<1 || info.getLong("min_supported_version_code")>code)
                    throw new SecurityException("GitHub 업데이트 정보가 올바르지 않습니다.");
                return info.put("available",true).put("download_path",folder+file);
            }
            if (list.length()<30) break;
        }
        throw new Unavailable();
    }

    static HttpsURLConnection open(String address, Set<HttpsURLConnection> active) throws IOException {
        if (!address.startsWith(BASE) && !address.startsWith(API+"?")) throw new SecurityException();
        URL url=new URL(address);
        for (int n=0;n<5;n++) {
            String host=url.getHost().toLowerCase(Locale.ROOT);
            if (!"https".equals(url.getProtocol()) || url.getUserInfo()!=null
                    || (url.getPort()!=-1 && url.getPort()!=443)
                    || !(host.equals("github.com") || host.equals("api.github.com") || host.endsWith(".githubusercontent.com")))
                throw new SecurityException("유효하지 않은 업데이트 주소입니다.");
            HttpsURLConnection c=(HttpsURLConnection)url.openConnection();
            active.add(c);
            boolean keep=false;
            try {
                c.setInstanceFollowRedirects(false);
                c.setUseCaches(false);
                c.setConnectTimeout(8000);
                c.setReadTimeout(15000);
                c.setRequestProperty("User-Agent","MaruiAndroidNative/1");
                int status=c.getResponseCode();
                if (status==200) {
                    keep=true;
                    return c;
                }
                if (status==301 || status==302 || status==303 || status==307 || status==308) {
                    url=new URL(url,c.getHeaderField("Location"));
                    continue;
                }
                if (status==403 || status==429 || status==404 || status>=500) throw new Unavailable();
                throw new SecurityException("GitHub HTTP "+status);
            } finally {
                if (!keep) { active.remove(c); c.disconnect(); }
            }
        }
        throw new SecurityException("업데이트 리디렉션 오류");
    }

    static String read(String url,int limit,Set<HttpsURLConnection> active) throws IOException {
        HttpsURLConnection c=open(url,active);
        try {
            if (c.getContentLengthLong()>limit) throw new SecurityException();
            try (InputStream in=c.getInputStream(); ByteArrayOutputStream bytes=new ByteArrayOutputStream()) {
                byte[] buf=new byte[16384];
                for (int n;(n=in.read(buf))!=-1;) {
                    if (bytes.size()+n>limit) throw new SecurityException();
                    bytes.write(buf,0,n);
                }
                return new String(bytes.toByteArray(),StandardCharsets.UTF_8);
            }
        } finally { active.remove(c); c.disconnect(); }
    }
}
