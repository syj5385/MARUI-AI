package kr.marui.chat;

import static kr.marui.chat.Json.*;

import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.*;
import java.util.regex.*;
import org.json.*;

/** Local policy, independent of login and of model-generated arguments. */
final class MobilePolicy {
    static final long DAY = 86400000L;
    static final String[] LABELS = {"인증번호", "비밀번호", "주민등록번호", "카드번호", "계좌번호", "전화번호", "금액"};
    static final List<String> MODES = Arrays.asList("수집 제외", "저장 전 가림", "AI 전달 전 가림", "원문 유지");
    static final int[] DEFAULTS = {0, 0, 1, 1, 2, 3, 3};
    private static final Pattern[] PATTERNS = {
        Pattern.compile("(?i)(?:인증\\s*(?:번호|코드)|일회용|OTP|verification code|security code|one.time code)"),
        Pattern.compile("(?i)(?:비밀\\s*번호|password|passcode|임시비번)"),
        Pattern.compile("(?<!\\d)\\d{6}[- ]?[1-8]\\d{6}(?!\\d)"),
        Pattern.compile("(?<!\\d)(?:\\d[ -]?){14,18}\\d(?!\\d)"),
        Pattern.compile("(?i)(?:(?:계좌|account|은행|입금|출금)[^0-9\\n]{0,16}[0-9][0-9 -]{6,21}|(?<!\\d)(?!0[0-9]{1,2}-[0-9]{3,4}-[0-9]{4}(?![0-9]))\\d{2,6}-\\d{2,6}-\\d{4,8}(?!\\d))"),
        Pattern.compile("(?<!\\d)(?:\\+82[- ]?|0)\\d{1,2}[- ]?\\d{3,4}[- ]?\\d{4}(?!\\d)"),
        Pattern.compile("(?:[0-9][0-9,.]*\\s*원|[₩$]\\s*[0-9][0-9,.]*)")
    };

    static String hash(String input) {
        try {
            byte[] bytes = MessageDigest.getInstance("SHA-256").digest(input.getBytes(StandardCharsets.UTF_8));
            return android.util.Base64.encodeToString(bytes, android.util.Base64.NO_WRAP | android.util.Base64.URL_SAFE);
        } catch (java.security.NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    static String phone(String value) {
        String compact = value.replaceAll("[\\s()\\p{Z}\\p{Pd}]", "");
        if (!compact.startsWith("+82")) return compact;
        String domestic = compact.substring(3);
        // 15xx/16xx/18xx service numbers have no domestic trunk prefix.
        if (domestic.matches("1[568][0-9]{6}") || domestic.startsWith("0")) return domestic;
        return "0" + domestic;
    }

    static String phoneList(String value) {
        StringJoiner result = new StringJoiner(",");
        for (String part : value.split("[,，\\r\\n]")) {
            String normalized = phone(part);
            if (!normalized.isEmpty()) result.add(normalized);
        }
        return result.toString();
    }

    static long cutoff(JSONObject cfg, String kind, long now) {
        int days = cfg.optInt(kind + "Days", 30);
        return days == 0 ? 0 : now - Math.max(1, days) * DAY;
    }

    static boolean contains(String list, String item) {
        for (String part : list.split("[,\\n]"))
            if (!item.isEmpty() && item.equals(part.trim())) return true;
        return false;
    }

    static boolean allowed(JSONObject rules, String kind, String source, String direction) {
        if (kind.equals("sms")) {
            String number = phone(source);
            if (!rules.optBoolean(direction) || number.isEmpty()) return false;
            if (contains(phoneList(str(rules, "exclude")), number)) return false;
            return rules.optBoolean("smsAll") || contains(phoneList(str(rules, "smsAllow")), number);
        }
        return rules.optBoolean(kind + "All") || contains(str(rules, kind + "Allow"), source);
    }

    static boolean collect(JSONObject cfg, String kind, String source, String direction, boolean ongoing) {
        if (kind.equals("notification"))
            return child(cfg, "apps").optBoolean(source) && (!ongoing || child(cfg, "ongoing").optBoolean(source));
        return cfg.optBoolean("sms") && allowed(cfg, kind, source, direction);
    }

    // Evaluate all exclusions on the original, before a different mask can hide a match.
    static String protect(JSONObject cfg, String input, boolean sending) {
        String result = input;
        for (int i = 0; i < DEFAULTS.length; i++) {
            int mode = cfg.optInt("mask" + i, DEFAULTS[i]);
            if (mode == 3 || !PATTERNS[i].matcher(input).find()) continue;
            if (mode == 0 || mode < 0 || mode > 3) return null;
            if (mode == 1 || sending) {
                if (i < 2) return "[보호된 내용]";
                result = PATTERNS[i].matcher(result).replaceAll("[가림]");
            }
        }
        return result;
    }

    private MobilePolicy() {}
}
