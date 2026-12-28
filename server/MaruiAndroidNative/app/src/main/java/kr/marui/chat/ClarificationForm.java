package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.text.InputFilter;
import android.view.*;
import android.widget.*;

import org.json.*;

/** One draft per pane, retained across message refreshes and failed sends. */
final class ClarificationForm {
    private final Chat chat;
    private final String turn, question, session;
    private final LinearLayout form;
    private final RadioGroup options;
    private final EditText note;
    private final Button submit;

    ClarificationForm(Chat chat, String turn, JSONObject prompt) {
        this.chat = chat;
        this.turn = turn;
        session = chat.sid();
        question = prompt.toString();
        MainActivity a = chat.a;
        LayoutInflater inflater = a.getLayoutInflater();
        form = (LinearLayout) inflater.inflate(R.layout.item_vertical, chat.list, false);
        form.setSaveFromParentEnabled(false);
        options = new RadioGroup(a);
        options.setOrientation(LinearLayout.VERTICAL);
        form.addView(options, -1, -2);
        JSONArray labels = arr(prompt, "options");
        for (int i = 0; i < labels.length(); i++) {
            RadioButton option = new RadioButton(a);
            option.setId(View.generateViewId());
            option.setMinHeight(a.theme.dp(48));
            option.setText(labels.optString(i));
            option.setAllCaps(false);
            options.addView(option, -1, -2);
        }
        TextView label = (TextView) inflater.inflate(R.layout.item_text, form, false);
        label.setText("추가 의견");
        form.addView(label);
        note = (EditText) inflater.inflate(R.layout.item_input, form, false);
        note.setId(View.generateViewId());
        label.setLabelFor(note.getId());
        note.setHint("선택하거나 의견만 입력해도 됩니다");
        note.setMinLines(2);
        note.setFilters(new InputFilter[] {new InputFilter.LengthFilter(32000)});
        form.addView(note);
        submit = chat.button(form, "답변 보내기", this::send);
        submit.setTag("primary");
        submit.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
        options.setOnCheckedChangeListener((group, id) -> refresh());
        VaultLinks.watch(note, this::refresh);
    }

    boolean matches(String id, JSONObject prompt) {
        return turn.equals(id) && session.equals(chat.sid()) && question.equals(prompt.toString());
    }

    void mount(LinearLayout host) {
        if (form.getParent() != host) {
            if (form.getParent() instanceof ViewGroup parent) parent.removeView(form);
            host.removeAllViews();
            host.addView(form, -1, -2);
        }
        chat.a.theme.paint(form);
        refresh();
    }

    private boolean current() {
        int last = chat.transcript.lastConversationIndex();
        if (last < 0 || !chat.canClarify()) return false;
        JSONObject item = chat.transcript.items.get(last);
        return "completed".equals(str(item, "status"))
                && matches(str(item, "turn_id"), child(child(item, "message"), "clarification"));
    }

    void refresh() {
        boolean ready = current();
        for (int i = 0; i < options.getChildCount(); i++)
            options.getChildAt(i).setEnabled(ready);
        note.setEnabled(ready);
        submit.setEnabled(ready && (options.getCheckedRadioButtonId() != View.NO_ID
                || !note.getText().toString().trim().isEmpty()));
        submit.setAlpha(submit.isEnabled() ? 1f : .45f);
    }

    private void send() {
        if (!current()) return;
        RadioButton selected = options.findViewById(options.getCheckedRadioButtonId());
        String choice = selected == null ? "" : selected.getText().toString();
        String text = note.getText().toString().trim();
        if (choice.isEmpty() && text.isEmpty()) return;
        chat.submit(false, choice.isEmpty() ? text
                : choice + (text.isEmpty() ? "" : "\n\n추가 의견: " + text), turn);
    }
}
