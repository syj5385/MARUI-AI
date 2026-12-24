package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.animation.ValueAnimator;
import android.content.Context;
import android.util.AttributeSet;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.time.Instant;
import java.util.*;

/** Unboxed progress belongs to the turn. The clock never rebinds a message or a WebView. */
public final class WorkProgress extends LinearLayout {
    private TextView heading, elapsed, lines;
    private LinearLayout dots;
    private long start;
    private boolean active, expanded;
    private String usageTurn = "";
    private JSONObject turn;
    private ValueAnimator animation;
    private final Runnable clock = this::tick;

    public WorkProgress(Context context, AttributeSet attrs) {
        super(context, attrs);
    }

    @Override
    protected void onFinishInflate() {
        super.onFinishInflate();
        heading = findViewById(R.id.workHeading);
        elapsed = findViewById(R.id.workElapsed);
        lines = findViewById(R.id.workLines);
        dots = findViewById(R.id.workDots);
    }

    static long timestamp(String iso) {
        try {
            return Instant.parse(iso).toEpochMilli();
        } catch (RuntimeException invalid) {
            return 0;
        }
    }

    static String report(JSONObject r, boolean next) {
        String current = str(r, "current", str(r, "message", str(r, "text")));
        int total = r.optInt("total", -1), count = r.optInt("completed", -1);
        if (total > 0 && count >= 0 && count <= total) current += " (" + count + "/" + total + ")";
        if (!str(r, "label").isEmpty()) current = str(r, "label") + " · " + current;
        if (next && !str(r, "next").isEmpty()) current += "\n" + str(r, "next");
        return current;
    }

    static String details(JSONObject t) {
        if (t.optBoolean("_reconnecting")) return "연결을 다시 확인하는 중…";
        if (t.optBoolean("cancel_requested")) return "중지 중…";
        if (Approvals.extending(t)) return "작업을 10분 더 진행할지 선택해 주세요.";
        for (JSONObject request : rows(t, "approvals"))
            if (request.has("vault_review")) return "비밀값 재승인 대기 중…";
        if (arr(t, "approvals").length() > 0) return "권한 승인 대기 중…";
        if (Approvals.count(t) > 0)
            return arr(child(t, "plan"), "approvals").length() > 0
                    ? "계획 실행 중 · 승인을 기다리고 있습니다."
                    : "권한 승인 대기 중…";
        for (JSONObject job : rows(t, "_workJobs"))
            if (job.optBoolean("question_pending")) return "추가 정보 입력 대기 중…";
        JSONObject plan = child(t, "plan");
        if ("approval".equals(str(plan, "phase"))) return "계획 승인 대기 중…";
        if ("queued".equals(str(t, "status"))) return "대기열에서 기다리는 중…";
        String phase = str(t, "_stage");
        String fallback = str(t, "progressText");
        if (fallback.isEmpty())
            fallback =
                    running(t)
                            ? "서버에서 요청을 준비하는 중…"
                            : !plan.has("phase") ? "서비스 응답 대기 중…" : "계획 실행 중…";
        if (phase.matches("preview|attachment|retry|error")) return fallback;
        List<JSONObject> active = new ArrayList<>();
        for (JSONObject r : rows(t, "reports"))
            if (r.optBoolean("active", true) && !report(r, false).isEmpty()) active.add(r);
        if (active.isEmpty()) return fallback;
        JSONObject first = active.get(0);
        if (active.size() > 1) return report(first, false) + "\n" + report(active.get(1), false);
        boolean stale =
                first.has("updated_at")
                        && System.currentTimeMillis() / 1000.0 - first.optDouble("updated_at") > 30;
        if (stale) return "최근 보고 · " + report(first, false) + "\n" + fallback;
        String result = report(first, true);
        if (phase.equals("tool_returned")) result += "\n" + fallback;
        return result;
    }

    private static long tokenValue(JSONObject source, String key) {
        Object value = source.opt(key);
        return value instanceof Number n ? n.longValue() : -1;
    }

    static JSONObject breakdown(JSONObject t) {
        for (JSONObject source : new JSONObject[] {t, child(t,"service_forward"), child(t,"marui_forward")})
            if (source.has("token_details")) return child(source,"token_details");
        return obj();
    }

    static String amount(long value) {
        return value < 0 ? "미집계" : String.format(Locale.US, "%,d", value);
    }

