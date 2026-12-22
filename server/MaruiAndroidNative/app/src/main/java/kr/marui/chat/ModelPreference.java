package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.graphics.Typeface;
import android.view.*;
import android.widget.*;

import org.json.*;

import java.util.*;

/** The two channels use different server fields, and only general permits an automatic model. */
final class ModelPreference {
    final Page page;
    final Settings settings;
    final boolean instant;
    final String prefix, title;
    final Spinner models;
    final SeekBar slider;
    final LinearLayout ticks;
    final List<JSONObject> options = new ArrayList<>();
    final List<String> levels = new ArrayList<>();
    int index;
    String effort;
    boolean dragging;

    ModelPreference(Page page, Settings settings, boolean instant) {
        this.page = page;
        this.settings = settings;
        this.instant = instant;
        prefix = instant ? "" : "default_";
        title = instant ? "Instant 대화" : "일반 대화";
        View row = page.add(R.layout.item_model_preference);
        ((TextView) row.findViewById(R.id.modelChannel)).setText(title);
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
        JSONObject config = instant ? a.instant : a.general;
        String backend = str(config, prefix + "backend"), id = str(config, prefix + "model");
        effort = str(config, prefix + "reasoning_effort");
        models.setOnItemSelectedListener(null);
        options.clear();
        index = 0;
        if (!instant) options.add(obj());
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
        } else if (instant) options.add(0, obj());
        List<String> names = new ArrayList<>();
        for (JSONObject m : options)
            names.add(
                    m.length() == 0
                            ? (instant ? "Instant 설정을 불러오지 못했습니다." : "자동 기본값")
                            : backend(str(m, "backend")) + " · " + str(m, "name", str(m, "id")));
        ArrayAdapter<String> adapter =
                new ArrayAdapter<>(a, R.layout.item_model_option, names) {
                    @Override
                    public View getView(int i, View view, ViewGroup parent) {
                        View item = super.getView(i, view, parent);
                        page.t.paint(item);
                        return item;
                    }

                    @Override
                    public View getDropDownView(int i, View view, ViewGroup parent) {
                        View item = super.getDropDownView(i, view, parent);
                        page.t.paint(item);
                        item.setBackgroundColor(i == index ? page.t.soft : page.t.surface);
                        return item;
                    }
                };
        models.setAdapter(adapter);
        models.setSelection(index, false);
        models.setEnabled(!a.models.isEmpty() && (!instant || !id.isEmpty()));
        models.setPopupBackgroundDrawable(page.t.shape(page.t.surface, 10, true));
        models.setBackgroundTintList(android.content.res.ColorStateList.valueOf(page.t.muted));
        renderSlider();
        models.setOnItemSelectedListener(
                new AdapterView.OnItemSelectedListener() {
                    public void onNothingSelected(AdapterView<?> parent) {}

                    public void onItemSelected(
                            AdapterView<?> parent, View view, int position, long rowId) {
                        if (position == index || position < 0 || page.saving || !page.open())
                            return;
                        index = position;
                        renderSlider();
                        save();
                    }
                });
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
        settings.savePreferences(page, instant, change, this::refresh, this::refresh);
    }
}
