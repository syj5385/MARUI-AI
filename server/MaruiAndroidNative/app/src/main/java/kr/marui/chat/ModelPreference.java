package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.Typeface;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

/** Shared model picker for the conversation default and auxiliary calls. */
final class ModelPreference {
    final Page page;
    final Settings settings;
    final String prefix, title;
    final Dropdown models;
    final SeekBar slider;
    final LinearLayout ticks;
    final List<JSONObject> options = new ArrayList<>();
    final List<String> levels = new ArrayList<>();
    int index;
    String effort;
    boolean dragging;

    ModelPreference(Page page, LinearLayout parent, Settings settings, boolean auxiliary) {
        this.page = page;
        this.settings = settings;
        prefix = auxiliary ? "auxiliary_" : "default_";
        title = auxiliary ? "보조 모델" : "일반 대화";
        View row = page.a.getLayoutInflater().inflate(R.layout.item_model_preference, parent, false);
        parent.addView(row);
        page.t.paint(row);
        ((TextView) row.findViewById(R.id.modelChannel)).setText(title);
        if (auxiliary) {
            TextView hint = (TextView) page.a.getLayoutInflater().inflate(R.layout.item_text, (ViewGroup) row, false);
            hint.setText("의도·기억 선택, 요약, 계획 검토 등 모든 보조 작업에 적용됩니다. 다른 공급자를 선택하면 작업에 필요한 내용이 해당 공급자에게 전달됩니다.");
            page.t.paint(hint);
            hint.setTextColor(page.t.muted);
            ((ViewGroup) row).addView(hint);
        }
        models = row.findViewById(R.id.modelDropdown);
        models.setContentDescription(title + " 기본 모델");
        slider = row.findViewById(R.id.reasoning);
        slider.setContentDescription(title + " 기본 추론 강도");
        ticks = row.findViewById(R.id.effortTicks);
        slider.setOnSeekBarChangeListener(
                new SeekBar.OnSeekBarChangeListener() {
                    public void onStartTrackingTouch(SeekBar bar) {
                        dragging = true;
                    }

                    public void onProgressChanged(SeekBar bar, int i, boolean user) {
                        if (!user) return;
                        highlight(i);
                        if (!dragging) commit(i);
                    }

                    public void onStopTrackingTouch(SeekBar bar) {
                        dragging = false;
                        commit(bar.getProgress());
                    }
                });
        refresh();
    }

    void refresh() {
        MainActivity a = page.a;
        JSONObject config = a.general;
        String backend = str(config, prefix + "backend"), id = str(config, prefix + "model");
        effort = str(config, prefix + "reasoning_effort");
        options.clear();
        index = 0;
        options.add(obj());
        options.addAll(a.models);
        if (!id.isEmpty()) {
            index = options.size();
            for (int i = 0; i < options.size(); i++) {
                JSONObject m = options.get(i);
                if (str(m, "id").equals(id) && str(m, "backend").equals(backend)) {
                    index = i;
                    break;
                }
            }
            if (index == options.size()) options.add(obj("id", id, "backend", backend));
        }
        List<String> names = new ArrayList<>();
        for (JSONObject m : options)
            names.add(
                    m.length() == 0
                            ? (prefix.equals("auxiliary_") ? "주 모델 따르기" : "자동 기본값")
                            : backend(str(m, "backend")) + " · " + str(m, "name", str(m, "id")));
        models.bind(
                page,
                names,
                index,
                position -> {
                    index = position;
                    renderSlider();
                    save();
                });
        models.setEnabled(!a.models.isEmpty() || !id.isEmpty());
        renderSlider();
    }

    void renderSlider() {
        JSONObject m = options.get(index);
        levels.clear();
        levels.add("");
        JSONArray values = arr(m, "reasoning_efforts");
        for (int i = 0; i < values.length(); i++) {
            String level = values.optString(i);
            if (!levels.contains(level)) levels.add(level);
        }
        if (!levels.contains(effort)) effort = "";
        slider.setMax(levels.size() - 1);
        slider.setEnabled(models.isEnabled() && levels.size() > 1);
        ticks.removeAllViews();
        for (int i = 0; i < levels.size(); i++) {
            int step = i;
            String value = levels.get(i);
            String label = str(child(page.t.labels, "effortNames"), value, value);
            for (JSONObject option : rows(m, "effort_choices"))
                if (value.equals(str(option, "value")) && label.equals(value))
                    label = str(option, "name", value);
            Button tick =
                    (Button) page.a.getLayoutInflater().inflate(R.layout.item_effort, ticks, false);
            tick.setText(i == 0 ? "자동" : label);
            if (levels.size() > 1) {
                if (i == 0) tick.setGravity(Gravity.START | Gravity.TOP);
                else if (i == levels.size() - 1) tick.setGravity(Gravity.END | Gravity.TOP);
                else ((LinearLayout.LayoutParams) tick.getLayoutParams()).weight = 1.45f;
            } else tick.setGravity(Gravity.START | Gravity.TOP);
            tick.setEnabled(slider.isEnabled());
            tick.setOnClickListener(v -> commit(step));
            ticks.addView(tick);
            page.t.paint(tick);
        }
        highlight(levels.indexOf(effort));
    }

    void highlight(int step) {
        slider.setProgress(step);
        for (int i = 0; i < levels.size(); i++) {
            Button b = (Button) ticks.getChildAt(i);
            b.setSelected(i == step);
            b.setTextColor(
                    !slider.isEnabled()
                            ? page.t.muted
                            : i == step ? page.t.approvalAction : page.t.text);
            b.setTypeface(page.t.face, i == step ? Typeface.BOLD : Typeface.NORMAL);
            if (i == step) androidx.core.view.ViewCompat.setStateDescription(slider, b.getText());
        }
    }

    void commit(int step) {
        if (!slider.isEnabled() || page.saving || !page.open()) return;
        highlight(step);
        if (effort.equals(levels.get(step))) return;
        effort = levels.get(step);
        save();
    }

    void save() {
        JSONObject model = options.get(index);
        JSONObject change =
                obj(
                        prefix + "backend",
                        model.opt("backend"),
                        prefix + "model",
                        model.opt("id"),
                        prefix + "reasoning_effort",
                        effort.isEmpty() ? null : effort);
        settings.savePreferences(page, change, this::refresh, this::refresh);
    }
}