    static String breakdownText(JSONObject t) {
        JSONObject info = breakdown(t);
        JSONObject total = child(info,"total");
        StringBuilder b = new StringBuilder("\n\n토큰 사용량");
        JSONArray models = arr(info,"models");
        if (models.length()>0) {
            b.append("\n모델  ");
            for(int i=0;i<models.length();i++) {
                if(i>0) b.append(", ");
                b.append(models.optString(i));
            }
        }
        for (String key : new String[]{"main","auxiliary"}) {
            JSONObject part = child(info,key);
            if (part.length()==0 && !(key.equals("auxiliary") && info.optBoolean("has_auxiliary"))) continue;
            long input = tokenValue(part,"input_tokens"), cached = tokenValue(part,"cached_input_tokens");
            b.append(key.equals("main") ? "\n\n주호출" : "\n\n보조호출");
            b.append(" · 호출 횟수 ").append(amount(tokenValue(part,"model_calls")));
            b.append("\n일반 입력 ").append(amount(cached<0 ? -1 : input-cached))
                .append(" · 캐시 입력 ").append(amount(cached));
            b.append("\n출력 ").append(amount(tokenValue(part,"output_tokens")))
                .append(" · 추론 ").append(amount(tokenValue(part,"reasoning_output_tokens")));
        }
        long input=tokenValue(total,"input_tokens"), cached=tokenValue(total,"cached_input_tokens");
        long output=tokenValue(total,"output_tokens");
        if (input<0 || output<0) return b.append("\n세부 사용량 미집계").toString();
        b.append("\n\n전체 입력 ").append(amount(input)).append(" · 전체 출력 ").append(amount(output));
        b.append("\n캐시 적중률 ").append(input>0 && cached>=0
                ? String.format(Locale.US,"%.1f%%",100.0*cached/input) : "미집계");
        return b.append(" · 총 토큰 ").append(amount(input+output))
                .append("\n캐시는 입력에, 추론은 출력에 포함됩니다.").toString();
    }

    static String tokenSummary(JSONObject t) {
        long input = -1, output = -1;
        for (JSONObject totals :
                new JSONObject[] {
                    child(t, "token_totals"),
                    child(child(t, "service_forward"), "token_totals"),
                    child(child(t, "marui_forward"), "token_totals")
                }) {
            long inp = tokenValue(totals, "input_tokens");
            long out = tokenValue(totals, "output_tokens");
            if (inp >= 0 && out >= 0) {
                input = inp;
                output = out;
                break;
            }
        }
        if (input < 0 || output < 0) {
            long sumIn = 0, sumOut = 0;
            boolean found = false;
            JSONObject usage = child(t, "usage");
            for (JSONObject part : new JSONObject[] {usage, child(usage, "auxiliary")}) {
                long inp = tokenValue(part, "input_tokens");
                long out = tokenValue(part, "output_tokens");
                if (inp >= 0 && out >= 0) {
                    sumIn += inp;
                    sumOut += out;
                    found = true;
                }
            }
            if (found) {
                input = sumIn;
                output = sumOut;
            }
        }
        if (input < 0 || output < 0) return "";
        long cached = tokenValue(child(breakdown(t),"total"),"cached_input_tokens");
        if (cached < 0 || cached > input)
            return " [↓ " + amount(output) + " / ↑ 전체 " + amount(input) + " / C 미집계]";
        return " [↓ " + amount(output) + " / ↑ " + amount(input-cached)
                + (cached==0 ? "" : " / C " + amount(cached)) + "]";
    }

    static String summary(JSONObject t) {
        JSONObject service = child(t, "service_forward");
        if (service.length() == 0) service = child(t, "marui_forward");
        JSONObject plan = child(t, "plan");
        long from = timestamp(str(t, "created_at"));
        long end = timestamp(str(service, "completed_at", str(t, "completed_at")));
        long seconds = from > 0 && end >= from ? Math.round((end - from) / 1000.0) : 0;
        String status = str(service, "status", str(t, "status"));
        String phase = str(plan, "phase");
        if (phase.equals("summary_failed") || phase.equals("cancelled")) status = phase;
        JSONArray steps = arr(plan, "step_statuses");
        for (int i = 0; i < steps.length(); i++)
            if (steps.optString(i).matches("failed|timed_out|unknown|cancelled"))
                status = steps.optString(i);
        if (t.has("job") || status.isEmpty()) return "";
        String tokens = tokenSummary(t);
        if (seconds < 10
                && arr(t, "reports").length() == 0
                && service.length() == 0
                && !t.has("service_batch")
                && plan.length() == 0
                && tokens.isEmpty()
                && status.equals("completed")
                && !child(t, "message").has("clarification")) return "";
        String subject =
                plan.length() > 0
                        ? "계획"
                        : str(service, "display_name", t.has("service_batch") ? "서비스" : "작업");
        for (JSONObject r : rows(t, "reports"))
            if (!str(r, "title").isEmpty() && str(r, "task_id").equals(str(service, "task_id"))) {
                subject = str(r, "title");
                break;
            }
        boolean waiting = child(t, "message").has("clarification");
        for (JSONObject entry : rows(child(t, "service_batch"), "parts")) {
            String part = str(entry, "status");
            if (part.matches("failed|cancelled|timed_out|unknown")) status = part;
            if (part.equals("awaiting_confirmation")) waiting = true;
        }
        if (waiting) status = "awaiting_confirmation";
        String result =
                switch (status) {
                    case "completed" -> "✓ " + subject + " · 완료";
                    case "awaiting_confirmation" -> "• " + subject + " · 확인 대기";
                    case "cancelled" -> "• " + subject + " · 취소";
                    case "timed_out" -> "⚠ " + subject + " · 시간 초과";
                    default -> "⚠ " + subject + " · 처리 실패";
                };
        return result + (seconds > 0 ? " (" + seconds + "초)" : "") + tokens;
    }

