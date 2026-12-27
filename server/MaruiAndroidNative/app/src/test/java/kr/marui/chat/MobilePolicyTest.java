package kr.marui.chat;

import static kr.marui.chat.Json.*;
import static kr.marui.chat.MobilePolicy.*;
import static org.junit.Assert.*;

import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.annotation.Config;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35)
public class MobilePolicyTest {
    @Test public void denyUntilSelectedAndPreferExclusions() {
        assertFalse(collect(obj(),"notification","chat","",false));
        JSONObject cfg=obj("apps",obj("chat",true));
        assertTrue(collect(cfg,"notification","chat","",false));
        assertFalse(collect(cfg,"notification","chat","",true));
        assertFalse(allowed(obj(),"sms","01012345678","receivedSms"));
        JSONObject sms=obj("sms",true,"smsAll",true,"receivedSms",true,"exclude","01012345678");
        assertFalse(collect(sms,"sms",phone("+82 10-1234-5678"),"receivedSms",false));
        assertTrue(collect(sms,"sms","15880000","receivedSms",false));
        assertFalse(collect(sms,"sms","15880000","sentSms",false));
    }

    @Test public void protectsBeforeStorageAndBeforeUpload() {
        assertNull(protect(obj(),"인증번호 123456",false));
        assertFalse(protect(obj(),"카드 1234-5678-1111-2222",false).contains("1111"));
        assertEquals("계좌 123-45-678901",protect(obj(),"계좌 123-45-678901",false));
        assertFalse(protect(obj(),"계좌 123-45-678901",true).contains("678901"));
        assertEquals("010-1111-2222",protect(obj(),"010-1111-2222",true));
        assertEquals("12,000원",protect(obj(),"12,000원",true));
        assertEquals(10*DAY,cutoff(obj(),"sms",40*DAY));
        assertEquals(0,cutoff(obj("smsDays",0),"sms",40*DAY));
    }

    @Test public void missedPolicyBeforeGrouping() {
        JSONObject j=obj("next",DAY*3,"missed",1);
        long now=DAY*5+100000;
        assertArrayEquals(new long[]{DAY*2,DAY*3,DAY*4},MobileSchedules.range(j,now));
        set(j,"multiple",1);
        assertArrayEquals(new long[]{DAY*4,DAY*5,DAY*6},MobileSchedules.range(j,now));
        set(j,"multiple",2);
        assertArrayEquals(new long[]{DAY*2,DAY*5,DAY*6},MobileSchedules.range(j,now));
        set(j,"missed",2);
        assertArrayEquals(new long[]{DAY*4,DAY*5,DAY*6},MobileSchedules.range(j,now));
        set(j,"missed",0);
        assertArrayEquals(new long[]{0,0,DAY*6},MobileSchedules.range(j,now));
        assertNull(MobileSchedules.range(j,DAY));
    }
}
