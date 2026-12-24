"""Key-scoped onboarding. Only newly issued personal workspaces opt into this path."""
from pydantic import BaseModel, ConfigDict, Field, field_validator

from . import document_files
from .bootstrap import FIELDS, profile_section
from .general_context import BOOTSTRAP, insert_entry

DEFAULTS = {"name": "마루이", "address": "사용자", "personality": "친절하고 상냥하게"}
REPLIES = {"card_saved": "첫 설정을 저장했어요.", "card_later": "다음에 필요할 때 언제든 말씀해주세요"}


class Submission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    session_id: str | None = None
    later: bool = False
    name: str = Field("", max_length=300)
    address: str = Field("", max_length=300)
    personality: str = Field("", max_length=300)

    @field_validator("name", "address", "personality")
    @classmethod
    def single_line(cls, value):
        value = value.strip()
        if not value.isprintable() or "<!--" in value:
            raise ValueError("invalid profile field")
        return value


async def view(db, owner, sid=None):
    row = await db.one("SELECT state,session_id FROM workspace_setup WHERE owner_id=?", (owner,))
    if not row:
        return {}
    if row["state"] == "card" and db.general_context.markdown_path(owner, BOOTSTRAP).is_file():
        return {"defaults": DEFAULTS}
    if row["state"] in REPLIES and row["session_id"] == sid:
        return {"reply": REPLIES[row["state"]]}
    return {}


async def save(db, owner, body):
    # Caller holds db.tx. A stale tab may read the existing result, never overwrite it.
    current = await view(db, owner, body.session_id)
    if "defaults" not in current:
        return current
    context = db.general_context
    previous = {BOOTSTRAP: context.markdown(owner, BOOTSTRAP)}
    changes = {}
    for key, (path, _, _) in FIELDS.items():
        value = DEFAULTS[key] if body.later else getattr(body, key) or DEFAULTS[key]
        old = context.markdown(owner, path)
        lines = (old or "").splitlines()
        insert_entry(lines, profile_section(key, old or ""), "- " + value)
        new = "\n".join(lines)
        context.validate_model_document(path, old or "", new)
        previous[path] = old
        changes[path] = new
    # The journal restores all four files even after a process interruption.
    changes[BOOTSTRAP] = None
    document_files.publish(db, context.scope(owner), previous, changes)
    state = "card_later" if body.later else "card_saved"
    await db.run("UPDATE workspace_setup SET state=?,session_id=?,revision=revision+1 WHERE owner_id=?",
                 (state, body.session_id, owner))
    return {"reply": REPLIES[state]}
