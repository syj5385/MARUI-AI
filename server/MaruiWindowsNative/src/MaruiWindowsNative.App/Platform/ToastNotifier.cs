using MaruiWindowsNative.Core.Services;
using Microsoft.Toolkit.Uwp.Notifications;

namespace MaruiWindowsNative.App.Platform;

public sealed class ToastNotifier
{
    public event Action<string, string>? NotificationActivated;

    public void RegisterActivationHandler()
    {
        ToastNotificationManagerCompat.OnActivated += args =>
        {
            try
            {
                var parsed = ToastArguments.Parse(args.Argument);
                var kind = parsed.Contains("kind") ? parsed["kind"] : "activate";
                var target = parsed.Contains("target") ? parsed["target"] : "";
                NotificationActivated?.Invoke(kind, target);
            }
            catch
            {
                NotificationActivated?.Invoke("activate", "");
            }
        };
    }

    public void Show(NotificationItem item)
    {
        try
        {
            var kind = item.IsResultTarget ? "result" : "session";
            var builder = new ToastContentBuilder()
                .AddArgument("kind", kind)
                .AddArgument("target", item.NavigationTarget)
                .AddText("Marui")
                .AddText(string.IsNullOrWhiteSpace(item.Body) ? "새 알림이 도착했습니다." : item.Body);

            var iconPath = Path.Combine(AppContext.BaseDirectory, "Assets", "notification_cats.png");
            if (File.Exists(iconPath))
                builder.AddAppLogoOverride(new Uri(iconPath), ToastGenericAppLogoCrop.Circle);

            if (!item.Sound)
                builder.AddAudio(new ToastAudio { Silent = true });

            builder.Show(toast =>
            {
                toast.Tag = item.Id.Length > 60 ? item.Id[..60] : item.Id;
                toast.Group = "marui.messages";
            });
        }
        catch
        {
            // Ignore Toast API failures on unsupported headless/server environments
        }
    }

    public void ShowTestToast()
    {
        Show(new NotificationItem(
            Id: "test-" + Guid.NewGuid().ToString("N")[..8],
            SessionId: "",
            ResultTurnId: null,
            Body: "Windows 토스트 알림이 정상적으로 연결되었습니다.",
            Sound: true));
    }

    public void ClearAll()
    {
        try
        {
            ToastNotificationManagerCompat.History.Clear();
        }
        catch
        {
            // Ignore cleanup failure
        }
    }
}
