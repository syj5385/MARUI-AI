package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.*;
import android.text.TextUtils;
import android.view.*;
import android.widget.*;
import androidx.recyclerview.widget.RecyclerView;
import org.json.*;

/** The adapter keeps the chronological turns. Only the presentation groups replies. */
final class IntentTimeline {
    private static void protectTitle(Appearance t, TextView title) {
        if (t.chipForeground == Color.WHITE) title.setBackground(t.shape(0xddffffff, 8, false));
    }

    private static TextView summary(Chat c) {
        TextView title = text(c,"",1.04f,Color.BLACK);
        protectTitle(c.a.theme, title);
        title.setMaxLines(1);
        title.setEllipsize(TextUtils.TruncateAt.END);
        title.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
        title.setMinHeight(c.a.theme.dp(32));
        return title;
    }

    private static int chipInk(Appearance t) {
        return Appearance.readable("pure-white".equals(t.themeId) ? t.primary : t.secondary,
                t.chipBackground, t.chipForeground);
    }

    static final int AXIS_DP = 17;
    static final String KEY = "marui-chat-style";

    static boolean active(Chat c) {
        if (!c.current.isNull("shared")) return false;
        // Existing sessions have no saved style. Never write the old device preference.
        String style = str(c.current, "chat_style");
        if (style.isEmpty()) style = c.a.theme.prefs.getString(KEY, "original");
        return "intent".equals(style);
    }

    static void reset(MessageLayout row, boolean keepEditor) {
        row.dismissFailure = null;
        LinearLayout pin = row.findViewById(R.id.intentHeader);
        if (row.rail != null) {
            // Put the existing request views back before RecyclerView reuses this row.
            View raw = row.findViewById(R.id.user);
            ((ViewGroup) raw.getParent()).removeView(raw);
            row.restoreRequestSpacing.run();
            row.restoreRequestSpacing = null;
            row.addView(raw,1);
            raw.findViewById(R.id.meta).setVisibility(View.VISIBLE);
        }
        pin.removeAllViews();
        pin.setVisibility(View.GONE);
        row.restoreAnswer();
        View ask=row.findViewById(R.id.intentAsk);
        if (!keepEditor && ask!=null) ask.setVisibility(View.GONE);
        row.rail = null;
    }

    // A sticky header can move without invalidating the cached display list of its row.
    // Draw in viewport coordinates on each list draw, including cached rows returning to view.
    static final class Rails extends RecyclerView.ItemDecoration {
        private final Paint stroke = new Paint();

        @Override public void onDrawOver(Canvas canvas, RecyclerView list, RecyclerView.State state) {
            for (int i = 0; i < list.getChildCount(); i++) {
                if (!(list.getChildAt(i) instanceof MessageLayout row)
                        || row.rail == null || row.getVisibility() != View.VISIBLE) continue;
                View header = row.findViewById(R.id.intentHeader);
                if (header.getVisibility() != View.VISIBLE) continue;
                Appearance t = row.rail;
                float x = row.getX() + t.dp(AXIS_DP);
                float top = row.getY() + header.getY();
                float start = top + header.getPaddingTop() + t.dp(35);
                float end = row.hiddenAnswer ? top + header.getHeight() : row.getY() + row.getHeight();
                if (end <= start) continue;
                stroke.setColor(Color.BLACK);
                stroke.setStrokeWidth(t.dp(1.5f));
                canvas.drawLine(x,start,x,end,stroke);
            }
        }
    }

    static void pin(RecyclerView list) {
        for (int i = 0; i < list.getChildCount(); i++)
            if (list.getChildAt(i) instanceof MessageLayout row) row.pinHeader();
    }

    private static TextView text(Chat c, String value, float scale, int color) {
        TextView v = new TextView(c.a);
        v.setText(value);
        v.setTextSize(c.a.theme.font * scale);
        v.setTextColor(color);
        v.setTypeface(c.a.theme.face, Typeface.BOLD);
        v.setGravity(Gravity.CENTER_VERTICAL);
        return v;
    }

    static boolean failed(JSONObject t) {
        return str(t,"status").matches("failed|cancelled|timed_out|unknown");
    }

