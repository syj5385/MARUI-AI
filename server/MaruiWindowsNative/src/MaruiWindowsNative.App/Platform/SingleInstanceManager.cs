using System.IO.Pipes;
using System.Text;

namespace MaruiWindowsNative.App.Platform;

/// <summary>
/// Ensures only one MaruiWindowsNative instance runs per Windows user and forwards
/// activation / notification deep-link messages to the existing instance.
/// </summary>
public sealed class SingleInstanceManager : IDisposable
{
    private const string MutexName = @"Local\MaruiWindowsNative_SingleInstance_v1";
    private const string PipeName = "MaruiWindowsNative_ActivationPipe_v1";

    private readonly Mutex _mutex;
    private readonly bool _isPrimary;
    private readonly CancellationTokenSource _cts = new();

    public bool IsPrimary => _isPrimary;
    public event Action<string>? MessageReceived;

    public SingleInstanceManager()
    {
        _mutex = new Mutex(initiallyOwned: true, MutexName, out _isPrimary);
    }

    public void StartListening()
    {
        if (!_isPrimary) return;
        _ = Task.Run(async () =>
        {
            while (!_cts.IsCancellationRequested)
            {
                try
                {
                    await using var server = new NamedPipeServerStream(
                        PipeName,
                        PipeDirection.In,
                        maxNumberOfServerInstances: 1,
                        PipeTransmissionMode.Byte,
                        PipeOptions.Asynchronous);
                    await server.WaitForConnectionAsync(_cts.Token);
                    using var reader = new StreamReader(server, Encoding.UTF8);
                    var msg = await reader.ReadToEndAsync(_cts.Token);
                    MessageReceived?.Invoke(msg.Trim());
                }
                catch (OperationCanceledException)
                {
                    break;
                }
                catch
                {
                    await Task.Delay(250);
                }
            }
        });
    }

    public static void SignalPrimary(string payload = "activate")
    {
        try
        {
            using var client = new NamedPipeClientStream(".", PipeName, PipeDirection.Out);
            client.Connect(1500);
            var bytes = Encoding.UTF8.GetBytes(payload);
            client.Write(bytes, 0, bytes.Length);
            client.Flush();
        }
        catch
        {
            // Primary instance may be starting or shutting down
        }
    }

    public void Dispose()
    {
        _cts.Cancel();
        if (_isPrimary)
        {
            try { _mutex.ReleaseMutex(); } catch { }
        }
        _mutex.Dispose();
        _cts.Dispose();
    }
}
