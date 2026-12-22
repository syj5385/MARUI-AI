package kr.marui.chat;

import org.json.*;

import java.util.*;

final class Json {
    static void set(JSONObject data, String key, Object value) {
        try {
            data.put(key, value);
        } catch (JSONException error) {
            throw new IllegalArgumentException(error);
        }
    }

    static JSONObject obj(Object... pairs) {
        JSONObject j = new JSONObject();
        try {
            for (int i = 0; i < pairs.length; i += 2)
                j.put((String) pairs[i], pairs[i + 1] == null ? JSONObject.NULL : pairs[i + 1]);
        } catch (JSONException e) {
            throw new IllegalArgumentException(e);
        }
        return j;
    }

    static String str(JSONObject j, String k) {
        return str(j, k, "");
    }

    static String str(JSONObject j, String k, String fallback) {
        return j == null || j.isNull(k) ? fallback : j.optString(k, fallback);
    }

    static JSONObject child(JSONObject j, String k) {
        JSONObject v = j == null ? null : j.optJSONObject(k);
        return v == null ? new JSONObject() : v;
    }

    static JSONArray arr(JSONObject j, String k) {
        JSONArray a = j == null ? null : j.optJSONArray(k);
        return a == null ? new JSONArray() : a;
    }

    static List<JSONObject> rows(JSONArray a) {
        ArrayList<JSONObject> out = new ArrayList<>();
        if (a != null)
            for (int i = 0; i < a.length(); i++)
                if (a.optJSONObject(i) != null) out.add(a.optJSONObject(i));
        return out;
    }

    static List<JSONObject> rows(JSONObject j, String k) {
        return rows(arr(j, k));
    }

    static JSONObject pick(JSONObject j, String fields) {
        JSONObject copy = obj();
        try {
            for (String k : fields.split(" ")) if (j.has(k)) copy.put(k, j.get(k));
        } catch (JSONException e) {
            throw new IllegalArgumentException(e);
        }
        return copy;
    }

    static String uid() {
        return UUID.randomUUID().toString();
    }

    static String session(JSONObject s) {
        return str(s, "session_id");
    }

    static String title(JSONObject s) {
        return s.optBoolean("instant") ? "Instant" : str(s, "name", "이름 없는 대화");
    }

    static String backend(String id) {
        return switch (id) {
            case "claude" -> "Claude Code";
            case "antigravity" -> "Antigravity";
            default -> "Codex";
        };
    }

    static boolean service(JSONObject j) {
        return str(j, "channel_type").matches("managed_service|service_channel");
    }

    static boolean running(JSONObject t) {
        return str(t, "status").matches("queued|running");
    }
}
