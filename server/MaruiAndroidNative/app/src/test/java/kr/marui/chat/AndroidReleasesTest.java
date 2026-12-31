package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;

import java.io.IOException;
import java.util.ArrayList;
import javax.net.ssl.SSLHandshakeException;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35)
public class AndroidReleasesTest {
    private static final String APK="marui-native-1.1.47-126.apk";
    private JSONObject release(String tag,boolean draft,boolean preview,String... names) {
        JSONArray assets=new JSONArray();
        for(String name:names) assets.put(obj("name",name));
        return obj("tag_name",tag,"draft",draft,"prerelease",preview,"assets",assets);
    }
    private JSONObject info() {
        return obj("version_code",126,"version_name","1.1.47","application_id",AndroidReleases.APP,
                "apk_filename",APK,"sha256","a".repeat(64),"size_bytes",4000,
                "min_supported_version_code",56,"force_update",false);
    }

    @Test public void selectsJointReleaseAcrossPages() throws Exception {
        JSONArray first=new JSONArray();
        first.put(release("draft",true,false,AndroidReleases.MANIFEST));
        first.put(release("beta",false,true,AndroidReleases.MANIFEST));
        while(first.length()<30) first.put(release("windows-v1.1.29",false,false,"windows-update.json"));
        JSONArray second=new JSONArray().put(release("v1.1.47",false,false,AndroidReleases.MANIFEST,APK,"windows-update.json"));
        ArrayList<String> requests=new ArrayList<>();
        JSONObject result=AndroidReleases.latest((url,limit)->{
            requests.add(url);
            if (url.endsWith("page=1")) return first.toString();
            if (url.endsWith("page=2")) return second.toString();
            assertEquals(AndroidReleases.BASE+"v1.1.47/android-update.json",url);
            return info().toString();
        });
        assertEquals(3,requests.size());
        assertTrue(result.getBoolean("available"));
        assertEquals(56,result.getInt("min_supported_version_code"));
        assertFalse(result.getBoolean("force_update"));
        assertEquals(AndroidReleases.BASE+"v1.1.47/"+APK,result.getString("download_path"));
    }

    @Test public void downloadFallbackDoesNotRetryInvalidOrCompletedDownloads() throws Exception {
        class Client extends Gateway {
            int fallback;
            int mode;
            @Override String githubApk(String path,java.io.File file,ApkProgress listener) throws Exception {
                if (mode==0) throw new AndroidReleases.Unavailable();
                if (mode==1) throw new SSLHandshakeException("certificate");
                return "mismatched hash";
            }
            @Override String gatewayApk(java.io.File file,ApkProgress listener) {
                fallback++;
                return "fallback";
            }
        }
        Client client=new Client();
        String url=AndroidReleases.BASE+"v1.1.47/"+APK;
        assertEquals("fallback",client.downloadApk(url,null,null));
        client.mode=1;
        assertThrows(SSLHandshakeException.class,()->client.downloadApk(url,null,null));
        client.mode=2;
        assertEquals("mismatched hash",client.downloadApk(url,null,null));
        assertThrows(SecurityException.class,()->client.downloadApk("https://evil.invalid/update.apk",null,null));
        assertEquals(1,client.fallback);
    }

    @Test public void fallbackOnlyOnUnavailability() throws Exception {
        class Fake extends Gateway {
            int fallback;
            int mode;
            @Override String githubJson(String url,int limit) throws IOException {
                if (mode==0) throw new AndroidReleases.Unavailable();
                if (mode==1) throw new SSLHandshakeException("bad certificate");
                if (mode==2) return "[]";
                if (url.startsWith(AndroidReleases.API)) return new JSONArray().put(
                    release("v1.1.47",false,false,APK,AndroidReleases.MANIFEST)).toString();
                return info().toString().replace(APK,"other.apk");
            }
            @Override JSONObject get(String path) {
                assertEquals("/v1/android/update",path);
                fallback++;
                return obj("available",true,"download_path","https://untrusted.invalid/app.apk");
            }
        }
        Fake g=new Fake();
        assertEquals(AndroidReleases.FALLBACK,g.androidUpdateInfo().getString("download_path"));
        g.mode=1;
        assertThrows(SSLHandshakeException.class,g::androidUpdateInfo);
        g.mode=2;
        g.androidUpdateInfo();
        g.mode=3;
        assertThrows(SecurityException.class,g::androidUpdateInfo);
        assertEquals(2,g.fallback);
    }
}