    static String reason(JSONObject t) {
        return switch (str(t,"status")) {
            case "cancelled" -> "응답 중단";
            case "timed_out" -> "응답 시간 초과";
            case "unknown" -> "결과 확인 필요";
            default -> "응답 실패";
        };
    }

    static boolean hidden(Chat c, JSONObject t) {
        return failed(t) && c.a.account.getBoolean("dismissed:"+str(t,"turn_id"),false);
    }

    private static void dismiss(Chat c, JSONObject t) {
        String id = str(t,"turn_id"), key = "dismissed:"+id;
        if (hidden(c,t)) return;
        var prefs = c.a.account;
        Runnable refresh = () -> {
            int i = c.transcript.find(id);
            if (i>=0) c.transcript.refreshRow(i);
        };
        prefs.edit().putBoolean(key,true).apply();
        refresh.run();
        Button undo = new Button(c.a);
        undo.setText("이 기기에서 삭제됨   ·   실행 취소");
        undo.setTextColor(c.a.theme.textMain);
        undo.setBackground(c.a.theme.shape(c.a.theme.bgSurface,16,true));
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(-2,-2,Gravity.CENTER_HORIZONTAL|Gravity.BOTTOM);
        lp.bottomMargin = c.a.theme.dp(92);
        FrameLayout stage = c.topics.stage;
        stage.addView(undo,lp);
        undo.setOnClickListener(v -> {
            prefs.edit().remove(key).apply();
            stage.removeView(undo);
            refresh.run();
        });
        stage.postDelayed(() -> stage.removeView(undo),5000);
    }

    static void failure(Chat c, LinearLayout parent, JSONObject t, boolean nested) {
        Appearance theme = c.a.theme;
        LinearLayout bar = new LinearLayout(c.a);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setPadding(0,0,0,0);
        parent.addView(bar,-1,-2);
        int tone = switch (str(t, "status")) {
            case "cancelled" -> theme.textMuted;
            case "failed" -> theme.red;
            default -> theme.secondary;
        };
        int ink = nested ? Appearance.readable(tone, theme.bgBase, theme.textMain)
                : Appearance.readable(tone, theme.chipBackground, theme.chipForeground);
        TextView status = text(c, reason(t), .8f, ink);
        bar.addView(status,new LinearLayout.LayoutParams(0,-2,1));
        c.button(bar,"재시도",()->Page.confirm(c.a,
                "이미 실행된 작업이 있는지 확인하세요. 원래 요청을 다시 보낼까요?",
                "재시도",()->c.command(t,"retry")));
        if (nested) c.button(bar,"수정",()->{
            String id = str(t,"intent_parent"), input = str(child(t,"input"),"content");
            Runnable edit = () -> {
                c.draft.replies.put(id,input);
                int pos = c.transcript.find(id);
                if (pos<0) return;
                View root = c.history.findViewByPosition(pos);
                if (root == null) return;
                ChatPrompt field = root.findViewById(R.id.topicPrompt);
                field.setText(input);
                field.setSelection(input.length());
                field.requestFocus();
                c.a.keyboard(true);
            };
            if (c.draft.replies.containsKey(id)) Page.confirm(c.a,"작성 중인 초안을 바꿀까요?","바꾸기",edit);
            else edit.run();
        });
        c.button(bar,"삭제",()->dismiss(c,t));
        if (!nested) {
            for (int i = 1; i < bar.getChildCount(); i++)
                if (bar.getChildAt(i) instanceof Button button) button.setTextColor(theme.chipAction);
        }
        View container = parent;
        while (!(container instanceof MessageLayout) && container.getParent() instanceof View v)
            container = v;
        if (container instanceof MessageLayout row) row.dismissFailure = () -> dismiss(c,t);
    }

