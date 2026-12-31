using System.Diagnostics;
using System.Reflection;
using System.Text.Json;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Threading;
using MaruiWindowsNative.Core.Services;
using MaruiWindowsNative.App.Controls;

namespace MaruiWindowsNative.App.Platform;

internal sealed class TrayUpdates(App app) : IDisposable
{
    private readonly DispatcherTimer _timer = new() { Interval = TimeSpan.FromMinutes(1) };
    private readonly CancellationTokenSource _stop = new();
    private readonly Version _installed = Assembly.GetExecutingAssembly().GetName().Version!;
    private record Check(string Origin, DateTimeOffset At, Version? Latest);
    private Check? _last;
    private bool _busy;
    private Task<WindowsUpdate?>? _check;
    private GatewayClient? _source;
    private DateTimeOffset _retry;
    private string Folder => Path.Combine(app.Prefs.RootDirectory,"updates");
    private string Cache => Path.Combine(Folder,"check.json");

    internal void Start()
    {
        try
        {
            Directory.CreateDirectory(Folder);
            foreach (string path in Directory.EnumerateFiles(Folder,"Marui-*.exe"))
            {
                if (Guid.TryParseExact(Path.GetFileNameWithoutExtension(path)[6..],"N",out _) &&
                    File.GetLastWriteTimeUtc(path)<DateTime.UtcNow.AddDays(-1))
                {
                    try { File.Delete(path); } catch (IOException) { }
                }
            }
            _last = JsonSerializer.Deserialize<Check>(File.ReadAllText(Cache));
        }
        catch (Exception) { /* Missing or unreadable hint. Manual checks always fetch a signed release. */ }
        RefreshBadge();
        _timer.Tick += Tick;
        _timer.Start();
        app.Tray.UpdateRequested += Manual;
    }

    internal void RefreshBadge() => app.Tray.UpdateBadge(_last?.Origin == app.Gateway.Origin && _last.Latest > _installed);

    private async void Tick(object? sender, EventArgs e)
    {
        var now = DateTimeOffset.UtcNow;
        if (_busy || _check is { IsCompleted:false } || now < _retry ||
            (_last?.Origin == app.Gateway.Origin && !WindowsUpdate.Due(now,_last.At))) return;
        try { await CheckAsync(); }
        catch { _retry = now.AddMinutes(15); }
    }

    private Task<WindowsUpdate?> CheckAsync()
    {
        if (_check is { IsCompleted:false } && _source == app.Gateway) return _check;
        _source = app.Gateway;
        return _check = Fetch(_source);
    }

    private async Task<WindowsUpdate?> Fetch(GatewayClient client)
    {
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(_stop.Token);
        limit.CancelAfter(TimeSpan.FromSeconds(20));
        var release = await client.CheckWindowsUpdateAsync(limit.Token);
        if (client != app.Gateway || _stop.IsCancellationRequested) throw new OperationCanceledException();
        _last = new(client.Origin,DateTimeOffset.UtcNow,release?.Version);
        RefreshBadge();
        try { File.WriteAllText(Cache,JsonSerializer.Serialize(_last)); } catch (IOException) { }
        return release;
    }

    private async void Manual()
    {
        if (_busy) return;
        _busy = true;
        string? file = null;
        bool launched = false;
        using var limit = CancellationTokenSource.CreateLinkedTokenSource(_stop.Token);
        var label = new TextBlock { Text="최신 버전 확인 중…",Margin=new Thickness(24) };
        var progress = new Window { Title="마루이 AI 업데이트",Content=label,SizeToContent=SizeToContent.WidthAndHeight,
            MinWidth=300,ResizeMode=ResizeMode.NoResize,WindowStartupLocation=WindowStartupLocation.CenterScreen };
        progress.SetResourceReference(Window.BackgroundProperty,"BgSurfaceBrush");
        label.SetResourceReference(TextBlock.ForegroundProperty,"TextMainBrush");
        bool cancelled = false;
        progress.Closed += (_,_) => { cancelled=true; limit.Cancel(); };
        try
        {
            var client = app.Gateway;
            progress.Show();
            var release = await CheckAsync().WaitAsync(limit.Token);
            progress.Hide();
            if (release == null || release.Version <= _installed)
            {
                MaruiDialog.Show(release == null ? "서버에 게시된 Windows 버전이 없습니다." :
                    $"현재 최신 버전입니다. ({_installed.ToString(3)})",progress.Title);
                return;
            }
            if (MaruiDialog.Show($"현재 {_installed.ToString(3)}  →  새 버전 {release.Version}\n\n{release.Notes}\n\n설치 후 앱이 다시 시작됩니다. 업데이트할까요?",
                progress.Title,MessageBoxButton.YesNo,MessageBoxImage.Question,MessageBoxResult.No)!=MessageBoxResult.Yes) return;
            if (app.HasUpdateBlocker || client != app.Gateway)
            {
                MaruiDialog.Show("진행 중인 대화와 작성 중인 초안을 정리한 뒤 다시 시도하세요.",progress.Title);
                return;
            }
            Directory.CreateDirectory(Folder);
            file = Path.Combine(Folder,$"Marui-{Guid.NewGuid():N}.exe");
            label.Text="다운로드 중 · 0%";
            progress.Show();
            limit.CancelAfter(TimeSpan.FromMinutes(10));
            await client.DownloadWindowsUpdateAsync(release,file,new Progress<int>(p=>label.Text=$"다운로드 중 · {p}%"),limit.Token);
            limit.Token.ThrowIfCancellationRequested();
            if (app.HasUpdateBlocker || client != app.Gateway)
            {
                progress.Hide();
                MaruiDialog.Show("다운로드 중 연결이나 대화가 변경돼 설치를 중단했습니다.", progress.Title);
                return;
            }
            var start = new ProcessStartInfo(file) { UseShellExecute=false,WorkingDirectory=Folder };
            foreach (string arg in new[]{"/SILENT","/NORESTART","/MARUIUPDATE=1","/DIR="+AppContext.BaseDirectory.TrimEnd('\\')})
                start.ArgumentList.Add(arg);
            using var process = Process.Start(start) ?? throw new IOException();
            launched = true;
            progress.Close();
            app.ExitApplication();
        }
        catch (OperationCanceledException) when (cancelled || _stop.IsCancellationRequested) { }
        catch (Exception)
        {
            if (!_stop.IsCancellationRequested)
                MaruiDialog.Show("업데이트를 완료하지 못했습니다. 서버 연결, 파일 검증 또는 진행 중인 작업을 확인한 뒤 다시 시도하세요.",progress.Title);
        }
        finally
        {
            if (!launched && progress.IsLoaded) progress.Close();
            if (!launched && file != null) { try { File.Delete(file); } catch { } }
            _busy=false;
        }
    }

    public void Dispose()
    {
        _timer.Stop();
        app.Tray.UpdateRequested -= Manual;
        _stop.Cancel();
    }
}
