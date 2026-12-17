"""Immutable reply-scoped runner actions and authenticated live image streams."""
import ast
import asyncio
import base64
import hashlib
import re
import shlex
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from . import key_runner

MIME = "application/vnd.marui.interactive+json"
Identifier = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,47}$")]
Label = Annotated[str, Field(min_length=1, max_length=100)]


class Schema(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Argument(Schema):
    id: Identifier
    label: Label
    kind: Literal["string","integer","number","boolean"]="string"


class Action(Schema):
    id: Identifier
    label: Label
    inputs: list[Argument] = Field(default_factory=list, max_length=12)
    python: str | None = Field(default=None,min_length=1,max_length=32768)
    tool_id: str | None = Field(default=None,pattern=r"^skill\.[0-9a-f]{64}$")
    version: str | None = Field(default=None,pattern=r"^[0-9a-f]{64}$")
    service_id: str | None = Field(default=None,min_length=1,max_length=100)
    message: str | None = Field(default=None,min_length=1,max_length=12000)
    connection: str | None = Field(default=None,pattern=r"^[a-z][a-z0-9_-]{0,47}$")
    revision: str | None = Field(default=None,pattern=r"^[a-zA-Z0-9_-]{12,90}$")

    @model_validator(mode="after")
    def valid_target(self):
        if (sum(bool(x) for x in (self.python,self.tool_id,self.connection,self.service_id))!=1
                or bool(self.service_id)!=bool(self.message)
                or bool(self.tool_id)!=bool(self.version) or bool(self.connection)!=bool(self.revision)
                or self.connection and self.inputs or not self.tool_id and any(i.kind!="string" for i in self.inputs)):
            raise ValueError("select one target")
        return self


class Stream(Schema):
    source: Identifier
    label: Label


class ToolStream(Schema):
    label: Label
    tool_id: Annotated[str, Field(pattern=r"^skill\.[0-9a-f]{64}$")]
    version: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    arguments: dict[Identifier, str | int | bool] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def public_inputs(self):
        if any(isinstance(v, str) and (not v.isprintable() or len(v)>128 or "://" in v or "@" in v)
               for v in [self.label, *self.arguments.values()]):
            raise ValueError("only non-secret stream inputs")
        return self


class View(Schema):
    template: Literal["shared_expense"] | None = None
    inline: bool = False
    html: str = Field(default="", max_length=131072)
    actions: list[Action] = Field(default_factory=list, max_length=16)
    stream: Stream | ToolStream | None = None

    @model_validator(mode="after")
    def check(self):
        if self.template:
            if self.actions or self.html or self.stream or self.inline:
                raise ValueError("templates cannot contain custom code")
            return self
        if any(a.connection for a in self.actions) and (self.html or self.inline or self.stream or len(self.actions)!=1):
            raise ValueError("credentials require native controls")
        if self.inline and (not self.html.strip() or not self.actions):
            raise ValueError("inline requires html and actions")
        if self.inline:
            for action in self.actions:
                if action.tool_id or action.service_id:
                    continue
                try:
                    tree = ast.parse(action.python)
                except (SyntaxError, ValueError, RecursionError) as exc:
                    raise ValueError("invalid action Python") from exc
                if not any(isinstance(node, ast.FunctionDef) and node.name == "run" for node in tree.body):
                    raise ValueError("missing run entry point")
        if not self.actions and not self.stream:
            raise ValueError("empty view")
        for items in [self.actions, *(a.inputs for a in self.actions)]:
            if len({item.id for item in items}) != len(items):
                raise ValueError("duplicate ID")
        return self

    def controls(self):
        return self.model_dump(exclude_none=True,exclude={"html": True, "actions": {"__all__": {"python"}}})


# Recognize only the original, inert demonstration bundles. Never execute their HTML or Python.
LEGACY_EXPENSE = {
    "e89808ba6541a75fdcdf5a925542ff37bf17871419db5153919d3e67ed5f50d8",
    "e8b02524f3420f30c23001e60c748cf473c22b471363f3d9b1f39b1019855bc2",
    "9d6a8e9cc54dba5cbcf1740e1ba59a8753c92e97449aad992000408b3fd6f6f0",
}


def legacy_expense(data):
    return bool(data and hashlib.sha256(data).hexdigest() in LEGACY_EXPENSE)


def expense_template(name, data):
    if name == "shared-expense-upload.marui.json" and legacy_expense(data):
        return True
    view = parse(data) if data else None
    return bool(view and view.template == "shared_expense")


class StateUpdate(Schema):
    revision: int = Field(ge=0)
    state: dict


def parse(data):
    try:
        return View.model_validate_json(data)
    except ValidationError:
        return None


class Invocation(Schema):
    request_id: Annotated[str, Field(pattern=r"^[a-f0-9-]{36}$")]
    inputs: dict[Identifier, Annotated[str, Field(max_length=4096)]] = Field(max_length=12)


async def read_frame(reader):
    # FFmpeg mpjpeg frames carry their exact byte length, including for JPEGs with metadata.
    header = await reader.readuntil(b"\r\n\r\n")
    if len(header) > 1024:
        raise ValueError("oversize header")
    match = re.search(rb"(?im)^Content-length: (\d{1,7})\r?$", header)
    if not match or not 0 < (size := int(match[1])) <= 512 * 1024:
        raise ValueError("invalid frame size")
    frame = await reader.readexactly(size)
    if not frame.startswith(b"\xff\xd8") or not frame.endswith(b"\xff\xd9"):
        raise ValueError("invalid JPEG")
    return base64.b64encode(frame) + b"\n"


async def start_stream(owner, source):
    worker = Path(__file__).with_name("preview_stream_worker.py").read_text()
    command = shlex.join(["timeout", "300", "python3", "-c", worker, source])
    return await key_runner.ssh_process(owner, command, stderr=asyncio.subprocess.DEVNULL)


async def close_stream(process):
    if process.returncode is None:
        try:
            process.kill()
        except ProcessLookupError:
            pass
    # A paused stdout pipe can keep wait() pending even after the SSH child exits.
    await process.communicate()