    private static void editChip(Chat c, JSONObject turn, String label) {
        String sid = c.sid(), id = str(turn, "turn_id"), path = c.turn(turn) + "/intent-chip";
        JSONArray words = arr(child(turn, "intent_chip"), "keywords");
        Page page = new Page(c.a, "요청 칩 편집", Page.Size.SHEET);
        Appearance t = page.t;
        page.page.findViewById(R.id.close).setOnClickListener(v -> { if (!page.saving) page.close(); });
        LinearLayout header = page.page.findViewById(R.id.pageHeader);
        TextView restore = text(c, "원문 복원", .82f, t.textMuted);
        restore.setBackground(t.pill(t.bgSubtle, 0));
        restore.setPadding(t.dp(10), 0, t.dp(10), 0);
        header.addView(restore, header.indexOfChild(page.page.findViewById(R.id.close)),
                new LinearLayout.LayoutParams(-2, t.dp(36)));

        page.body.addView(text(c, "실시간 칩 미리보기", .82f, t.textMuted));
        LinearLayout sample = new LinearLayout(c.a);
        sample.setGravity(Gravity.CENTER_VERTICAL);
        sample.setPadding(t.dp(12), t.dp(12), t.dp(12), t.dp(12));
        sample.setBackground(t.strokeShape(t.chipBackground, 14, Color.BLACK));
        LinearLayout.LayoutParams space = new LinearLayout.LayoutParams(-1, -2);
        space.setMargins(0, t.dp(8), 0, t.dp(14));
        page.body.addView(sample, space);
        sample.setOrientation(LinearLayout.VERTICAL);
        TextView preview = summary(c);
        Tags tags = new Tags(c, new JSONArray());
        sample.addView(new ChipHeading(c, turn, preview, null, tags),-1,-2);

        LinearLayout caption = new LinearLayout(c.a);
        page.body.addView(caption,-1,-2);
        caption.addView(text(c,"제목",.94f,t.textMain),new LinearLayout.LayoutParams(0,-2,1));
        TextView titleCount = text(c,"",.82f,t.textMuted);
        caption.addView(titleCount);
        LinearLayout titleBox = new LinearLayout(c.a);
        titleBox.setGravity(Gravity.CENTER_VERTICAL);
        page.body.addView(titleBox,-1,-2);
        int end = label.offsetByCodePoints(0, Math.min(40, label.codePointCount(0, label.length())));
        EditText title = chipField(page,titleBox,"제목",label.substring(0,end),40,titleCount);
        TextView clear = text(c,"×",1.2f,t.textMuted);
        clear.setContentDescription("제목 지우기");
        clear.setGravity(Gravity.CENTER);
        clear.setOnClickListener(v -> { title.setText(""); title.requestFocus(); });
        titleBox.addView(clear,t.dp(40),t.dp(44));
        TextView hint = text(c,"키워드 (선택 · 최대 2개, 각 16자)",.84f,t.textMuted);
        hint.setPadding(0,t.dp(14),0,t.dp(6));
        page.body.addView(hint);
        LinearLayout columns = new LinearLayout(c.a);
        page.body.addView(columns,-1,-2);
        EditText first = keywordField(c,page,columns,words.optString(0,""),1);
        EditText second = keywordField(c,page,columns,words.optString(1,""),2);
        Runnable refresh = () -> {
            String name = title.getText().toString().trim();
            preview.setText(name.isEmpty() ? "제목" : name);
            JSONArray previewWords = new JSONArray();
            for (EditText field : new EditText[]{first,second}) {
                String value = field.getText().toString().trim();
                if (!value.isEmpty()) previewWords.put(value);
            }
            tags.setWords(c, previewWords);
        };
        for (EditText field : new EditText[]{title,first,second}) VaultLinks.watch(field,refresh);
        refresh.run();
        restore.setOnClickListener(v -> {
            title.setText(label.substring(0,end));
            first.setText(words.optString(0,""));
            second.setText(words.optString(1,""));
        });
        Button cancel = page.action("취소", page::close);
        Button save = page.action("저장", () -> {
            String name = title.getText().toString().trim();
            if (name.isEmpty() || name.codePointCount(0, name.length()) > 40) {
                title.setError("제목을 1~40자로 입력하세요.");
                title.requestFocus();
                return;
            }
            JSONArray keywords = new JSONArray();
            for (EditText field : new EditText[]{first, second}) {
                String word = field.getText().toString().trim();
                if (word.isEmpty()) continue;
                if (word.codePointCount(0, word.length()) > 16 || word.equals(keywords.optString(0, ""))) {
                    field.setError("서로 다른 키워드를 각각 16자 이내로 입력하세요.");
                    field.requestFocus();
                    return;
                }
                keywords.put(word);
            }
            JSONObject payload = obj("title", name, "keywords", keywords);
            page.save(() -> c.a.api.put(path, payload), result -> {
                page.close();
                if (!sid.equals(c.sid())) return;
                int index = c.transcript.find(id);
                if (index < 0) return;
                set(c.transcript.items.get(index), "intent_chip", child(result, "intent_chip"));
                c.transcript.refreshRow(index);
            });
        });
        LinearLayout.LayoutParams left = new LinearLayout.LayoutParams(0,t.dp(48),1);
        left.setMarginEnd(t.dp(10));
        cancel.setLayoutParams(left);
        cancel.setBackground(t.shape(t.bgSubtle,12,false));
        cancel.setTextColor(t.textMain);
        save.setLayoutParams(new LinearLayout.LayoutParams(0,t.dp(48),2));
        save.setBackground(t.shape(t.primary,12,false));
        save.setTextColor(t.primaryContrast);
    }

