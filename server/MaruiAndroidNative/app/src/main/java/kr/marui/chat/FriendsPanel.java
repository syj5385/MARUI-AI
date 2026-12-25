package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.*;

import org.json.JSONObject;

import java.util.*;

final class FriendsPanel {
    private final MainActivity a;
    private final Gateway api;
    private final Appearance t;
    private final Handler handler = new Handler(Looper.getMainLooper());

    FriendsPanel(MainActivity activity) {
        a = activity;
        api = a.api;
        t = a.theme;
    }

    void friends() {
        Page p = new Page(a, "친구 관리");
        loadFriendsPage(p, "");
    }

    private void loadFriendsPage(Page p, String lastQuery) {
        p.load(
                () -> api.get("/v1/friends"),
                data -> {
                    JSONObject me = data.optJSONObject("me");
                    p.bar("새로고침", () -> loadFriendsPage(p, lastQuery), null);
                    p.sectionLabel("내 표시 이름");
                    p.text("현재 이름: " + str(me, "display_name") + " (관리자 키 페이지에서 변경 가능)");

                    p.sectionLabel("친구 검색 및 요청");
                    EditText searchInput = p.input("사용자 이름 검색", lastQuery, 120);
                    searchInput.setHint("이름을 입력하고 검색을 누르세요");
                    LinearLayout searchActions = new LinearLayout(a);
                    searchActions.setOrientation(LinearLayout.HORIZONTAL);
                    searchActions.setGravity(Gravity.END);
                    LinearLayout resultsBox = new LinearLayout(a);
                    resultsBox.setOrientation(LinearLayout.VERTICAL);
                    p.action(searchActions, "검색", () -> runSearch(p, searchInput.getText().toString().trim(), resultsBox));
                    p.body.addView(searchActions, new LinearLayout.LayoutParams(-1, -2));
                    p.body.addView(resultsBox, new LinearLayout.LayoutParams(-1, -2));

                    List<JSONObject> incoming = rows(data, "incoming");
                    p.sectionLabel("받은 친구 요청 (" + incoming.size() + ")");
                    if (incoming.isEmpty()) {
                        p.text("받은 친구 요청이 없습니다.");
                    } else {
                        LinearLayout card = p.cardList();
                        for (JSONObject req : incoming) {
                            String fid = str(req, "friendship_id");
                            String name = str(req, "requester_name");
                            LinearLayout row = new LinearLayout(a);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setGravity(Gravity.CENTER_VERTICAL);
                            row.setPadding(t.dp(14), t.dp(10), t.dp(14), t.dp(10));
                            TextView tv = new TextView(a);
                            tv.setText(name);
                            tv.setTypeface(t.face, Typeface.BOLD);
                            row.addView(tv, new LinearLayout.LayoutParams(0, -2, 1));
                            p.action(row, "수락", () -> acceptRequest(p, fid, searchInput.getText().toString().trim()));
                            Button rej = p.action(row, "거절", () -> rejectRequest(p, fid, searchInput.getText().toString().trim()));
                            rej.setTag("danger");
                            t.paint(rej);
                            card.addView(row, new LinearLayout.LayoutParams(-1, -2));
                        }
                    }

                    List<JSONObject> outgoing = rows(data, "outgoing");
                    p.sectionLabel("보낸 친구 요청 (" + outgoing.size() + ")");
                    if (outgoing.isEmpty()) {
                        p.text("보낸 친구 요청이 없습니다.");
                    } else {
                        LinearLayout card = p.cardList();
                        for (JSONObject req : outgoing) {
                            String fid = str(req, "friendship_id");
                            String name = str(req, "target_name");
                            LinearLayout row = new LinearLayout(a);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setGravity(Gravity.CENTER_VERTICAL);
                            row.setPadding(t.dp(14), t.dp(10), t.dp(14), t.dp(10));
                            TextView tv = new TextView(a);
                            tv.setText(name);
                            row.addView(tv, new LinearLayout.LayoutParams(0, -2, 1));
                            Button cancel = p.action(row, "취소", () -> rejectRequest(p, fid, searchInput.getText().toString().trim()));
                            cancel.setTag("danger");
                            t.paint(cancel);
                            card.addView(row, new LinearLayout.LayoutParams(-1, -2));
                        }
                    }

                    List<JSONObject> friends = rows(data, "friends");
                    p.sectionLabel("친구 공유 대화 (" + friends.size() + ")");
                    if (friends.isEmpty()) {
                        p.text("등록된 친구가 없습니다. 이름으로 검색해 친구 요청을 보내보세요.");
                    } else {
                        LinearLayout card = p.cardList();
                        for (JSONObject f : friends) {
                            String fid = str(f, "friendship_id");
                            String sid = str(f, "shared_session_id");
                            String name = str(f, "friend_name");
                            boolean isMaster = f.optBoolean("is_master");
                            String sub = isMaster ? "내 AI 세션 공유 (마스터)" : str(f, "master_name") + " AI 세션 (게스트)";
                            LinearLayout row = new LinearLayout(a);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setGravity(Gravity.CENTER_VERTICAL);
                            row.setPadding(t.dp(14), t.dp(10), t.dp(14), t.dp(10));
                            LinearLayout info = new LinearLayout(a);
                            info.setOrientation(LinearLayout.VERTICAL);
                            TextView title = new TextView(a);
                            title.setText(name);
                            title.setTypeface(t.face, Typeface.BOLD);
                            TextView detail = new TextView(a);
                            detail.setTag("muted");
                            detail.setText(sub);
                            info.addView(title);
                            info.addView(detail);
                            row.addView(info, new LinearLayout.LayoutParams(0, -2, 1));
                            p.action(row, "대화", () -> {
                                if (!sid.isEmpty()) {
                                    p.close();
                                    a.primary.open(sid);
                                }
                            });
                            Button del = p.action(row, "삭제", () ->
                                    Page.confirm(a, name + "님과의 친구 관계와 공유 대화를 삭제할까요?", "삭제", () ->
                                            p.save(
                                                    () -> api.delete("/v1/friends/" + Uri.encode(fid)),
                                                    ignored -> {
                                                        if (sid.equals(a.primary.sid())) a.primary.open("");
                                                        a.loadFriends();
                                                        loadFriendsPage(p, searchInput.getText().toString().trim());
                                                    })));
                            del.setTag("danger");
                            t.paint(del);
                            card.addView(row, new LinearLayout.LayoutParams(-1, -2));
                        }
                    }
                    if (!lastQuery.isEmpty()) runSearch(p, lastQuery, resultsBox);
                });
    }

