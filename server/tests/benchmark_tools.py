"""Compare two checked general-chat trials without exporting prompts or session IDs.

Usage: python tests/benchmark_tools.py answer-key.json baseline-checked.json candidate-checked.json results.csv
The input traces are the session-audited records from the isolated evaluation worker.
"""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path


def check(condition, message):
    if not condition:
        raise ValueError(message)


def index(rows):
    by_id = {row["id"]: row for row in rows}
    check(by_id and len(by_id) == len(rows), "Empty or duplicate evaluation IDs")
    return by_id


def score(key, run):
    """One row per case. Repeated business tool calls count only once for selection."""
    qid = key["id"]
    check(run["id"] == qid and run["status"] == "completed", f"{qid}: incomplete turn")
    expected = set(key["expected_tools"])
    events = run["events"]
    calls = [event for event in events if event.get("tool")]
    selected = list(dict.fromkeys(event["tool"] for event in calls))
    simulated = {e["tool"] for e in calls if e.get("schema") and e.get("mock")}
    recommended = run.get("candidates", [])
    timing = run["timing"]
    main = run["usage"]
    aux = main["auxiliary"]
    for usage in (main, aux):
        check(usage["total_tokens"] == usage["input_tokens"] + usage["output_tokens"],
              f"{qid}: token total mismatch")
        check(0 <= usage["cached_input_tokens"] <= usage["input_tokens"], f"{qid}: invalid cache")
    rounds = run["rounds"]
    check(len(rounds) == main["model_calls"] > 0, f"{qid}: round count mismatch")
    for i, name in enumerate(("input_tokens", "cached_input_tokens", "output_tokens")):
        check(sum(part[i] for part in rounds) == main[name], f"{qid}: {name} mismatch")
    check(math.isfinite(run["elapsed"]) and run["elapsed"] > 0, f"{qid}: invalid elapsed time")
    have_decision = bool(run.get("intent"))
    return {
        "expected": " ".join(sorted(expected)),
        "selected": " ".join(selected),
        "business_sequence": " ".join(event["tool"] for event in calls),
        "recommended": " ".join(recommended),
        "exact": int(set(selected) == expected),
        "simulation_exact": int(simulated == expected),
        "recommendation_exact": int(have_decision and set(recommended) == expected),
        "memory_exact": int(have_decision and set(run.get("memory", [])) == set(key["memory"])),
        "elapsed_s": run["elapsed"],
        "first_token_s": timing["ttft_ms"] / 1000 if timing.get("ttft_ms") else None,
        "classification_s": timing["schedule_ms"] / 1000,
        "pre_submit_s": timing["pre_submit_ms"] / 1000,
        "main_calls": main["model_calls"],
        "aux_calls": aux["model_calls"],
        "business_calls": len(calls),
        "all_tool_calls": len(events),
        "searches": sum(e["name"] == "tool_search" for e in events),
        "describes": sum(e["name"] == "tool_describe" for e in events),
        "guides": sum(e.get("native_action") == "guide" for e in events),
        "documents": sum(e["name"] == "markdown_document" for e in events),
        "read_sections": sum(e.get("native_action") == "read_section" for e in events),
        "progress": sum(e["name"] == "report_progress" for e in events),
        "secure_input": sum(e["name"] == "tool_secure_input" for e in events),
        "invalid_arguments": sum(not e.get("schema") for e in calls),
        "first_input": rounds[0][0],
        "first_cached": rounds[0][1],
        "main_input": main["input_tokens"],
        "aux_input": aux["input_tokens"],
        "main_output": main["output_tokens"],
        "aux_output": aux["output_tokens"],
        "main_cached": main["cached_input_tokens"],
        "aux_cached": aux["cached_input_tokens"],
        "total_tokens": main["total_tokens"] + aux["total_tokens"],
    }


def compare(keys, baseline, candidate, *, deferred=()):
    """Require the exact same tool universe even in an explicit exposure experiment."""
    moved = set(deferred)
    check(len(moved) == len(deferred), "Duplicate deferred names")
    answers = index(keys)
    trials = [index(baseline), index(candidate)]
    for trial in trials:
        check(trial.keys() == answers.keys(), "Mismatched question sets")
    for qid, key in answers.items():
        left, right = (trial[qid] for trial in trials)
        check(left["aux_models"] == right["aux_models"], f"{qid}: inconsistent aux_models")
        check(left["catalog_size"] + len(moved) == right["catalog_size"], f"{qid}: inconsistent catalog_size")
        check(left["sizes"]["registered"] == right["sizes"]["registered"] + len(moved), f"{qid}: tool count")
        if moved:
            before, after = (set(r["sizes"].get("names", [])) for r in (left, right))
            check(len(before) == left["sizes"]["registered"] and len(after) == right["sizes"]["registered"]
                  and before == after | moved and not after & moved, f"{qid}: unexpected direct tools")
            check(sorted(moved) == sorted(right.get("native_options", []))
                  and right.get("skill_options") == left["catalog_size"], f"{qid}: unexpected candidates")
        check(left["timing"].get("schedule_prewarmed") == right["timing"].get("schedule_prewarmed"),
              f"{qid}: different connection warmup")
        for label, row in zip(("baseline", "candidate"), (left, right)):
            yield {"id": qid, "group": key["group"], "arm": label, **score(key, row)}


def summary(rows):
    times = sorted(row["elapsed_s"] for row in rows)
    return {
        "n": len(rows),
        "matched": sum(row["exact"] for row in rows),
        "mean_s": round(statistics.mean(times), 3),
        "median_s": statistics.median(times),
        "p95_s": times[math.ceil(.95 * len(times)) - 1],
        "calls": sum(row["main_calls"] + row["aux_calls"] for row in rows),
        "tokens": sum(row["total_tokens"] for row in rows),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("answers", "baseline", "candidate", "out"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--defer", action="append", default=[], help="One audited tool moved from direct to eligible candidates")
    args = parser.parse_args()
    rows = list(compare(*(json.loads(path.read_text(encoding="utf-8"))
                          for path in (args.answers, args.baseline, args.candidate)), deferred=args.defer))
    with args.out.open("w", newline="", encoding="utf-8-sig") as stream:
        writer = csv.DictWriter(stream, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    for arm in ("baseline", "candidate"):
        print(arm, summary([row for row in rows if row["arm"] == arm]))


if __name__ == "__main__":
    main()
