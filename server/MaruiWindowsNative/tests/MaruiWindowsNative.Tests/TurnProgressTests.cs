using System.Text.Json.Nodes;
using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class TurnProgressTests
{
    [Fact]
    public void ProgressReplacesThePreviousStageAndKeepsElapsedTime()
    {
        var state = new TurnProgress(Obj("status","queued","created_at","2026-01-02T01:00:00Z"));
        Assert.Equal("전달 대기 중",state.Detail);
        Assert.Equal("0:00",state.Elapsed(state.Start.AddSeconds(-1)));
        Assert.Equal("61:05",state.Elapsed(state.Start.AddSeconds(3665)));
        state.Observe(Obj("status","running"));
        Assert.Equal("모델 응답 대기 중",state.Detail);
        state.Report(Obj("current","목록 확인","total",4,"completed",2));
        Assert.Equal("목록 확인 (2/4)",state.Detail);
        state.Stage("tool_returned");
        Assert.Equal("도구 호출 후 모델 응답 대기 중",state.Detail);
        state.Observe(Obj("approvals",new JsonArray(Obj("id","1"))));
        Assert.Equal("승인 대기 중",state.Heading);
        state.Stage("tool");
        Assert.Equal("권한 승인 대기 중…",state.Detail);
        state.Observe(Obj("status","running"));
        Assert.Equal("도구 실행 중",state.Detail);
        state.Writing();
        Assert.Equal("답변 작성 중",state.Detail);
    }

    [Theory]
    [InlineData("web","웹 자료 확인 중")]
    [InlineData("file_read","파일 내용 확인 중")]
    [InlineData("file_edit","파일 변경 처리 중")]
    [InlineData("terminal","터미널 명령 실행 중")]
    [InlineData("memory","관련 기억 확인 중")]
    [InlineData("retry","모델 재시도 대기 중")]
    [InlineData("other","처리 중")]
    public void DisplaysStage(string stage, string expected)
    {
        var state = new TurnProgress(Obj());
        state.Stage(stage);
        Assert.Equal(expected,state.Detail);
        state.Stage("preview",true);
        state.Writing();
        Assert.Equal("보안 입력 준비 중…",state.Detail);
    }
}
