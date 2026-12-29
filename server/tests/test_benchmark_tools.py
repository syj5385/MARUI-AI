"""Keep the comparison independent of ordering, cache hit rates and retries."""
import json

import pytest

from benchmark_tools import compare, score, summary


def case(i, *tools):
    return dict(id=str(i), group="test", expected_tools=tools, memory=[])


def trace(i, *tools):
    usage = dict(model_calls=1, input_tokens=100, output_tokens=15, cached_input_tokens=75,
                 total_tokens=115)
    return dict(id=str(i), status="completed", elapsed=2.5, usage=dict(usage, auxiliary=usage),
                events=[dict(name="tool_call", tool=t, mock=True, schema=True) for t in tools],
                intent="none", memory=[], aux_models=[["test", "medium"]], catalog_size=4,
                sizes=dict(registered=8), rounds=[[100, 75, 15]],
                timing=dict(schedule_ms=1200, pre_submit_ms=1400, schedule_prewarmed=False))


def test_tool_sets_and_usage():
    sample = trace(1, "beta", "alpha", "alpha")
    sample["events"].append(dict(name="tool_search"))
    sample["events"][0].update(schema=False, mock=False)
    sample["candidates"] = ["alpha"]
    result = score(case(1, "alpha", "beta"), sample)
    assert result["exact"] == 1 and result["recommendation_exact"] == result["simulation_exact"] == 0
    assert result["invalid_arguments"] == 1
    assert result["business_sequence"] == "beta alpha alpha"
    assert (result["all_tool_calls"], result["business_calls"], result["searches"]) == (4, 3, 1)
    assert result["total_tokens"] == 230
    assert result["first_token_s"] is None
    assert score(case(1), trace(1))["exact"] == 1
    assert score(case(1), trace(1, "alpha"))["exact"] == 0
    assert score(case(1, "alpha"), sample)["exact"] == 0


def test_compare_aligns_by_id_and_does_not_export_user_content():
    keys = [case(1, "one"), case(2)]
    a = trace(1, "one")
    a.update(thread="sensitive", output="sensitive", prompt="sensitive")
    a["events"][0]["arguments"] = {"input": "sensitive"}
    rows = list(compare(keys, [a, trace(2)], [trace(2), trace(1)]))
    assert [r["exact"] for r in rows] == [1, 0, 1, 1]
    assert "sensitive" not in json.dumps(rows)
    assert summary([dict(rows[0], elapsed_s=t) for t in range(1, 51)])["p95_s"] == 48


def test_rejects_incomplete_or_noncomparable_pairs():
    a = trace(1)
    for b in ([], [a, a], [trace(2)], [dict(a, status="failed")], [dict(a, aux_models=[])],
              [dict(a, catalog_size=3)], [dict(a, rounds=[])], [dict(a, rounds=[[99, 75, 15]])]):
        with pytest.raises(ValueError):
            list(compare([case(1)], [a], b))


def test_explicit_deferred_experiment_requires_exact_names():
    a,b = trace(1),trace(1)
    a["sizes"]["names"] = list("abcdefgh")
    b.update(native_options=["h"],skill_options=4,catalog_size=5,sizes=dict(names=list("abcdefg"),registered=7))
    with pytest.raises(ValueError):
        list(compare([case(1)], [a], [b]))
    assert len(list(compare([case(1)], [a], [b], deferred=["h"]))) == 2
    b["sizes"]["names"][0] = "other"
    with pytest.raises(ValueError):
        list(compare([case(1)], [a], [b], deferred=["h"]))