    private void runSearch(Page p, String query, LinearLayout resultsBox) {
        resultsBox.removeAllViews();
        if (query.isEmpty()) return;
        a.run(
                () -> api.get("/v1/friends/search?q=" + Uri.encode(query)),
                res -> {
                    if (!p.open()) return;
                    resultsBox.removeAllViews();
                    List<JSONObject> items = rows(res, "items");
                    if (items.isEmpty()) {
                        TextView empty = new TextView(a);
                        empty.setTag("muted");
                        empty.setText("검색 결과가 없습니다.");
                        empty.setPadding(t.dp(6), t.dp(8), t.dp(6), t.dp(8));
                        resultsBox.addView(empty);
                        return;
                    }
                    LinearLayout card = p.cardList(resultsBox);
                    for (JSONObject u : items) {
                        String ownerId = str(u, "owner_id");
                        String name = str(u, "display_name");
                        String rel = str(u, "relation");
                        String fid = str(u, "friendship_id");
                        LinearLayout row = new LinearLayout(a);
                        row.setOrientation(LinearLayout.HORIZONTAL);
                        row.setGravity(Gravity.CENTER_VERTICAL);
                        row.setPadding(t.dp(14), t.dp(10), t.dp(14), t.dp(10));
                        TextView tv = new TextView(a);
                        tv.setText(name);
                        tv.setTypeface(t.face, Typeface.BOLD);
                        row.addView(tv, new LinearLayout.LayoutParams(0, -2, 1));
                        if ("none".equals(rel)) {
                            p.action(row, "친구 요청", () ->
                                    p.save(
                                            () -> api.post("/v1/friends/requests", obj("target_owner_id", ownerId)),
                                            ignored -> {
                                                a.notice(name + "님에게 친구 요청을 보냈습니다.");
                                                a.loadFriends();
                                                loadFriendsPage(p, query);
                                            }));
                        } else if ("pending_sent".equals(rel)) {
                            TextView s = new TextView(a);
                            s.setTag("muted");
                            s.setText("요청됨");
                            row.addView(s);
                        } else if ("pending_received".equals(rel)) {
                            p.action(row, "수락", () -> acceptRequest(p, fid, query));
                        } else {
                            TextView s = new TextView(a);
                            s.setTag("muted");
                            s.setText("친구");
                            row.addView(s);
                        }
                        card.addView(row, new LinearLayout.LayoutParams(-1, -2));
                    }
                },
                error -> a.notice(a.error(error)));
    }

    private void acceptRequest(Page p, String fid, String query) {
        p.save(
                () -> api.post("/v1/friends/requests/" + Uri.encode(fid) + "/accept", obj()),
                res -> {
                    a.notice(str(res, "friend_name") + "님과 친구가 되어 공유 대화가 생성되었습니다.");
                    a.loadFriends();
                    loadFriendsPage(p, query);
                });
    }

    private void rejectRequest(Page p, String fid, String query) {
        p.save(
                () -> api.post("/v1/friends/requests/" + Uri.encode(fid) + "/reject", obj()),
                ignored -> {
                    a.loadFriends();
                    loadFriendsPage(p, query);
                });
    }

    void lab() {
        Page p = new Page(a, "실험실");
        p.load(
                () -> api.get("/v1/settings/lab"),
                data -> {
                    boolean includeCtx = data.optBoolean("shared_ai_include_context", true);
                    p.sectionLabel("공유 대화 AI 맥락 전달");
                    LinearLayout card = p.cardList();
                    p.cardSwitch(
                            card,
                            "AI 버튼 요청 시 이전 사람 대화 맥락 포함",
                            includeCtx,
                            enabled -> p.save(
                                    () -> api.put("/v1/settings/lab", obj("shared_ai_include_context", enabled)),
                                    res -> a.notice(res.optBoolean("shared_ai_include_context")
                                            ? "이전 사람 대화 맥락을 함께 AI에 전달합니다."
                                            : "AI 버튼을 켜고 보낸 메시지 1건만 AI에 전달합니다.")));
                    p.text("켜짐: 직전 AI 응답 이후 두 사람이 주고받은 대화를 묶어 마스터 AI 세션에 전달합니다.\n"
                            + "꺼짐: AI 버튼을 켜고 보낸 메시지 1건만 AI에 전달합니다.\n"
                            + "(내가 마스터인 공유 대화방에 즉시 적용됩니다.)");
                });
    }
}