    void bind(Appearance t, JSONObject data) {
        turn = data;
        active = RunWatcher.pending(data);
        String summary = active ? "" : summary(data);
        setVisibility(active || !summary.isEmpty() ? VISIBLE : GONE);
        findViewById(R.id.workHeader).setVisibility(active ? VISIBLE : GONE);
        boolean waiting =
                active && Approvals.count(data) > 0 && !data.optBoolean("cancel_requested");
        heading.setText(waiting ? (Approvals.extending(data) ? "시간 연장 대기 중" : "승인 대기 중") : "실행 중");
        heading.setTextColor(waiting ? t.approvalEmphasis : t.text);
        heading.setTextSize(t.cardFont * .92f);
        lines.setTextSize(t.cardFont * .92f);
        elapsed.setTextSize(t.cardFont * .84f);
        if (active) {
            long created = timestamp(str(data, "created_at"));
            start = created > 0 ? created : data.optLong("_received", System.currentTimeMillis());
            for (int i = 0; i < 3; i++)
                dots.getChildAt(i).setBackground(t.shape(t.accent, 8, false));
            updateText();
        }
        String id = str(data,"turn_id");
        if (!id.equals(usageTurn) || active) expanded = false;
        usageTurn = id;
        boolean hasTokens = !active && !tokenSummary(data).isEmpty();
        if (!active && !summary.isEmpty()) {
            boolean failed = "failed".equals(str(data, "status"));
            lines.setBackground(
                    t.strokeShape(
                            failed ? t.dangerSoft : t.secondarySoft,
                            12,
                            failed ? t.danger : t.border));
            lines.setTextColor(failed ? t.danger : t.secondarySoftReadable);
            lines.setPadding(t.dp(12), t.dp(7), t.dp(12), t.dp(7));
            lines.setText(summary + (expanded && hasTokens ? breakdownText(data) : ""));
        } else {
            lines.setBackground(null);
            lines.setTextColor(t.textMuted);
            lines.setPadding(0, 0, 0, 0);
        }
        lines.setOnClickListener(hasTokens ? v -> {
            expanded = !expanded;
            lines.setText(summary + (expanded ? breakdownText(data) : ""));
        } : null);
        lines.setClickable(hasTokens);
        lines.setFocusable(hasTokens);
        sync();
    }

    private void updateText() {
        long seconds = Math.max(0, (System.currentTimeMillis() - start) / 1000);
        elapsed.setText(String.format(Locale.ROOT, "%d:%02d", seconds / 60, seconds % 60));
        String detail = details(turn);
        if (!detail.contentEquals(lines.getText())) lines.setText(detail);
    }

    private void tick() {
        if (!active || !isShown()) return;
        updateText();
        postDelayed(clock, 1000);
    }

    private void sync() {
        removeCallbacks(clock);
        if (!active || !isAttachedToWindow() || !isShown() || getWindowVisibility() != VISIBLE) {
            if (animation != null) animation.cancel();
            animation = null;
            return;
        }
        postDelayed(clock, 1000);
        if (animation != null || !ValueAnimator.areAnimatorsEnabled()) return;
        animation = ValueAnimator.ofFloat(0, 1);
        animation.setRepeatCount(ValueAnimator.INFINITE);
        animation.setInterpolator(null);
        animation.setDuration(1200);
        animation.addUpdateListener(
                anim -> {
                    for (int i = 0; i < 3; i++) {
                        double phase = anim.getAnimatedFraction() - .15 * i;
                        float pulse = (float) Math.max(0, Math.sin(phase * 2 * Math.PI));
                        View dot = dots.getChildAt(i);
                        dot.setAlpha(.35f + .65f * pulse);
                        dot.setTranslationY(-pulse * dot.getHeight() * .55f);
                    }
                });
        animation.start();
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        sync();
    }

    @Override
    protected void onWindowVisibilityChanged(int visibility) {
        super.onWindowVisibilityChanged(visibility);
        sync();
    }

    @Override
    protected void onVisibilityChanged(View changed, int visibility) {
        super.onVisibilityChanged(changed, visibility);
        sync();
    }

    @Override
    protected void onDetachedFromWindow() {
        removeCallbacks(clock);
        if (animation != null) animation.cancel();
        animation = null;
        super.onDetachedFromWindow();
    }
}
