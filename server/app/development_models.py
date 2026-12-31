"""Model options reported by a paired development worker, scoped to its owner."""

import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .store import encoded, uid

PATH = "/v1/settings/development-models"
WORKER = "local-mac"
KINDS = {"marui-review": "analysis", "marui-edit": "edit", "marui-pr": "pr"}
LABELS = {"analysis": "분석", "edit": "로컬 수정", "pr": "PR용 수정", "review": "독립 코드 리뷰"}
ModelID = Annotated[str, Field(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,79}$")]
Effort = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_-]{0,23}$")]
Role = Literal["analysis", "edit", "pr", "review"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Selection(Strict):
    model: ModelID
    effort: Effort


class Catalog(Strict):
    models: dict[ModelID, Annotated[list[Effort], Field(min_length=1, max_length=12)]] = Field(
        min_length=1, max_length=64
    )
    defaults: dict[Role, Selection]

    @model_validator(mode="after")
    def verify(self):
        if set(self.defaults) != set(LABELS) or any(
            item.effort not in self.models.get(item.model, []) for item in self.defaults.values()
        ):
            raise ValueError("Unsupported worker default")
        return self


class Advertise(Strict):
    development: Catalog


class Update(Strict):
    revision: str = Field(min_length=1, max_length=80)
    role: Role | None = None
    model: ModelID | None = None
    effort: Effort | None = None
    reset: bool = False

    @model_validator(mode="after")
    def verify(self):
        if self.reset:
            if self.model or self.effort:
                raise ValueError("No selection allowed on reset")
        elif not self.role or not (self.model or self.effort):
            raise ValueError("Select a role and model or effort")
        return self


async def advertise(db, worker, catalog):
    from .external_jobs import check

    check(
        worker["name"] == WORKER and set(KINDS) <= set(json.loads(worker["kinds"])),
        "worker_not_allowed",
        403,
    )
    data = encoded(catalog.model_dump())
    await db.run(
        """INSERT INTO development_models(owner,worker,catalog,revision) VALUES(?,?,?,?)
        ON CONFLICT(owner,worker) DO UPDATE SET catalog=excluded.catalog,revision=excluded.revision
        WHERE catalog<>excluded.catalog""",
        (worker["owner"], WORKER, data, uid("models")),
    )


async def settings(db, owner):
    row = await db.one(
        """SELECT d.* FROM development_models d JOIN external_workers w
        ON w.owner=d.owner AND w.name=d.worker JOIN clients c ON c.owner_id=w.owner
        WHERE d.owner=? AND d.worker=? AND c.enabled AND c.token_hash=w.key_hash""",
        (owner, WORKER),
    )
    if not row:
        return None
    catalog = json.loads(row["catalog"])
    overrides = json.loads(row["overrides"])
    profiles = []
    for key, label in LABELS.items():
        selected = overrides.get(key, catalog["defaults"][key])
        profiles.append(
            {
                "role": key,
                "label": label,
                **selected,
                "supported": selected["effort"] in catalog["models"].get(selected["model"], []),
                "recommended": catalog["defaults"][key],
            }
        )
    return {
        "worker": WORKER,
        "revision": row["revision"],
        "profiles": profiles,
        "models": [{"id": key, "efforts": levels} for key, levels in catalog["models"].items()],
    }


async def update(db, owner, body):
    from .external_jobs import check

    current = await settings(db, owner)
    check(current, "worker_unavailable", 404)
    check(body.revision == current["revision"], "development_models_changed")
    catalog = {item["id"]: item["efforts"] for item in current["models"]}
    overrides = {}
    for profile in current["profiles"]:
        role = profile["role"]
        selected = {k: profile[k] for k in ("model", "effort")}
        if body.reset and body.role in (None, role):
            continue
        if role == body.role:
            model = body.model or selected["model"]
            effort = body.effort or selected["effort"]
            check(effort in catalog.get(model, []), "invalid_model_effort", 422)
            selected = {"model": model, "effort": effort}
        if selected != profile["recommended"]:
            overrides[role] = selected
    await db.run(
        "UPDATE development_models SET overrides=?,revision=? WHERE owner=? AND worker=?",
        (encoded(overrides), uid("models"), owner, WORKER),
    )
    return await settings(db, owner)


def for_job(settings, kind):
    roles = [KINDS[kind]]
    if kind == "marui-pr":
        roles.append("review")
    return {
        p["role"]: {"model": p["model"], "effort": p["effort"]}
        for p in settings["profiles"]
        if p["role"] in roles
    }
