"""Administrator trust and independent chat decisions for a whole installed skill."""
import json

from . import tool_history
from .sheets_mcp_client import SheetsMcpError
from .store import encoded

CHOICES = ["이번만 허용", "항상 승인", "취소"]
WRITE = {"gateway.memory.update": "수정", "gateway.memory.delete": "삭제"}


class Review(Exception):
    def __init__(self, token, question):
        self.token = token
        self.question = question


def policy(skill, policies):
    sid = skill["id"]
    stamp = tool_history.fingerprint(skill)
    saved = policies.get(sid, {})
    if saved.get("stamp") != stamp:
        saved = dict(review=bool(saved.get("trusted") or saved.get("review")))
    return dict(skill_id=sid, name=skill["name"], stamp=stamp,
                trusted=bool(saved.get("trusted")), review=bool(saved.get("review")),
                update=bool(saved.get("update")), delete=bool(saved.get("delete")))


async def store(db, owner, revision, grants, policies):
    await db.run("""INSERT OR REPLACE INTO memory_grants(owner_id, revision, body, policies)
                    VALUES(?,?,?,?)""", (owner, revision+1, encoded(grants), encoded(policies)))


async def invalidate(db, owner, skills):
    """Clear approvals on edit, including a change followed by a rollback to identical bytes."""
    row = await db.one("SELECT * FROM memory_grants WHERE owner_id=?", (owner,))
    if not row:
        return
    from . import skill_files
    before = (await skill_files.load(db,owner))["skills"]
    current = {s["id"]: tool_history.fingerprint(s) for s in skills}
    changed = [s for s in before if current.get(s["id"]) != tool_history.fingerprint(s)]
    if not changed:
        return
    retired = {s.tool_id for s in tool_history.scripts(owner,changed)}
    grants = [g for g in json.loads(row["body"]) if g["tool_id"] not in retired]
    policies = json.loads(row["policies"])
    for skill in changed:
        sid = skill["id"]
        prior = policies.pop(sid, {})
        if sid in current and (prior.get("trusted") or prior.get("review")):
            policies[sid] = dict(stamp=current[sid], review=True)
    await store(db, owner, row["revision"], grants, policies)


def configure(skills, policies, edit):
    if not isinstance(edit,dict) or not isinstance(edit.get("skill_id"),str):
        raise SheetsMcpError("invalid_skill_arguments")
    sid = edit["skill_id"]
    current = skills.get(sid)
    if not current or current["stamp"] != edit.get("stamp"):
        raise SheetsMcpError("memory_grants_conflict")
    trusted, update = edit.get("trusted"), edit.get("update")
    if type(trusted) is not bool or type(update) is not bool or (update and not trusted):
        raise SheetsMcpError("invalid_skill_arguments")
    # The administrator can revoke deletion consent but cannot silently grant it.
    policies[sid] = dict(stamp=current["stamp"], trusted=trusted, update=update,
                         delete=trusted and current["trusted"] and current["delete"] and edit.get("delete") is True)


async def authorize(db, job, row, skill, op, target, answers, runtime):
    """Run inside the document transaction. Never hold the lock while waiting for a human."""
    sid = skill["skill_id"]
    key = (job["owner_id"], sid, skill["stamp"], row["revision"])
    once = getattr(runtime, "memory_once", {})
    jid = job.get("job_id")
    name = json.dumps(skill["name"], ensure_ascii=False)
    label = f'{name} ({skill["stamp"][:10]})'
    save = False
    if skill["review"] and once.get(jid) != key:
        token = (*key, "trust")
        if token not in answers:
            raise Review(token, f"스킬 변경 후 기억문서 접근 · {label}\n"
                         "모든 일반 기억 폴더의 목록·읽기·폴더 및 파일 생성·내용 추가를 허용할까요? "
                         "문서가 외부로 전송될 수 있습니다. 수정과 삭제는 따로 확인합니다. "
                         "이번만 허용은 현재 실행에만 적용됩니다.")
        if answers[token] == CHOICES[1]:
            skill.update(trusted=True, review=False)
            save = True
        else:
            once[jid] = key
    if op in WRITE:
        action = op.rsplit(".",1)[1]
        if not skill[action]:
            token = (*key, op, target)
            if token not in answers:
                scope = "모든 일반 기억 폴더" if skill["trusted"] or skill["review"] else "권한을 부여한 경로"
                raise Review(token, f"기억문서 {WRITE[op]} 승인 · {label}\n대상 {target}\n"
                             f"항상 승인하면 이 스킬 버전이 {scope}에서 다시 묻지 않고 {WRITE[op]}할 수 있습니다.")
            if answers[token] == CHOICES[1]:
                skill[action] = True
                save = True
    if save:
        policies = json.loads(row["policies"])
        policies[sid] = {k:skill[k] for k in ("stamp","trusted","review","update","delete")}
        await store(db, job["owner_id"], row["revision"], json.loads(row["body"]), policies)
        if once.get(jid) == key:
            once[jid] = (*key[:-1], row["revision"]+1)


async def ask(runtime, job, review):
    from . import job_operations
    if not runtime or not job.get("job_id"):
        raise SheetsMcpError("memory_approval_required")
    result = await job_operations.ask(runtime, job, dict(question=review.question, choices=CHOICES),
                                      memory_consent=True)
    if result.get("choice") not in CHOICES[:2]:
        raise SheetsMcpError("memory_approval_denied")
    return result["choice"]
