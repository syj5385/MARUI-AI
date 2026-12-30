using System.Text;

namespace MaruiWindowsNative.Core.Services;

public static class EventStreamParser
{
    public static async Task<long> ReadAsync(
        TextReader reader,
        long cursor,
        Func<long, string, string, Task<bool>> onEvent,
        CancellationToken ct = default)
    {
        string type = "";
        long id = 0;
        var data = new StringBuilder();

        while (!ct.IsCancellationRequested)
        {
            var line = await reader.ReadLineAsync(ct);
            if (line is null) break;

            if (line.Length == 0)
            {
                if (data.Length > 0 && id == 0 && type is "work.jobs" or "work.reports" or "work.history" or "done")
                {
                    if (!await onEvent(0, type, data.ToString())) break;
                }
                else if (data.Length > 0 && id > cursor)
                {
                    cursor = id;
                    if (!await onEvent(id, type, data.ToString())) break;
                }
                type = "";
                id = 0;
                data.Clear();
            }
            else if (line.StartsWith("id:", StringComparison.Ordinal))
            {
                if (long.TryParse(line[3..].Trim(), out var parsed)) id = parsed;
            }
            else if (line.StartsWith("event:", StringComparison.Ordinal))
            {
                type = line[6..].Trim();
            }
            else if (line.StartsWith("data:", StringComparison.Ordinal))
            {
                if (data.Length > 0) data.Append('\n');
                data.Append(line.StartsWith("data: ", StringComparison.Ordinal) ? line[6..] : line[5..]);
            }
        }

        return cursor;
    }
}
