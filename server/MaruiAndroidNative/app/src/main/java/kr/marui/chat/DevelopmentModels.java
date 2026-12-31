package kr.marui.chat;

import static kr.marui.chat.Json.*;

import android.widget.LinearLayout;
import android.widget.TextView;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/** Worker settings are independent from the model used for an ordinary chat. */
final class DevelopmentModels {
    private static final String PATH = "/v1/settings/development-models";
    private final Page page;
    private final Gateway api;
    private final LinearLayout box;
    private JSONObject state;

    DevelopmentModels(Page page, Gateway api, JSONObject config) {
        this.page = page;
        this.api = api;
        page.sectionLabel("개발 작업 모델");
        page.text("local-mac에서 다음에 시작하거나 재개하는 작업부터 적용합니다. 테스트는 수정 작업과 같은 모델을 사용합니다.");
        box = page.card();
        render(config);
    }

    private List<String> levels(JSONObject model) {
        List<String> values = new ArrayList<>();
        JSONArray array = arr(model, "efforts");
        for (int i = 0; i < array.length(); i++) values.add(array.optString(i));
        return values;
    }

    private void render(JSONObject data) {
        state = data;
        box.removeAllViews();
        List<JSONObject> models = rows(data,"models");
        for (JSONObject profile : rows(data,"profiles")) {
            String role = str(profile,"role"), label = str(profile,"label");
            String model = str(profile,"model"), effort = str(profile,"effort");
            TextView heading = (TextView) page.a.getLayoutInflater().inflate(R.layout.item_text, box, false);
            heading.setText(label);
            heading.setTag("section-label");
            page.t.paint(heading);
            box.addView(heading);
            List<String> names = new ArrayList<>();
            for (JSONObject option : models) names.add(str(option,"id"));
            int index = names.indexOf(model);
            if (index < 0) names.add(model + " (지원 종료)");
            page.select(box, label + " 모델", names, index < 0 ? names.size()-1 : index, i -> {
                if (i >= models.size()) return;
                List<String> choices = levels(models.get(i));
                save(obj("role",role,"model",names.get(i),"effort",choices.contains(effort) ? effort : choices.get(0)));
            });
            if (index < 0) continue;
            List<String> choices = levels(models.get(index));
            int level = choices.indexOf(effort);
            if (level < 0) choices.add(effort + " (지원 종료)");
            page.select(box, label + " 추론 강도", choices, level < 0 ? choices.size()-1 : level, i -> {
                if (!choices.get(i).equals(effort)) save(obj("role",role,"effort",choices.get(i)));
            });
        }
        page.action(box, "추천값 복원", () -> save(obj("reset",true)));
    }

    private void save(JSONObject patch) {
        if (page.saving) return;
        page.lock(true);
        JSONObject body = obj("revision",str(state,"revision"));
        page.a.run(() -> api.put(PATH,Settings.merge(body,patch)), saved -> {
            page.lock(false);
            if (!page.open()) return;
            render(saved);
            page.a.notice("저장했습니다. 다음 실행부터 적용됩니다.");
        }, error -> {
            page.lock(false);
            if (!page.open()) return;
            render(state);
            page.a.notice(page.a.error(error));
            page.a.run(() -> api.get(PATH), latest -> {
                if (page.open() && !page.saving) render(latest);
            }, ignored -> {});
        });
    }
}
