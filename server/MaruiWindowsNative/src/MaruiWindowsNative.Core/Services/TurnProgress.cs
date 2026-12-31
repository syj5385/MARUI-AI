using System.Text.Json.Nodes;
using static MaruiWindowsNative.Core.Json.JsonHelpers;

namespace MaruiWindowsNative.Core.Services;

/// <summary>Current status for one turn, separate from its expandable history.</summary>
public sealed class TurnProgress
{
    private string _stage;
    private string _report = "";
    private string _approval = "";
    private bool _secure;
    public DateTimeOffset Start { get; }
    public string Heading => _approval.Length != 0 ? "승인 대기 중" : _stage == "queued" ? "대기 중" : "실행 중";
    public string Detail => _approval.Length != 0 ? _approval : _report.Length != 0 ? _report :
        _stage switch
        {
            "queued" => "전달 대기 중",
            "model_wait" => "모델 응답 대기 중",
            "web" => "웹 자료 확인 중",
            "tool" => "도구 실행 중",
            "terminal" => "터미널 명령 실행 중",
            "file_read" => "파일 내용 확인 중",
            "file_edit" => "파일 변경 처리 중",
            "memory" => "관련 기억 확인 중",
            "tool_returned" => "도구 호출 후 모델 응답 대기 중",
            "writing" => "답변 작성 중",
            "attachment" => "첨부 파일을 만드는 중…",
            "preview" => _secure ? "보안 입력 준비 중…" : "카드 생성 중…",
            "retry" => "모델 재시도 대기 중",
            "error" => "모델 오류 발생",
            "cancel" => "중지 중…",
            "disconnected" => "연결을 다시 확인하는 중…",
            _ => "처리 중"
        };

    public string Elapsed(DateTimeOffset now)
    {
        long seconds = Math.Max(0, (long)(now - Start).TotalSeconds);
        return $"{seconds / 60}:{seconds % 60:00}";
    }

    public TurnProgress(JsonObject turn)
    {
        Start = DateTimeOffset.TryParse(Str(turn,"created_at"),out var created) ? created : DateTimeOffset.UtcNow;
        _stage = Str(turn,"stage",Str(turn,"status") == "queued" ? "queued" : "model_wait");
        Observe(turn);
    }

    public void Observe(JsonObject turn)
    {
        var approvals = Rows(turn,"approvals");
        _approval = approvals.Any(a => Str(a,"scope") == "time_extension") ? "작업 시간 연장 대기 중…" :
            approvals.Any(a => a["vault_review"] != null) ? "비밀값 재승인 대기 중…" :
            approvals.Count > 0 || Str(Child(turn,"plan"),"phase") == "approval" ? "권한 승인 대기 중…" : "";
        if (Bool(turn,"cancel_requested")) Stage("cancel");
        else if (_stage == "queued" && Str(turn,"status") == "running") Stage("model_wait");
    }

    public void Stage(string stage, bool secure = false)
    {
        _stage = stage;
        _secure = secure;
        _report = "";
    }

    public void Writing()
    {
        if (_stage is not ("preview" or "attachment" or "cancel")) Stage("writing");
    }

    public static string Describe(JsonObject report)
    {
        var text = Str(report,"current").ReplaceLineEndings(" ");
        int total = Int(report,"total");
        return total > 0 ? $"{text} ({Int(report,"completed")}/{total})" : text;
    }

    public void Report(JsonObject report) => _report = Describe(report);
}
