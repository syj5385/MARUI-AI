package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static org.junit.Assert.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35)
public class PhoneEditsTest {
    @Test public void editKeepsIdentityAndRejectsStaleSnapshots() throws Exception {
        JSONObject job=obj("id","abc","session","s","originTurn","first","kind","notification","title","원래",
                "clock","23:30","goal","기존","automate",true,"notify",true,"next",4102444800000L,
                "revision","version","remaining",4,"rule",obj("at","2099-01-01T23:30:00+09:00","repeat","daily"));
        JSONObject jobs=obj("abc",job,"paused",obj("id","paused","paused",true,"next",4102444800000L));
        JSONArray inventory=arr(PhoneEdits.inventory(jobs,0),"items");
        assertEquals(1,inventory.length());
        JSONObject before=inventory.getJSONObject(0);
        assertFalse(before.has("originTurn"));
        JSONObject item=obj("id","abc","before",before,"title","수정","goal","새 목표",
            "schedule",obj("id","abc","notify",false,"clock","21:30","automate",true,
            "rule",obj("at","2099-01-02T21:30:00+09:00","repeat","weekly")));
        JSONObject after=PhoneEdits.change(job,item);
        assertEquals("first",after.getString("originTurn"));
        assertEquals("abc",after.getString("id"));
        assertEquals("기존",job.getString("goal"));
        assertEquals("새 목표",after.getString("goal"));
        assertEquals("수정",after.getString("title"));
        assertTrue(PhoneEdits.summary(after).contains("매주"));
        assertTrue(PhoneEdits.summary(after).contains("21:30"));
        assertFalse(after.getBoolean("notify"));
        assertTrue(after.getBoolean("automate"));
        assertThrows(IllegalArgumentException.class,()->PhoneEdits.change(after,item));
        job.put("paused",true);
        assertThrows(IllegalArgumentException.class,()->PhoneEdits.change(job,item));
    }
}
