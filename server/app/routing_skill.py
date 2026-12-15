"""Declarative policy for the Marui relay and its bundled install template."""
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Intent = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,23}$")]
Rule = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=600)]
ServiceId = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_-]{0,47}$")]
ConnectionId = Annotated[str, StringConstraints(pattern=r"^conn_[a-f0-9]{32}$")]
SessionId = Annotated[str, StringConstraints(pattern=r"^sess_[a-f0-9]{32}$")]


class PolicyModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class TargetStage(PolicyModel):
    state: Literal["active", "resumable"]
    sort_by: Annotated[list[Literal["preferred", "recently_seen", "recently_used"]], Field(min_length=1, max_length=3)]


class RoutingPolicy(PolicyModel):
    service_id: ServiceId = "marui"
    preferred_connection_ids: Annotated[list[ConnectionId], Field(max_length=25)] = Field(default_factory=list)
    entrypoints: Annotated[list[Literal["web", "explicit"]], Field(max_length=2)]
    intents: Annotated[dict[Intent, Rule], Field(max_length=10)]
    ignore: Annotated[str, StringConstraints(max_length=1200)]
    online_within_seconds: Annotated[int, Field(ge=12, le=300)]
    preferred_session_ids: Annotated[list[SessionId], Field(max_length=25)]
    only_preferred_sessions: bool
    targets: Annotated[list[TargetStage], Field(max_length=2)]
    queued_reply: Rule
    no_target_reply: Rule

    @model_validator(mode="after")
    def unique_values(self):
        lists = [
            self.entrypoints, self.preferred_connection_ids, self.preferred_session_ids,
            [stage.state for stage in self.targets],
        ]
        lists.extend(stage.sort_by for stage in self.targets)
        if any(len(values) != len(set(values)) for values in lists):
            raise ValueError("Routing policy contains duplicate entries")
        return self


INSTALL_POLICY = RoutingPolicy.model_validate_json(Path(__file__).with_name("marui_relay_policy.json").read_bytes())


def read_policy(value):
    return RoutingPolicy.model_validate_json(value) if value is not None else None
