package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.text.InputType;
import android.widget.*;

import org.json.*;

import java.time.*;
import java.util.*;

/**
 * One stateful native editor for a shared_expense artifact. Only the explicit confirmation action
 * may submit a sheet write. Resume only reads state.
 */
final class Expense {
    final Page page;
    final Gateway api;
    final String path;
    final MainActivity a;
    String doc = "",
            date = LocalDate.now(ZoneId.of("Asia/Seoul")).toString(),
            payment = "",
            category = "공동 식비",
            item = "",
            amount = "",
            memo = "";
    String signature = "", request = "";

    Expense(MainActivity activity, String url) {
        a = activity;
        api = a.api;
        path = url;
        page = new Page(a, "공동생활비");
    }

    void restore() {
        page.load(() -> child(api.get(path + "/state"), "state"), this::show);
    }

    void show(JSONObject state) {
        page.clear();
        if (state.optJSONObject("draft") != null) {
            JSONObject d = child(state, "draft"), e = child(d, "entry");
            date = str(e, "date", date);
            doc = str(e, "spreadsheet_id", doc);
            payment = str(e, "payment_method", payment);
            category = str(e, "category", category);
            item = str(e, "item", item);
            amount = str(e, "amount", amount);
            memo = str(e, "memo", memo);
            page.heading("Google Sheets에 저장할 내용");
            page.text(str(e, "tab") + " · 문서 끝자리 " + doc.substring(Math.max(0, doc.length() - 6)));
            page.text(
                    date + "\n" + payment + " · " + category + "\n" + item + " · " + amount + "원\n"
                            + memo);
            JSONObject args = obj("draft_id", str(d, "draft_id"), "version", str(d, "version"));
            page.action("수정", () -> submit("cancel", args));
            page.action("확인하고 저장", () -> submit("confirm", args));
            return;
        }
        JSONObject receipt = child(state, "receipt");
        if (receipt.length() > 0) {
            JSONObject e = child(receipt, "entry");
            doc = str(e, "spreadsheet_id", doc);
            page.heading("저장 확인 완료");
            page.text(str(e, "item") + " · " + str(e, "amount") + "원 · " + str(receipt, "range"));
            amount = "";
            item = "";
            memo = "";
        }
        TextView status = page.text("문서와 합계를 불러오는 중…");
        JSONObject read = obj("request_id", uid(), "inputs", obj("date", date, "spreadsheet", doc));
        a.run(
                () -> api.post(path + "/expense/refresh", read),
                result -> {
                    if (!page.open()) return;
                    status.setText("");
                    form(result);
                },
                e -> {
                    if (page.open()) {
                        status.setText("조회 실패 · " + a.error(e));
                        page.action("새로고침", this::restore);
                    }
                });
    }

    void form(JSONObject r) {
        List<String> names = new ArrayList<>(),
                ids = new ArrayList<>(),
                methods = new ArrayList<>();
        for (JSONObject d : rows(r, "documents")) {
            String id = str(d, "spreadsheet_id");
            ids.add(id);
            names.add(str(d, "title", "문서 · …" + id.substring(Math.max(0, id.length() - 6))));
        }
        if (ids.isEmpty()) {
            page.text("연결된 문서가 없습니다.");
            page.action("새로고침", this::restore);
            return;
        }
        String selected = str(r, "selected", "");
        if (selected.isEmpty()) {
            names.add(0, "문서를 선택하세요");
            ids.add(0, "");
        }
        doc = selected;
        page.select("저장할 문서", names, ids.indexOf(doc), i -> doc = ids.get(i));
        EditText day = page.input("거래일 (YYYY-MM-DD)", date, 10);
        JSONArray options = arr(r, "payment_methods");
        for (int i = 0; i < options.length(); i++) methods.add(options.optString(i));
        if (methods.isEmpty()) methods.addAll(Arrays.asList("생활비통장", "기타"));
        if (!methods.contains(payment)) payment = methods.get(0);
        page.select("결제수단", methods, methods.indexOf(payment), i -> payment = methods.get(i));
        List<String> groups =
                Arrays.asList("공동 식비", "생활용품", "관리비", "OTT 및 통신비", "기름값", "여행비", "비상금", "보험", "기타");
        page.select("분류", groups, groups.indexOf(category), i -> category = groups.get(i));
        EditText won = page.input("금액 (원)", amount, 10);
        won.setInputType(InputType.TYPE_CLASS_NUMBER);
        EditText title = page.input("항목", item, 120), note = page.input("메모 (선택)", memo, 400);
        Runnable collect =
                () -> {
                    amount = won.getText().toString();
                    date = day.getText().toString();
                    item = title.getText().toString();
                    memo = note.getText().toString();
                };
        JSONObject summary = child(r, "summary");
        if (summary.length() > 0) {
            page.heading(str(summary, "period") + " · 회계월 합계 " + str(summary, "total") + "원");
            for (JSONObject e : rows(summary, "recent"))
                page.text(str(e, "date") + " · " + str(e, "item") + " · " + str(e, "amount") + "원");
        }
        page.action(
                "새로고침",
                () -> {
                    collect.run();
                    restore();
                });
        page.action(
                "업로드 내용 확인",
                () -> {
                    collect.run();
                    if (doc.isEmpty()
                            || item.trim().isEmpty()
                            || !amount.matches("[0-9]{1,10}")
                            || Long.parseLong(amount) < 1
                            || Long.parseLong(amount) > 1000000000L) {
                        a.notice("문서, 항목과 금액을 확인하세요.");
                        return;
                    }
                    try {
                        LocalDate.parse(date);
                    } catch (Exception e) {
                        a.notice("거래일을 확인하세요.");
                        return;
                    }
                    submit(
                            "prepare",
                            obj(
                                    "spreadsheet",
                                    doc,
                                    "date",
                                    date,
                                    "item",
                                    item,
                                    "amount",
                                    amount,
                                    "category",
                                    category,
                                    "payment_method",
                                    payment,
                                    "memo",
                                    memo));
                });
    }

    void submit(String op, JSONObject inputs) {
        if (page.saving) return;
        String next = op + inputs;
        if (!next.equals(signature)) {
            signature = next;
            request = uid();
        }
        JSONObject body = obj("request_id", request, "inputs", inputs);
        page.lock(true);
        a.run(
                () -> api.post(path + "/expense/" + op, body),
                r -> {
                    page.lock(false);
                    signature = "";
                    if (page.open()) show(r);
                },
                e -> {
                    page.lock(false);
                    if (!page.open()) return;
                    if (op.equals("confirm")) {
                        page.clear();
                        page.text("저장 여부 확인이 필요합니다. " + a.error(e));
                        page.action("상태 다시 확인", this::restore);
                    } else a.notice(a.error(e));
                });
    }
}
