using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Controls;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.App.Views;

public sealed partial class SettingsPanel
{
    private void AddDevelopmentModels(Panel panel, JsonObject config)
    {
        const string path = "/v1/settings/development-models";
        var host = new StackPanel();
        var status = Note("");
        panel.Children.Add(Note("개발 작업 모델"));
        panel.Children.Add(Note("local-mac에서 다음에 시작하거나 재개하는 작업부터 적용합니다. 테스트는 수정 작업과 같은 모델을 사용합니다."));
        panel.Children.Add(host);
        panel.Children.Add(status);
        async Task Save(JsonObject change)
        {
            if (!host.IsEnabled || !host.IsLoaded) return;
            host.IsEnabled = false;
            change["revision"] = Str(config, "revision");
            status.Text = "저장 중…";
            try
            {
                config = await _app.Gateway.PutAsync(path, change);
                status.Text = "저장했습니다. 다음 실행부터 적용됩니다.";
            }
            catch (Exception ex)
            {
                status.Text = "저장 실패 · " + ex.Message;
                try { config = await _app.Gateway.GetAsync(path); }
                catch { status.Text += " 설정을 다시 열어주세요."; }
            }
            finally { Draw(); host.IsEnabled = true; }
        }
        void Draw()
        {
            host.Children.Clear();
            var models = Rows(config, "models").ToList();
            foreach (var profile in Rows(config, "profiles"))
            {
                var body = new StackPanel();
                string role = Str(profile, "role"), effort = Str(profile, "effort");
                var names = models.Select(x => Str(x, "id")).ToList();
                int index = names.IndexOf(Str(profile, "model"));
                if (index < 0) names.Add(Str(profile, "model") + " (지원 종료)");
                var modelBox = Select(body, "모델", names, index < 0 ? names.Count - 1 : index);
                modelBox.SelectionChanged += async (_, _) =>
                {
                    int i = modelBox.SelectedIndex;
                    if (i < 0 || i >= models.Count) return;
                    var values = Strings(models[i], "efforts");
                    await Save(Obj("role",role,"model",names[i],"effort",values.Contains(effort)?effort:values[0]));
                };
                if (index >= 0)
                {
                    var levels = Strings(models[index], "efforts");
                    int current = levels.IndexOf(effort);
                    if (current < 0) levels.Add(effort + " (지원 종료)");
                    var effortBox = Select(body, "추론 강도", levels, current < 0 ? levels.Count - 1 : current);
                    effortBox.SelectionChanged += async (_, _) =>
                    {
                        if (effortBox.SelectedIndex >= 0)
                            await Save(Obj("role",role,"effort",levels[effortBox.SelectedIndex]));
                    };
                }
                host.Children.Add(MakeCard(_app.Theme.Current, Str(profile,"label"), body));
            }
            var reset = new Button { Content = "추천값 복원", Style = (Style)Application.Current.FindResource("PlainTextButtonStyle") };
            reset.Click += async (_, _) => await Save(Obj("reset",true));
            host.Children.Add(reset);
        }
        Draw();
    }
}
