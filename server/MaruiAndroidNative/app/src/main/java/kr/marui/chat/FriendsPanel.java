package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.content.Intent;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.net.Uri;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.*;

import org.json.JSONObject;

import java.util.*;

final class FriendsPanel {
    private final MainActivity a;
    private final Gateway api;
    private final Appearance t;
    private boolean showOutgoing = false;

    FriendsPanel(MainActivity activity) {
        a = activity;
        api = a.api;
        t = a.theme;
    }

    void friends() {
        Page p = new Page(a, "친구 관리");
        loadFriendsPage(p, "");
    }

    private GradientDrawable roundBox(int fill, int stroke, int radiusDp) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(fill);
        d.setCornerRadius(t.dp(radiusDp));
        if (stroke != 0) d.setStroke(Math.max(1, t.dp(1)), stroke);
        return d;
    }

    private LinearLayout card(Page p) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(roundBox(t.bgSurface, t.border, 18));
        box.setPadding(t.dp(16), t.dp(16), t.dp(16), t.dp(16));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
        lp.bottomMargin = t.dp(14);
        p.body.addView(box, lp);
        return box;
    }

    private TextView pillBadge(String text, int bg, int fg) {
        TextView tv = new TextView(a);
        tv.setText(text);
        tv.setTextSize(11f);
        tv.setTextColor(fg);
        tv.setTypeface(t.face, Typeface.BOLD);
        tv.setBackground(roundBox(bg, 0, 999));
        tv.setPadding(t.dp(8), t.dp(2), t.dp(8), t.dp(2));
        return tv;
    }

    private TextView softPillButton(String text, int bg, int fg, Runnable action) {
        TextView btn = new TextView(a);
        btn.setText(text);
        btn.setTextSize(13f);
        btn.setTextColor(fg);
        btn.setTypeface(t.face, Typeface.BOLD);
        btn.setBackground(roundBox(bg, 0, 12));
        btn.setPadding(t.dp(13), t.dp(7), t.dp(13), t.dp(7));
        btn.setGravity(Gravity.CENTER);
        btn.setOnClickListener(v -> action.run());
        return btn;
    }

    private TextView initialAvatar(String name) {
        String s = name == null ? "" : name.trim();
        String ch = s.isEmpty() ? "?" : s.substring(0, s.offsetByCodePoints(0, 1));
        TextView av = new TextView(a);
        av.setText(ch);
        av.setTextSize(15f);
        av.setTextColor(t.textMain);
        av.setTypeface(t.face, Typeface.BOLD);
        av.setGravity(Gravity.CENTER);
        av.setBackground(roundBox(t.bgSubtle, 0, 999));
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(t.dp(40), t.dp(40));
        lp.setMarginEnd(t.dp(12));
        av.setLayoutParams(lp);
        return av;
    }

    private void loadFriendsPage(Page p, String lastQuery) {
        p.load(
                () -> api.get("/v1/friends"),
                data -> {
                    p.body.setBackgroundColor(t.bgBase);
                    JSONObject me = data.optJSONObject("me");
                    if (a.account != null) a.account.edit().putString("profile_display_name",str(me,"display_name")).apply();
                    p.bar("새로고침", () -> loadFriendsPage(p, lastQuery), null);

                    // 1. 내 표시 이름 프로필 카드
                    LinearLayout profileCard = card(p);
                    profileCard.setOrientation(LinearLayout.HORIZONTAL);
                    profileCard.setGravity(Gravity.CENTER_VERTICAL);

                    FrameLayout mascotWrap = new FrameLayout(a);
                    mascotWrap.setBackground(roundBox(t.primarySoft, 0, 14));
                    ImageView mascot = new ImageView(a);
                    mascot.setImageResource(R.drawable.marui_logo_cat);
                    FrameLayout.LayoutParams mlp = new FrameLayout.LayoutParams(t.dp(26), t.dp(26));
                    mlp.gravity = Gravity.CENTER;
                    mascotWrap.addView(mascot, mlp);
                    LinearLayout.LayoutParams wrapLp = new LinearLayout.LayoutParams(t.dp(44), t.dp(44));
                    wrapLp.setMarginEnd(t.dp(12));
                    profileCard.addView(mascotWrap, wrapLp);

                    LinearLayout profMeta = new LinearLayout(a);
                    profMeta.setOrientation(LinearLayout.VERTICAL);
                    LinearLayout nameRow = new LinearLayout(a);
                    nameRow.setOrientation(LinearLayout.HORIZONTAL);
                    nameRow.setGravity(Gravity.CENTER_VERTICAL);
                    TextView myName = new TextView(a);
                    myName.setText(str(me, "display_name", str(me, "owner_id", "-")));
                    myName.setTextSize(16f);
                    myName.setTextColor(t.textMain);
                    myName.setTypeface(t.face, Typeface.BOLD);
                    nameRow.addView(myName);
                    TextView myBadge = pillBadge("내 표시 이름", t.secondarySoft, t.secondarySoftReadable);
                    LinearLayout.LayoutParams blp = new LinearLayout.LayoutParams(-2, -2);
                    blp.setMarginStart(t.dp(8));
                    nameRow.addView(myBadge, blp);
                    profMeta.addView(nameRow);

                    TextView mySub = new TextView(a);
                    mySub.setText("관리자 키 페이지에서 변경 가능");
                    mySub.setTextSize(12f);
                    mySub.setTextColor(t.textMuted);
                    mySub.setTypeface(t.face);
                    LinearLayout.LayoutParams subLp = new LinearLayout.LayoutParams(-2, -2);
                    subLp.topMargin = t.dp(3);
                    profMeta.addView(mySub, subLp);
                    profileCard.addView(profMeta, new LinearLayout.LayoutParams(0, -2, 1));

                    TextView changeLink = new TextView(a);
                    changeLink.setText("변경 ›");
                    changeLink.setTextSize(13.5f);
                    changeLink.setTextColor(t.primary);
                    changeLink.setTypeface(t.face, Typeface.BOLD);
                    changeLink.setPadding(t.dp(6), t.dp(6), t.dp(2), t.dp(6));
                    changeLink.setOnClickListener(v -> a.browse(Gateway.ORIGIN + "/keys"));
                    profileCard.addView(changeLink);

                    // 2. 친구 검색 및 요청 카드
                    LinearLayout searchCard = card(p);
                    LinearLayout searchHead = new LinearLayout(a);
                    searchHead.setOrientation(LinearLayout.HORIZONTAL);
                    searchHead.setGravity(Gravity.CENTER_VERTICAL);
                    TextView searchTitle = new TextView(a);
                    searchTitle.setText("친구 검색 및 요청");
                    searchTitle.setTextSize(14.5f);
                    searchTitle.setTextColor(t.textMain);
                    searchTitle.setTypeface(t.face, Typeface.BOLD);
                    searchHead.addView(searchTitle, new LinearLayout.LayoutParams(0, -2, 1));
                    TextView searchHint = new TextView(a);
                    searchHint.setText("사용자 이름 검색");
                    searchHint.setTextSize(12f);
                    searchHint.setTextColor(t.textMuted);
                    searchHint.setTypeface(t.face);
                    searchHead.addView(searchHint);
                    searchCard.addView(searchHead, new LinearLayout.LayoutParams(-1, -2));

                    LinearLayout searchRow = new LinearLayout(a);
                    searchRow.setOrientation(LinearLayout.HORIZONTAL);
                    searchRow.setGravity(Gravity.CENTER_VERTICAL);
                    LinearLayout.LayoutParams srlp = new LinearLayout.LayoutParams(-1, -2);
                    srlp.topMargin = t.dp(12);

                    EditText searchInput = new EditText(a);
                    searchInput.setText(lastQuery);
                    searchInput.setHint("이름을 입력하고 검색을 누르세요");
                    searchInput.setHintTextColor(t.textMuted);
                    searchInput.setTextColor(t.textMain);
                    searchInput.setTextSize(14f);
                    searchInput.setTypeface(t.face);
                    searchInput.setSingleLine(true);
                    searchInput.setImeOptions(EditorInfo.IME_ACTION_SEARCH);
                    searchInput.setBackground(roundBox(t.bgSubtle, t.border, 12));
                    searchInput.setPadding(t.dp(13), t.dp(10), t.dp(13), t.dp(10));
                    LinearLayout.LayoutParams silp = new LinearLayout.LayoutParams(0, -2, 1);
                    silp.setMarginEnd(t.dp(8));
                    searchRow.addView(searchInput, silp);

                    LinearLayout resultsBox = new LinearLayout(a);
                    resultsBox.setOrientation(LinearLayout.VERTICAL);

                    TextView searchBtn = new TextView(a);
                    searchBtn.setText("검색");
                    searchBtn.setTextSize(14f);
                    searchBtn.setTextColor(t.primaryContrast);
                    searchBtn.setTypeface(t.face, Typeface.BOLD);
                    searchBtn.setGravity(Gravity.CENTER);
                    searchBtn.setBackground(roundBox(t.primary, 0, 12));
                    searchBtn.setPadding(t.dp(18), t.dp(10), t.dp(18), t.dp(10));
                    Runnable doSearch = () -> runSearch(p, searchInput.getText().toString().trim(), resultsBox);
                    searchBtn.setOnClickListener(v -> doSearch.run());
                    searchInput.setOnEditorActionListener((v, actionId, event) -> {
                        if (actionId == EditorInfo.IME_ACTION_SEARCH) {
                            doSearch.run();
                            return true;
                        }
                        return false;
                    });
                    searchRow.addView(searchBtn);
                    searchCard.addView(searchRow, srlp);
                    searchCard.addView(resultsBox, new LinearLayout.LayoutParams(-1, -2));

                    // 3. 친구 요청 카드 (받은 요청 / 보낸 요청 세그먼트 탭)
                    List<JSONObject> incoming = rows(data, "incoming");
                    List<JSONObject> outgoing = rows(data, "outgoing");
                    LinearLayout reqCard = card(p);
                    TextView reqTitle = new TextView(a);
                    reqTitle.setText("친구 요청");
                    reqTitle.setTextSize(14.5f);
                    reqTitle.setTextColor(t.textMain);
                    reqTitle.setTypeface(t.face, Typeface.BOLD);
                    reqCard.addView(reqTitle);

                    LinearLayout segBar = new LinearLayout(a);
                    segBar.setOrientation(LinearLayout.HORIZONTAL);
                    segBar.setBackground(roundBox(t.bgSubtle, t.border, 999));
                    segBar.setPadding(t.dp(4), t.dp(4), t.dp(4), t.dp(4));
                    LinearLayout.LayoutParams segLp = new LinearLayout.LayoutParams(-1, -2);
                    segLp.topMargin = t.dp(12);
                    reqCard.addView(segBar, segLp);

                    TextView inTab = new TextView(a);
                    inTab.setText("받은 요청 (" + incoming.size() + ")");
                    inTab.setTextSize(13.5f);
                    inTab.setGravity(Gravity.CENTER);
                    inTab.setPadding(t.dp(8), t.dp(9), t.dp(8), t.dp(9));

                    TextView outTab = new TextView(a);
                    outTab.setText("보낸 요청 (" + outgoing.size() + ")");
                    outTab.setTextSize(13.5f);
                    outTab.setGravity(Gravity.CENTER);
                    outTab.setPadding(t.dp(8), t.dp(9), t.dp(8), t.dp(9));

                    segBar.addView(inTab, new LinearLayout.LayoutParams(0, -2, 1));
                    segBar.addView(outTab, new LinearLayout.LayoutParams(0, -2, 1));

                    LinearLayout reqBody = new LinearLayout(a);
                    reqBody.setOrientation(LinearLayout.VERTICAL);
                    LinearLayout.LayoutParams rblp = new LinearLayout.LayoutParams(-1, -2);
                    rblp.topMargin = t.dp(12);
                    reqCard.addView(reqBody, rblp);

                    Runnable[] renderReqTab = {null};
                    renderReqTab[0] = () -> {
                        boolean isIn = !showOutgoing;
                        inTab.setBackground(isIn ? roundBox(t.primary, 0, 999) : null);
                        inTab.setTextColor(isIn ? t.primaryContrast : t.textMuted);
                        inTab.setTypeface(t.face, isIn ? Typeface.BOLD : Typeface.NORMAL);
                        outTab.setBackground(!isIn ? roundBox(t.primary, 0, 999) : null);
                        outTab.setTextColor(!isIn ? t.primaryContrast : t.textMuted);
                        outTab.setTypeface(t.face, !isIn ? Typeface.BOLD : Typeface.NORMAL);

                        reqBody.removeAllViews();
                        List<JSONObject> items = isIn ? incoming : outgoing;
                        if (items.isEmpty()) {
                            LinearLayout emptyBox = new LinearLayout(a);
                            emptyBox.setOrientation(LinearLayout.VERTICAL);
                            emptyBox.setGravity(Gravity.CENTER_HORIZONTAL);
                            emptyBox.setPadding(t.dp(12), t.dp(18), t.dp(12), t.dp(10));

                            FrameLayout iconCircle = new FrameLayout(a);
                            iconCircle.setBackground(roundBox(t.bgSubtle, 0, 999));
                            ImageView icon = new ImageView(a);
                            icon.setImageResource(R.drawable.ic_person_add);
                            icon.setColorFilter(t.textMuted);
                            FrameLayout.LayoutParams ilp = new FrameLayout.LayoutParams(t.dp(22), t.dp(22));
                            ilp.gravity = Gravity.CENTER;
                            iconCircle.addView(icon, ilp);
                            emptyBox.addView(iconCircle, new LinearLayout.LayoutParams(t.dp(48), t.dp(48)));

                            TextView msg = new TextView(a);
                            msg.setText(isIn ? "받은 친구 요청이 없습니다." : "보낸 친구 요청이 없습니다.");
                            msg.setTextSize(13.5f);
                            msg.setTextColor(t.textMuted);
                            msg.setTypeface(t.face);
                            LinearLayout.LayoutParams tlp = new LinearLayout.LayoutParams(-2, -2);
                            tlp.topMargin = t.dp(10);
                            emptyBox.addView(msg, tlp);
                            reqBody.addView(emptyBox, new LinearLayout.LayoutParams(-1, -2));
                            return;
                        }
                        for (JSONObject req : items) {
                            String fid = str(req, "friendship_id");
                            String name = str(req, isIn ? "requester_name" : "target_name");
                            LinearLayout row = new LinearLayout(a);
                            row.setOrientation(LinearLayout.HORIZONTAL);
                            row.setGravity(Gravity.CENTER_VERTICAL);
                            row.setBackground(roundBox(t.bgSubtle, 0, 14));
                            row.setPadding(t.dp(12), t.dp(10), t.dp(12), t.dp(10));
                            row.addView(initialAvatar(name));
                            TextView tv = new TextView(a);
                            tv.setText(name);
                            tv.setTextSize(14.5f);
                            tv.setTextColor(t.textMain);
                            tv.setTypeface(t.face, Typeface.BOLD);
                            tv.setSingleLine(true);
                            tv.setEllipsize(TextUtils.TruncateAt.END);
                            row.addView(tv, new LinearLayout.LayoutParams(0, -2, 1));
                            String q = searchInput.getText().toString().trim();
                            if (isIn) {
                                TextView acc = softPillButton("수락", t.primarySoft, t.primary, () -> acceptRequest(p, fid, q));
                                LinearLayout.LayoutParams alp = new LinearLayout.LayoutParams(-2, -2);
                                alp.setMarginEnd(t.dp(6));
                                row.addView(acc, alp);
                                row.addView(softPillButton("거절", t.dangerSoft, t.danger, () -> rejectRequest(p, fid, q)));
                            } else {
                                row.addView(softPillButton("취소", t.dangerSoft, t.danger, () -> rejectRequest(p, fid, q)));
                            }
                            LinearLayout.LayoutParams rowLp = new LinearLayout.LayoutParams(-1, -2);
                            rowLp.bottomMargin = t.dp(8);
                            reqBody.addView(row, rowLp);
                        }
                    };
                    inTab.setOnClickListener(v -> {
                        showOutgoing = false;
                        renderReqTab[0].run();
                    });
                    outTab.setOnClickListener(v -> {
                        showOutgoing = true;
                        renderReqTab[0].run();
                    });
                    renderReqTab[0].run();

                    // 4. 친구 공유 대화 섹션
                    List<JSONObject> friends = rows(data, "friends");
                    LinearLayout secHead = new LinearLayout(a);
                    secHead.setOrientation(LinearLayout.HORIZONTAL);
                    secHead.setGravity(Gravity.CENTER_VERTICAL);
                    secHead.setPadding(t.dp(4), t.dp(4), t.dp(4), t.dp(10));
                    TextView secTitle = new TextView(a);
                    secTitle.setText("친구 공유 대화");
                    secTitle.setTextSize(14.5f);
                    secTitle.setTextColor(t.textMain);
                    secTitle.setTypeface(t.face, Typeface.BOLD);
                    secHead.addView(secTitle);
                    TextView countBadge = pillBadge(String.valueOf(friends.size()), t.primarySoft, t.primary);
                    LinearLayout.LayoutParams cblp = new LinearLayout.LayoutParams(-2, -2);
                    cblp.setMarginStart(t.dp(8));
                    secHead.addView(countBadge, cblp);
                    p.body.addView(secHead, new LinearLayout.LayoutParams(-1, -2));

                    if (friends.isEmpty()) {
                        LinearLayout emptyCard = card(p);
                        TextView empty = new TextView(a);
                        empty.setText("등록된 친구가 없습니다. 이름으로 검색해 친구 요청을 보내보세요.");
                        empty.setTextSize(13.5f);
                        empty.setTextColor(t.textMuted);
                        empty.setTypeface(t.face);
                        empty.setGravity(Gravity.CENTER);
                        empty.setPadding(t.dp(8), t.dp(12), t.dp(8), t.dp(12));
                        emptyCard.addView(empty, new LinearLayout.LayoutParams(-1, -2));
                    } else {
                        for (JSONObject f : friends) {
                            String fid = str(f, "friendship_id");
                            String sid = str(f, "shared_session_id");
                            String name = str(f, "friend_name");
                            boolean isMaster = f.optBoolean("is_master");
                            String roleDesc = isMaster ? "내 AI 세션 공유" : str(f, "master_name") + "의 AI 세션";

                            LinearLayout fCard = card(p);
                            fCard.setOrientation(LinearLayout.HORIZONTAL);
                            fCard.setGravity(Gravity.CENTER_VERTICAL);
                            fCard.setPadding(t.dp(14), t.dp(14), t.dp(14), t.dp(14));
                            fCard.addView(initialAvatar(name));

                            LinearLayout info = new LinearLayout(a);
                            info.setOrientation(LinearLayout.VERTICAL);
                            TextView title = new TextView(a);
                            title.setText(name);
                            title.setTextSize(15f);
                            title.setTextColor(t.textMain);
                            title.setTypeface(t.face, Typeface.BOLD);
                            title.setSingleLine(true);
                            title.setEllipsize(TextUtils.TruncateAt.END);
                            info.addView(title);

                            LinearLayout subRow = new LinearLayout(a);
                            subRow.setOrientation(LinearLayout.HORIZONTAL);
                            subRow.setGravity(Gravity.CENTER_VERTICAL);
                            LinearLayout.LayoutParams srl = new LinearLayout.LayoutParams(-2, -2);
                            srl.topMargin = t.dp(4);
                            TextView detail = new TextView(a);
                            detail.setText(roleDesc);
                            detail.setTextSize(12f);
                            detail.setTextColor(t.textMuted);
                            detail.setTypeface(t.face);
                            subRow.addView(detail);
                            TextView roleBadge = pillBadge(
                                    isMaster ? "마스터" : "게스트",
                                    isMaster ? t.secondarySoft : t.bgSubtle,
                                    isMaster ? t.secondarySoftReadable : t.textMuted);
                            LinearLayout.LayoutParams rbadgeLp = new LinearLayout.LayoutParams(-2, -2);
                            rbadgeLp.setMarginStart(t.dp(6));
                            subRow.addView(roleBadge, rbadgeLp);
                            info.addView(subRow, srl);
                            fCard.addView(info, new LinearLayout.LayoutParams(0, -2, 1));

                            TextView openBtn = softPillButton("대화", t.primarySoft, t.primary, () -> {
                                if (!sid.isEmpty()) {
                                    p.close();
                                    a.primary.open(sid);
                                }
                            });
                            LinearLayout.LayoutParams olp = new LinearLayout.LayoutParams(-2, -2);
                            olp.setMarginStart(t.dp(8));
                            olp.setMarginEnd(t.dp(6));
                            fCard.addView(openBtn, olp);

                            TextView delBtn = softPillButton("삭제", t.dangerSoft, t.danger, () ->
                                    Page.confirm(a, name + "님과의 친구 관계와 공유 대화를 삭제할까요?", "삭제", () ->
                                            p.save(
                                                    () -> api.delete("/v1/friends/" + Uri.encode(fid)),
                                                    ignored -> {
                                                        if (sid.equals(a.primary.sid())) a.primary.open("");
                                                        a.loadFriends();
                                                        loadFriendsPage(p, searchInput.getText().toString().trim());
                                                    })));
                            fCard.addView(delBtn);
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
                        empty.setText("검색 결과가 없습니다.");
                        empty.setTextSize(13f);
                        empty.setTextColor(t.textMuted);
                        empty.setTypeface(t.face);
                        empty.setPadding(t.dp(4), t.dp(12), t.dp(4), t.dp(4));
                        resultsBox.addView(empty);
                        return;
                    }
                    for (int i = 0; i < items.size(); i++) {
                        JSONObject u = items.get(i);
                        String ownerId = str(u, "owner_id");
                        String name = str(u, "display_name");
                        String rel = str(u, "relation");
                        String fid = str(u, "friendship_id");
                        LinearLayout row = new LinearLayout(a);
                        row.setOrientation(LinearLayout.HORIZONTAL);
                        row.setGravity(Gravity.CENTER_VERTICAL);
                        row.setBackground(roundBox(t.bgSubtle, 0, 14));
                        row.setPadding(t.dp(12), t.dp(10), t.dp(12), t.dp(10));
                        row.addView(initialAvatar(name));
                        TextView tv = new TextView(a);
                        tv.setText(name);
                        tv.setTextSize(14.5f);
                        tv.setTextColor(t.textMain);
                        tv.setTypeface(t.face, Typeface.BOLD);
                        tv.setSingleLine(true);
                        tv.setEllipsize(TextUtils.TruncateAt.END);
                        row.addView(tv, new LinearLayout.LayoutParams(0, -2, 1));
                        if ("none".equals(rel)) {
                            row.addView(softPillButton("친구 요청", t.primarySoft, t.primary, () ->
                                    p.save(
                                            () -> api.post("/v1/friends/requests", obj("target_owner_id", ownerId)),
                                            ignored -> {
                                                a.notice(name + "님에게 친구 요청을 보냈습니다.");
                                                a.loadFriends();
                                                loadFriendsPage(p, query);
                                            })));
                        } else if ("pending_sent".equals(rel)) {
                            row.addView(pillBadge("요청됨", t.bgSurface, t.textMuted));
                        } else if ("pending_received".equals(rel)) {
                            row.addView(softPillButton("수락", t.primarySoft, t.primary, () -> acceptRequest(p, fid, query)));
                        } else {
                            row.addView(pillBadge("친구", t.secondarySoft, t.secondarySoftReadable));
                        }
                        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-1, -2);
                        lp.topMargin = i == 0 ? t.dp(12) : t.dp(8);
                        resultsBox.addView(row, lp);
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
                            "AI 응답 시 이전 사람 간 대화(Silent) 맥락 포함",
                            includeCtx,
                            enabled -> p.save(
                                    () -> api.put("/v1/settings/lab", obj("shared_ai_include_context", enabled)),
                                    res -> a.notice(res.optBoolean("shared_ai_include_context")
                                            ? "AI 응답 시 이전 사람 간 대화(Silent) 맥락을 함께 전달합니다."
                                            : "AI에게 보낸 메시지 1건만 AI에 전달합니다.")));
                    p.text("켜짐: 직전 AI 응답 이후 Silent 모드로 두 사람이 주고받은 대화를 묶어 마스터 AI 세션에 전달합니다.\n"
                            + "꺼짐: AI에게 보낸 메시지 1건만 AI에 전달합니다.\n"
                            + "(내가 마스터인 공유 대화방에 즉시 적용됩니다.)");
                });
    }
}
