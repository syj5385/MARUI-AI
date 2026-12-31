using MaruiWindowsNative.Core.Services;
using static MaruiWindowsNative.Core.Json.JsonHelpers;
using Xunit;

namespace MaruiWindowsNative.Tests;

public class TurnUsageTests
{
    [Fact]
    public void ClaudeVersionInUsage()
    {
        var turn = Obj("usage", Obj("actual_model", "claude-opus-4-6"));
        Assert.Contains("claude-opus-4-6", TurnUsage.Details(turn));
    }

    [Fact]
    public void TotalOverridesUsageAndIncludesCacheAndReasoningOnlyOnce()
    {
        var part = Obj("input_tokens", 1000, "output_tokens", 55, "cached_input_tokens", 900,
            "model_calls", 1, "reasoning_output_tokens", 5);
        var turn = Obj("token_totals", part, "usage", Obj("input_tokens", 9, "output_tokens", 1),
            "token_details", Obj("total", part, "main", part, "models", new[] { "Luna" }));
        Assert.Equal("[↓ 55 / ↑ 100 / C 900]", TurnUsage.Summary(turn));
        var details = TurnUsage.Details(turn);
        Assert.Contains("90.0%", details);
        Assert.Contains("총 토큰 1,055", details);
        Assert.Contains("출력 55 · 추론 5", details);
    }

    [Fact]
    public void FallbackIncludesAuxiliaryWithoutInferringCacheFromOneCall()
    {
        var usage = Obj("input_tokens", 1000, "output_tokens", 200, "cached_input_tokens", 900,
            "auxiliary", Obj("input_tokens", 500, "output_tokens", 50));
        Assert.Equal("[↓ 250 / ↑ 전체 1,500 / C 미집계]", TurnUsage.Summary(Obj("usage", usage)));
        Assert.Equal("", TurnUsage.Summary(Obj("usage", Obj("input_tokens", 50))));
        Assert.Equal("", TurnUsage.Summary(Obj("usage", Obj("context_used_tokens", 4000))));
        Assert.Equal("컨텍스트 4000 / 100000 토큰", TurnUsage.Session(Obj("context_used_tokens", 4000, "context_window_tokens", 100000)));
    }

    [Theory]
    [InlineData(0, "[↓ 1,234 / ↑ 5,678]")]
    [InlineData(5678, "[↓ 1,234 / ↑ 0 / C 5,678]")]
    [InlineData(6000, "[↓ 1,234 / ↑ 전체 5,678 / C 미집계]")]
    public void CacheBoundsAreExplicit(int cached, string expected)
    {
        var turn = Obj("token_totals", Obj("input_tokens", 5678, "output_tokens", 1234),
            "token_details", Obj("total", Obj("cached_input_tokens", cached)));
        Assert.Equal(expected, TurnUsage.Summary(turn));
        Assert.Contains("세부 사용량 미집계", TurnUsage.Details(turn));
    }
}
