"""One decision per card. Resolve local text spans without regenerating the document."""

from copy import deepcopy
from . import document_context
from .store import encoded

KEEP, APPLY = "기존 내용 유지", "새 내용 반영"
CANCEL, RETRY = "전체 변경 취소", "이전 답변 다시 처리"
NOTE = "\n\n추가 의견: "


def require(condition):
    if not condition:
        raise ValueError("service_document_review_failed")


def issues(review, name, item, existing, index):
    rows = review.get("conflicts")
    require(isinstance(rows, list) and 1 <= len(rows) <= 24)
    result = {}
    for pos, row in enumerate(rows):
        require(isinstance(row, dict))
        for key in ("subject", "current", "proposed", "quote", "keep"):
            require(isinstance(row.get(key), str))
        subject, current, proposed = (row[k].strip() for k in ("subject", "current", "proposed"))
        for label in (subject, current, proposed):
            require(0 < len(label) <= 200 and label.isprintable() and not any(s in label for s in "?？"))
        require(current != proposed and not {current, proposed}.intersection({CANCEL, RETRY}))
        quote, keep = row["quote"], row["keep"]
        require(keep.strip() and keep in existing)
        require(len(keep) <= 4000 and len(quote) <= 4000)
        require(quote.strip() and item.value.count(quote) == 1)
        start = item.value.index(quote)
        end = start + len(quote)
        require(all(end <= other["start"] or start >= other["end"] for other in result.values()))
        whole = (
            len(rows) == 1
            and item.value.strip() == quote.strip()
            and (
                not item.markdown
                or (item.previous or existing).strip().lstrip("-* ") == keep.strip().lstrip("-* ")
            )
        )
        result[f"{index}.{pos}"] = dict(
            index=index,
            start=start,
            end=end,
            quote=quote,
            keep=keep,
            name=name,
            subject=subject,
            options=[current, proposed],
            whole=whole,
        )
    return result


async def checked_issues(service, turn, review, name, item, existing, index):
    try:
        return issues(review, name, item, existing, index)
    except ValueError:
        # Never append a second, contradictory rule just because the reviewer missed a span.
        rows = review.get("conflicts")
        require(isinstance(rows, list) and 1 <= len(rows) <= 24)
        retry = await document_context.decide(
            service,
            turn,
            {
                "conflicts": rows,
                "old": existing,
                "new": item.value,
            },
            locate=True,
        )
        require(
            retry["decision"] == "conflict"
            and isinstance(retry.get("conflicts"), list)
            and len(retry["conflicts"]) >= len(rows)
        )
        return issues(retry, name, item, existing, index)


def first(draft):
    return next(iter(draft["conflicts"].items()))


def options(draft):
    if not draft:
        return [KEEP, APPLY]
    _, issue = first(draft)
    if "retry" in draft:
        return [RETRY, CANCEL]
    if isinstance(issue, str):
        return [KEEP, APPLY]
    return issue["options"] + ([] if issue["whole"] and len(draft["items"]) == 1 else [CANCEL])


def prompt(draft):
    _, issue = first(draft)
    if isinstance(issue, str):  # Pending drafts written by the previous server.
        return issue
    total = draft["total"]
    count = f" ({total - len(draft['conflicts']) + 1}/{total})" if total > 1 else ""
    return f"{issue['name']} · {issue['subject']}{count} — 어느 쪽을 적용할까요?"


def question_text(question, draft=None):
    return encoded({"gateway_clarification": question, "options": options(draft)})


def model_issue(key, issue):
    if isinstance(issue, str):
        return {"id": key, "question": issue, "options": [KEEP, APPLY]}
    return {"id": key, **{k: issue[k] for k in ("subject", "options", "quote", "keep")}}


def apply_answers(draft):
    for index, entry in enumerate(draft["items"]):
        edits = [a for a in draft["edits"] if a["index"] == index]
        if not edits:
            continue
        if any(a["value"] is None for a in edits):
            draft["items"][index] = None
            continue
        value = entry[0]["value"]
        for edit in sorted(edits, key=lambda a: a["start"], reverse=True):
            start, end = edit["start"], edit["end"]
            value = value[:start] + edit["value"] + value[end:]
        entry[0]["value"] = value


async def resolve(service, turn, saved, reply):
    draft = deepcopy(saved)
    key, issue = first(draft)
    available = options(draft)
    if reply.partition(NOTE)[0] == CANCEL and CANCEL in available:
        draft.update(items=[], conflicts={}, cancelled=True)
        return draft
    if "retry" in draft:
        previous = draft.pop("retry")
        if reply == RETRY:
            reply = previous
        elif reply.startswith(RETRY + NOTE):
            reply = previous + NOTE + reply[len(RETRY + NOTE) :]
    labels = options(draft)[:2]
    choice, sep, opinion = reply.partition(NOTE)
    if choice not in labels:
        choice, opinion = "", reply
    if choice and not sep:
        result = {"decision": "keep" if choice == labels[0] else "apply"}
    else:
        # Expose only the active change's conflicting spans. No unrelated service or full guide.
        scope = {
            k: v
            for k, v in draft["conflicts"].items()
            if k == key or isinstance(issue, dict) and isinstance(v, dict) and v["index"] == issue["index"]
        }
        data = {
            "reply": reply,
            "selected": choice,
            "opinion": opinion,
            "issues": [model_issue(k, v) for k, v in scope.items()],
        }
        if "clarify" in draft:
            data["earlier_reply"] = draft["clarify"]
        result = await document_context.decide(service, turn, data, resolution=True)
        if result["decision"] == "unrelated":
            if not choice:
                return None
            result = {"decision": "unclear"}
        if result["decision"] == "unclear":
            draft["clarify"] = reply
            detail = result.get("missing")
            draft["note"] = (
                detail.strip().rstrip("?？") + " — 적용할 조건을 알려 주세요."
                if isinstance(detail, str)
                and 0 < len(detail.strip()) <= 240
                and not any(mark in detail.strip().rstrip("?？") for mark in "?？")
                else "적용할 조건을 구체적으로 알려 주세요."
            )
            return draft
    draft.pop("clarify", None)
    draft.pop("note", None)
    draft.setdefault("edits", [])
    also = result.get("also", [])
    require(isinstance(also, list))
    for answer in [dict(result, id=key), *also]:
        require(isinstance(answer, dict))
        target = answer.get("id")
        require(isinstance(target, str) and target in draft["conflicts"])
        part = draft["conflicts"].pop(target)
        decision = answer.get("decision")
        require(decision in ("keep", "apply", "custom"))
        if isinstance(part, str):
            require(target == key)
            value = draft["items"][int(key)][0]["value"]
            require(decision != "custom" or len(value) <= 1000 and "\n" not in value)
            part = dict(index=int(key), whole=True, start=0, end=len(value))
        else:
            require(isinstance(issue, dict) and issue["index"] == part["index"])
        if "subject" in part:
            description = (
                answer.get("value") if decision == "custom" else part["options"][int(decision == "apply")]
            )
            require(isinstance(description, str))
            summary = " ".join(description.split())
            draft.setdefault("answers", []).append(
                f"- {part['subject']} · {summary[:240]}" + ("…" if len(summary) > 240 else "")
            )
        if decision == "apply":
            continue
        if decision == "keep":
            value = None if part["whole"] else part["keep"]
        else:
            value = answer.get("value")
            require(isinstance(value, str) and 0 < len(value.strip()) <= 4000)
        draft["edits"].append(dict(index=part["index"], start=part["start"], end=part["end"], value=value))
    if not draft["conflicts"]:
        apply_answers(draft)
    return draft