    private static EditText keywordField(Chat c, Page p, LinearLayout row, String value, int index) {
        Appearance t = p.t;
        LinearLayout column = new LinearLayout(c.a);
        column.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0,-2,1);
        if (index==2) lp.setMarginStart(t.dp(8));
        row.addView(column,lp);
        LinearLayout box = new LinearLayout(c.a);
        box.setGravity(Gravity.CENTER_VERTICAL);
        column.addView(box,-1,-2);
        TextView hash = text(c,"#",1f,t.approvalAction);
        hash.setPadding(t.dp(10),0,0,0);
        box.addView(hash);
        TextView counter = text(c,"",.78f,t.textMuted);
        counter.setGravity(Gravity.END);
        column.addView(counter,-1,-2);
        return chipField(p,box,"키워드 "+index,value,16,counter);
    }

    private static EditText chipField(Page p, LinearLayout box, String name, String value, int limit, TextView count) {
        Appearance t = p.t;
        box.setBackground(t.shape(t.bgSubtle,12,true));
        EditText field = (EditText)p.a.getLayoutInflater().inflate(R.layout.item_input,box,false);
        t.paint(field);
        field.setBackground(null);
        field.setSaveEnabled(false);
        field.setSingleLine(true);
        field.setHint(name);
        field.setContentDescription(name);
        field.setPadding(t.dp(8),0,t.dp(4),0);
        box.addView(field,new LinearLayout.LayoutParams(0,-2,1));
        VaultLinks.watch(field,()->{
            String input = field.getText().toString();
            int n = input.codePointCount(0,input.length());
            count.setText(n+" / "+limit);
            count.setTextColor(n>limit ? t.danger : t.textMuted);
        });
        field.setText(value);
        return field;
    }

    // Follow-ups are separate child views. The marker ends with the request, before the answer.
    static void styleFollowUp(LinearLayout request, Appearance t) {
        LinearLayout.LayoutParams lp = (LinearLayout.LayoutParams) request.getLayoutParams();
        lp.width = ViewGroup.LayoutParams.MATCH_PARENT;
        lp.gravity = Gravity.START;
        android.graphics.drawable.LayerDrawable rail = new android.graphics.drawable.LayerDrawable(
                new android.graphics.drawable.Drawable[]{new android.graphics.drawable.ColorDrawable(t.primary)});
        rail.setLayerWidth(0, Math.max(1, t.dp(3)));
        rail.setLayerGravity(0, Gravity.START | Gravity.FILL_VERTICAL);
        request.setBackground(rail);
        request.setPaddingRelative(t.dp(10), 0, 0, t.dp(4));
        TextView author = request.findViewById(R.id.author);
        author.setText("나");
        author.setTextColor(t.approvalEmphasis);
        author.setBackground(t.shape(t.primarySoft, 5, false));
        author.setPadding(t.dp(6), t.dp(2), t.dp(6), t.dp(2));
        TextView stamp = request.findViewById(R.id.time);
        String time = stamp.getText().toString();
        stamp.setContentDescription(time);
        stamp.setText(time.substring(Math.max(0, time.length() - 5)));
        stamp.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        TextView text = request.findViewById(R.id.requestText);
        text.setTypeface(t.face, Typeface.BOLD);
        text.setTextSize(t.cardFont);
        request.<ImageButton>findViewById(R.id.copy).setColorFilter(t.approvalAction);
    }

    private static void chipAction(Chat c, LinearLayout tools, int icon, String label, Runnable run) {
        Appearance t = c.a.theme;
        ImageButton action = new ImageButton(c.a);
        action.setBackground(null);
        int pad = t.dp(9);
        action.setPadding(pad,pad,pad,pad);
        action.setScaleType(ImageView.ScaleType.FIT_CENTER);
        action.setImageResource(icon);
        action.setColorFilter(t.chipAction);
        action.setContentDescription(label);
        action.setTooltipText(label);
        action.setOnClickListener(v -> run.run());
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(t.dp(32), t.dp(32));
        if (tools.getChildCount() > 0) lp.setMarginStart(t.dp(3));
        tools.addView(action, lp);
    }

    static void bind(Chat c, MessageLayout row, JSONObject turn, String input) {
        Appearance t = c.a.theme;
        String id = str(turn, "turn_id");
        String key = "intent:" + id;
        JSONObject chip = child(turn, "intent_chip");
        String fallback = input.replace('\n',' ').trim();
        if (fallback.isEmpty()) fallback = "첨부 파일";
        if (fallback.codePointCount(0,fallback.length()) > 60)
            fallback = fallback.substring(0,fallback.offsetByCodePoints(0,60)) + "…";
        String label = str(chip, "title", fallback);
        LinearLayout pin = row.findViewById(R.id.intentHeader);
        pin.setVisibility(View.VISIBLE);
        pin.setBackgroundColor(t.bgBase);
        pin.setOutlineProvider(null); // z-order above the answer, without an elevation shadow
        pin.setOrientation(LinearLayout.HORIZONTAL);
        pin.setGravity(Gravity.TOP);
        ImageView mark = new ImageView(c.a);
        mark.setScaleType(ImageView.ScaleType.CENTER);
        mark.setPadding(0,0,0,0);
        LinearLayout.LayoutParams marker = new LinearLayout.LayoutParams(t.dp(24), t.dp(24));
        marker.setMargins(t.dp(AXIS_DP-12),t.dp(8),t.dp(8),0);
        pin.addView(mark, marker);
        int leftInset = marker.leftMargin + marker.width + marker.rightMargin;
        LinearLayout card = new LinearLayout(c.a);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(t.strokeShape(t.chipBackground, 17, Color.BLACK));
        card.setPadding(t.dp(12),t.dp(4),t.dp(12),t.dp(4));
        pin.addView(card,new LinearLayout.LayoutParams(0,-2,1));
        TextView title = summary(c);
        ImageButton arrow = new ImageButton(c.a);
        arrow.setBackground(null);
        arrow.setPadding(0,0,0,0);
        arrow.setColorFilter(chipInk(t));
        card.addView(new ChipHeading(c, turn, title, arrow, new Tags(c, arr(chip,"keywords"))),-1,-2);
        LinearLayout tools = new LinearLayout(c.a);
        tools.setGravity(Gravity.END | Gravity.CENTER_VERTICAL);
        chipAction(c, tools, R.drawable.ic_copy, "원문 복사", () -> c.a.copy(input));
        chipAction(c, tools, R.drawable.ic_reload, "다시 보내기", () -> {
            Runnable fill = () -> {
                c.prompt.setText(input);
                c.expand();
            };
            if (c.prompt.length() > 0 && !input.contentEquals(c.prompt.getText()))
                Page.confirm(c.a,"작성 중인 내용을 이 질문으로 바꿀까요?", "바꾸기", fill);
            else fill.run();
        });
        if (str(turn, "intent_parent").isEmpty())
            chipAction(c, tools, R.drawable.ic_edit, "편집", () -> editChip(c, turn, label));


        // The raw text and file names stay inside the question, even while pinned.
        View raw = row.findViewById(R.id.user);
        row.removeView(raw);
        raw.setBackground(null);
        raw.findViewById(R.id.meta).setVisibility(View.GONE);
        LinearLayout.LayoutParams spacing = (LinearLayout.LayoutParams)raw.getLayoutParams();
        int bottom = spacing.bottomMargin, padding = raw.getPaddingBottom();
        int left = raw.getPaddingLeft(), right = raw.getPaddingRight();
        row.restoreRequestSpacing = () -> {
            spacing.bottomMargin = bottom;
            raw.setPadding(left, raw.getPaddingTop(), right, padding);
        };
        spacing.gravity = Gravity.START;
        spacing.bottomMargin = 0;
        raw.setPadding(0, raw.getPaddingTop(), 0, 0);
        LinearLayout body = new LinearLayout(c.a);
        body.setOrientation(LinearLayout.VERTICAL);
        View divider = new View(c.a);
        divider.setBackgroundColor(t.border);
        body.addView(divider,-1,Math.max(1,t.dp(1)));
        body.addView(raw);
        TextView request = raw.findViewById(R.id.requestText);
        ScrollView original = new ScrollView(c.a) {
            @Override protected void onMeasure(int width, int height) {
                super.onMeasure(width, height);
                // Measure wrapped lines at the actual chip width, including font padding.
                android.text.Layout layout = request.getLayout();
                int lines = layout != null && layout.getLineCount() > 5
                        ? layout.getLineTop(5) : request.getLineHeight() * 5 + request.getTotalPaddingBottom();
                int cap = getPaddingTop() + divider.getMeasuredHeight() + raw.getPaddingTop()
                        + request.getTotalPaddingTop() + lines;
                if (getMeasuredHeight() > cap) setMeasuredDimension(getMeasuredWidth(), cap);
            }
            @Override public boolean dispatchTouchEvent(MotionEvent event) {
                if (event.getActionMasked() == MotionEvent.ACTION_DOWN &&
                        (canScrollVertically(1) || canScrollVertically(-1))) {
                    getParent().requestDisallowInterceptTouchEvent(true);
                }
                return super.dispatchTouchEvent(event);
            }
        };
        original.setPadding(0,t.dp(3),0,0);
        original.addView(body,-1,-2);
        request.setTextColor(Appearance.readable(t.textMuted, t.chipBackground, t.chipForeground));
        request.setTextSize(t.font * .94f * .8f);
        request.setTypeface(t.face, Typeface.NORMAL);
        LinearLayout files = raw.findViewById(R.id.userFiles);
        for (int i = 0; i < files.getChildCount(); i++) {
            TextView link = (TextView) files.getChildAt(i);
            link.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, request.getTextSize() * 1.1f);
            link.setTypeface(t.face, Typeface.BOLD);
            link.setTextColor(request.getCurrentTextColor());
        }
        card.addView(original,-1,-2);
        card.addView(tools,-1,-2);

        if ("completed".equals(str(turn,"status")) && !RunWatcher.pending(turn)
                && str(turn,"intent_parent").isEmpty()) c.topics.bindInput(row,id,label);
        if (failed(turn)) failure(c,card,turn,false);
        boolean protectedInput = Approvals.count(turn) > 0;
        int issues = 0;
        for (JSONObject childTurn : c.transcript.items) {
            if (!id.equals(str(childTurn, "intent_parent"))) continue;
            if (failed(childTurn) && !hidden(c,childTurn)) issues++;
            if (RunWatcher.pending(childTurn) || Approvals.count(childTurn)>0) protectedInput = true;
            for (JSONObject file : rows(child(childTurn, "message"), "attachments"))
                if ("secure-input.marui.json".equals(str(file, "name"))) protectedInput = true;
        }
        for(JSONObject file: rows(child(turn,"message"), "attachments"))
            if ("secure-input.marui.json".equals(str(file,"name"))) protectedInput = true;
        if (protectedInput) c.a.account.edit().remove(key+":fold").apply();
        String suffix = issues>0 ? " · ! "+issues : "";
        Runnable refresh = () -> {
            boolean opened = c.a.account.getBoolean(key+":raw",false);
            boolean folded = c.a.account.getBoolean(key+":fold",failed(turn)) && !RunWatcher.pending(turn);
            title.setText(label + (folded ? suffix : ""));
            String description = label + (opened ? " 원문 접기" : " 원문 펼치기");
            title.setContentDescription(label + (folded ? " AI 답변 펼치기" : " AI 답변 접기"));
            arrow.setContentDescription(description);
            arrow.setImageResource(opened ? R.drawable.ic_intent_collapse : R.drawable.ic_intent_expand);
            LinearLayout replies = row.findViewById(R.id.intentChildren);
            for (int i = 0; i < replies.getChildCount(); i++) {
                LinearLayout links = replies.getChildAt(i).findViewById(R.id.userFiles);
                links.setVisibility(opened && links.getChildCount() > 0 ? View.VISIBLE : View.GONE);
            }
            original.setVisibility(opened ? View.VISIBLE : View.GONE);
            tools.setVisibility(opened ? View.VISIBLE : View.GONE);
            raw.setVisibility(opened ? View.VISIBLE : View.GONE);
            row.showAnswer(!folded, leftInset, t.dp(AXIS_DP));
            mark.setImageResource(!folded ? R.drawable.ic_intent_minus : R.drawable.ic_intent_plus);
            mark.setColorFilter(!folded ? t.primaryContrast : t.approvalAction);
            mark.setBackground(!folded ? t.shape(t.primary,12,false) : t.strokeShape(t.bgSurface,12,t.primary));
            pin.setPadding(0, Math.round(t.dp(5) / 3f), t.dp(AXIS_DP), t.dp(folded ? 15 : 5));
        };
        View.OnClickListener toggleOriginal = v -> {
            c.a.account.edit().putBoolean(key+":raw",raw.getVisibility()!=View.VISIBLE).apply();
            refresh.run();
        };
        arrow.setOnClickListener(toggleOriginal);
        title.setOnClickListener(v->{
            if (RunWatcher.pending(turn)) return;
            boolean sticky = pin.getTranslationY()>0;
            c.a.account.edit().putBoolean(key+":fold",!row.hiddenAnswer).apply();
            refresh.run();
            int pos = c.transcript.find(id);
            if (sticky && pos>=0) c.history.keepPosition(pos,0);
        });
        row.rail = t;
        row.captureAnswer();
        refresh.run();
    }

    /** Keep the trailing controls fixed and wrap the tags as a single group. */
    private static final class ChipHeading extends ViewGroup {
        private final TextView title, time;
        private final ImageButton arrow;
        private final Tags tags;
        private final int gap;
        private int rowHeight;
        private boolean inline;

        ChipHeading(Chat c, JSONObject turn, TextView title, ImageButton arrow, Tags tags) {
            super(c.a);
            this.title = title;
            this.arrow = arrow;
            this.tags = tags;
            Appearance t = c.a.theme;
            gap = t.dp(8);
            String stamp = Transcript.time(str(turn,"created_at"));
            time = text(c,stamp.substring(Math.max(0,stamp.length()-5)),.8f,chipInk(t));
            time.setPadding(gap,0,0,0);
            addView(title,-2,-2);
            addView(time,-2,-2);
            if (arrow != null) addView(arrow,t.dp(30),t.dp(32));
            addView(tags,-2,-2);
        }

        @Override protected void onMeasure(int w, int h) {
            int width = MeasureSpec.getSize(w);
            measureChild(time,w,h);
            if (arrow != null) measureChild(arrow,w,h);
            int available = Math.max(0, width - time.getMeasuredWidth()
                    - (arrow == null ? 0 : arrow.getMeasuredWidth()));
            boolean hasTags = tags.getVisibility() != GONE;
            inline = false;
            if (hasTags) {
                measureChild(title,MeasureSpec.UNSPECIFIED,h);
                measureChild(tags,MeasureSpec.UNSPECIFIED,h);
                inline = title.getMeasuredWidth() + gap + tags.getMeasuredWidth() <= available;
                if (inline) available -= gap + tags.getMeasuredWidth();
                else measureChild(tags,w,h);
            }
            title.measure(MeasureSpec.makeMeasureSpec(available,MeasureSpec.EXACTLY),
                    getChildMeasureSpec(h,0,LayoutParams.WRAP_CONTENT));
            rowHeight = Math.max(title.getMeasuredHeight(),time.getMeasuredHeight());
            if (arrow != null) rowHeight = Math.max(rowHeight,arrow.getMeasuredHeight());
            if (inline) rowHeight = Math.max(rowHeight,tags.getMeasuredHeight());
            setMeasuredDimension(width,rowHeight + (hasTags && !inline ? tags.getMeasuredHeight() : 0));
        }

        private void place(View child, int left) {
            int top = (rowHeight-child.getMeasuredHeight())/2;
            child.layout(left,top,left+child.getMeasuredWidth(),top+child.getMeasuredHeight());
        }

        @Override protected void onLayout(boolean changed,int l,int t,int r,int b) {
            int end = r-l;
            if (arrow != null) {
                end -= arrow.getMeasuredWidth();
                place(arrow,end);
            }
            place(time,end-time.getMeasuredWidth());
            place(title,0);
            if (inline) place(tags,title.getRight()+gap);
            else if (tags.getVisibility() != GONE)
                tags.layout(0,rowHeight,tags.getMeasuredWidth(),rowHeight+tags.getMeasuredHeight());
        }
    }

    private static class Tags extends ViewGroup {
        private final int gap;

        Tags(Chat c, JSONArray tags) {
            super(c.a);
            gap = c.a.theme.dp(3);
            setWords(c,tags);
        }
        void setWords(Chat c, JSONArray tags) {
            removeAllViews();
            setVisibility(tags.length() == 0 ? GONE : VISIBLE);
            Appearance t = c.a.theme;
            for(int i=0;i<Math.min(tags.length(),2);i++){
                int bg = i == 0 ? 0xFFD6EFE6 : 0xFFE9E3FA;
                int ink = i == 0 ? 0xFF205F50 : 0xFF58428C;
                String word = tags.optString(i);
                TextView tag=text(c,word.startsWith("#") ? word : "#"+word,.8f,ink);
                tag.setPadding(t.dp(9),t.dp(3),t.dp(9),t.dp(3));
                tag.setBackground(t.shape(bg,24,false));
                addView(tag,-2,-2);
            }
        }
        @Override protected void onMeasure(int w,int h){
            int width=MeasureSpec.getSize(w);
            int natural = 0;
            for(int i=0;i<getChildCount();i++) {
                View child = getChildAt(i);
                measureChild(child,w,h);
                natural += child.getMeasuredWidth() + (i == 0 ? 0 : gap);
            }
            width = resolveSize(natural,w);
            setMeasuredDimension(width,arrange(width,false));
        }
        @Override protected void onLayout(boolean changed,int l,int t,int r,int b){
            arrange(r-l,true);
        }
        private int arrange(int width,boolean layout){
            int y=0;
            for(int i=0;i<getChildCount();){
                if (i > 0) y += gap;
                int start=i,used=0,height=0;
                while(i<getChildCount()){
                    View v=getChildAt(i);
                    if(i>start && used+v.getMeasuredWidth()>width-getPaddingLeft()) break;
                    used+=v.getMeasuredWidth()+gap;
                    height=Math.max(height,v.getMeasuredHeight());
                    i++;
                }
                int x=0;
                for(int j=start;layout && j<i;j++){
                    View v=getChildAt(j);
                    int top = y + (height - v.getMeasuredHeight()) / 2;
                    v.layout(x,top,x+v.getMeasuredWidth(),top+v.getMeasuredHeight());
                    x+=v.getMeasuredWidth()+gap;
                }
                y+=height;
            }
            return y;
        }
    }
}
