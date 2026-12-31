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
    @Test public void automationNeedsAnExplicitProposalAndSurvivesRecovery() {
        JSONObject args=obj("kind","both","clock","23:50","title","자동화","goal","기록",
                "rule",obj("repeat","daily","at","2099-01-01T23:50:00+09:00"));
        JSONObject call=obj("schedule_id",java.util.UUID.randomUUID().toString(),"arguments",args);
        assertFalse(MobileSchedules.proposal("s","t",call).has("automate"));
        set(args,"automate",true);
        JSONObject job=MobileSchedules.proposal("s","t",call);
        assertTrue(job.optBoolean("automate"));
        assertTrue(MobileSchedules.recovered(job,"s2").optBoolean("automate"));
    }

    @Test public void localRecoveryKeepsScheduleAndRequiresConfirmation() {
        JSONObject job=obj("session","gone","id","task","goal","요약","clock","23:50","originTurn","old",
                "rule",obj("repeat","daily"),"remaining",3);
        JSONObject recovered=MobileSchedules.recovered(job,"new");
        assertEquals("gone",str(job,"session"));
        assertEquals("new",str(recovered,"session"));
        assertEquals("23:50",str(recovered,"clock"));
        assertEquals("daily",str(child(recovered,"rule"),"repeat"));
        assertEquals(3,recovered.optInt("remaining"));
        assertTrue(recovered.optBoolean("paused"));
        assertFalse(recovered.has("originTurn"));
    }

    @Test public void failedSchedulesExplainHowToResume() {
        Gateway.Failure changed=new Gateway.Failure(409,obj("code","mobile_revision_changed"),0);
        assertTrue(MobileSchedules.failureMessage(changed).contains("스킬 변경"));
        assertTrue(MobileSchedules.failureMessage(new Gateway.Failure(403,obj(),0)).contains("재개"));
        assertEquals("연결 재시도 대기",MobileSchedules.failureMessage(new Gateway.Failure(502,obj(),0)));
    }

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

    @Test public void hourlyRuleSurvivesConfirmationAndCard() throws Exception {
        JSONObject rule=obj("at","2030-05-01T01:50:00+09:00","repeat","interval","interval_minutes",60,"limit",3);
        JSONObject args=obj("kind","both","clock","01:50","title","요약","goal","기록 검토","rule",rule);
        JSONObject call=obj("schedule_id",uid(),"call","ticket","arguments",args);
        JSONObject job=MobileSchedules.proposal("sid","turn",call);
        JSONObject card=MobileSchedules.card(job);
        assertEquals("interval",str(card,"repeat"));
        assertEquals("60분마다",str(card,"repeat_label"));
        assertTrue(ScheduleTiming.describe(rule).contains("3회"));
        assertArrayEquals(new long[]{3600000,7200000,10800000},
                MobileSchedules.times(obj("start",3600,"due",7200,"next",10800)));
        args.put("clock","02:50");
        assertThrows(IllegalArgumentException.class,()->MobileSchedules.proposal("sid","turn",call));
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

    @Test public void chatSchedulePreservesTypeAndOneTimeDeadline() throws Exception {
        JSONObject args=obj("kind","both","clock","23:30","title","요약","goal","기록 검토","repeat","daily");
        JSONObject call=obj("schedule_id",java.util.UUID.randomUUID().toString(),"call","ticket","arguments",args);
        JSONObject daily=MobileSchedules.proposal("sid","turn",call);
        assertEquals("daily",str(MobileSchedules.card(daily),"repeat"));
        assertFalse(MobileSchedules.canRead(obj("smsRead",true),"both"));
        assertTrue(MobileSchedules.canRead(obj("smsRead",true,"notificationRead",true),"both"));
        args.put("repeat","once");
        assertThrows(IllegalArgumentException.class,()->MobileSchedules.proposal("sid","turn",call));
        args.put("date","2030-05-01").put("clock","01:50");
        JSONObject once=MobileSchedules.proposal("sid","turn",call);
        long due=MobileSchedules.start(str(once,"date"),str(once,"clock"),0);
        assertEquals(java.time.Instant.parse("2030-04-30T16:50:00Z").toEpochMilli(),due);
        once.put("next",due);
        assertEquals("once",str(MobileSchedules.card(once),"repeat"));
        assertNull(MobileSchedules.range(once,due-1));
        assertArrayEquals(new long[]{due-DAY,due,0},MobileSchedules.range(once,due+60000));
        assertArrayEquals(new long[]{0,0,0},MobileSchedules.range(once,due+DAY));
        assertThrows(java.time.DateTimeException.class,()->MobileSchedules.start("2030-05-01","01:50",due));
    }
}
