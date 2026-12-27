package kr.marui.chat;

import static kr.marui.chat.Json.obj;
import static kr.marui.chat.MobilePolicy.*;
import static org.junit.Assert.*;

import android.content.*;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.provider.Telephony;
import java.util.*;
import org.json.JSONObject;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.annotation.Config;
import org.robolectric.shadows.ShadowContentResolver;

@RunWith(RobolectricTestRunner.class)
@Config(sdk=35)
public class MobileImportTest {
    @Test public void carrierNumbersUseExactMatches() {
        assertEquals("15880000",phone("+82 1588-0000"));
        assertEquals("01012345678",phone("+82 (0)10-1234-5678"));
        assertEquals("01012345678",phone("+82 10 1234 5678"));
        assertEquals("15880000,01012345678",phoneList("1588-0000, +82 10 1234 5678"));
        JSONObject cfg=obj("receivedSms",true,"smsAllow","1588-0000, +82 10-1234-5678");
        assertTrue(allowed(cfg,"sms","+8215880000","receivedSms"));
        assertFalse(allowed(cfg,"sms","+4415880000","receivedSms"));
        assertFalse(allowed(cfg,"sms","0015880000","receivedSms"));
        assertFalse(allowed(obj("receivedSms",true,"smsAll",true,"exclude","+8215880000"),
                "sms","1588-0000","receivedSms"));
    }

    @Test public void inboxImportSkipsMismatchesAndReportsReasonsWithoutContent() throws Exception {
        ShadowContentResolver.registerProviderInternal("sms", new ContentProvider() {
            @Override public boolean onCreate() { return true; }
            @Override public String getType(Uri u) { return null; }
            @Override public Uri insert(Uri u,ContentValues v) { throw new AssertionError(); }
            @Override public int update(Uri u,ContentValues v,String s,String[] args) { throw new AssertionError(); }
            @Override public int delete(Uri u,String s,String[] args) { throw new AssertionError(); }
            @Override public Cursor query(Uri uri,String[] fields,String where,String[] args,String order) {
                assertEquals(Telephony.Sms.Inbox.CONTENT_URI,uri);
                assertArrayEquals(new String[]{"1000","2000"},args);
                MatrixCursor c=new MatrixCursor(fields);
                c.addRow(new Object[]{1,1000,"+82 1588-0000","synthetic"});
                c.addRow(new Object[]{2,1200,"1588-1111","other"});
                c.addRow(new Object[]{3,1500,"15880000","repeat"});
                c.addRow(new Object[]{4,2000,"15880000","deleted"});
                c.addRow(new Object[]{5,2001,"15880000","outside"});
                return c;
            }
        });
        JSONObject cfg=obj("sms",true,"receivedSms",true,"smsAllow","15880000");
        MobileWorker.Report r=new MobileWorker.Report();
        MobileWorker.readBox(RuntimeEnvironment.getApplication().getContentResolver(),cfg,
                "receivedSms",1000,2000,r,(key,at,number,body)->{
                    assertEquals("15880000",number);
                    return switch(body) {
                        case "synthetic" -> MobileStore.Outcome.ADDED;
                        case "repeat" -> MobileStore.Outcome.DUPLICATE;
                        case "deleted" -> MobileStore.Outcome.DELETED;
                        default -> throw new AssertionError();
                    };
                });
        assertEquals(4,r.scanned);
        assertEquals(1,r.added);
        assertEquals(1,r.duplicates);
        assertEquals(1,r.filtered);
        assertEquals(1,r.deleted);
        assertFalse(r.details(cfg).contains("15880000"));
        assertFalse(r.details(cfg).contains("synthetic"));
    }
}
