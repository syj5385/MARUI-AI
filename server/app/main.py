"""HTTP API for the local Codex Gateway."""
import asyncio
import base64
import csv
import hmac
import hashlib
import tempfile
import io
import json
import logging
import math
import os
import re
import secrets
import time
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
from copy import deepcopy
from pathlib import Path
from typing import Annotated, Literal

import edge_tts
from aiohttp import ClientError
from cryptography.fernet import InvalidToken
from edge_tts.exceptions import EdgeTTSException, NoAudioReceived
from fastapi import Depends, FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import ValidationError, BaseModel, ConfigDict, Field, StringConstraints, field_validator, model_validator

from . import intent_chips
from . import chat_uploads, vault, tool_capabilities, secure_actions, tool_development, sdk_catalog as sdk_settings
from . import skill_review, skill_versions, skill_format, skill_edits, skill_history, session_skills
from . import service_documents, service_workspace, media_preview, web_research, skill_import, reply_views, interactive_view, key_runner
from . import first_setup, work_history, result_inbox, storage_management, usage_meter, memory_language, android_updates, image_thumbs
from .terminal_activity import activity as terminal_activity
from .antigravity import Antigravity
from .artifacts import copy_artifacts, disposition as artifact_disposition, references as artifact_references
from .attachments import CHAT_MEDIA_TYPE, CHAT_METADATA_LIMIT, ATTACHMENT_BODY_LIMIT, Attachment, image_reference, reply_reference
from .backend import BackendError, CODEX_VERSION, Codex
from .general_instructions import InstructionText
from .keys import can_approve_general_tools, can_approve_service_terminal, copy_token, issue, revoke
from .managed_services import (
    HOUSEHOLD_LEDGER_SERVICE_ID, SERVICE_CATALOG, get_service_definition,
    normalize_mcp_bindings, primary_mcp_ref, serialize_ledger_ref, service_readiness, service_view,
)
from .service_memory import MemoryError as ServiceMemoryError
from .marui import (
    EXPIRED_QUEUE_REPLY, EXPIRED_RUN_REPLY, MARUI_ONLINE_SECONDS, MARUI_QUEUE_SECONDS,
    MARUI_RUN_SECONDS, MARUI_TEXT_LIMIT, result_view,
)
from .routing_skill import (
    INSTALL_POLICY, ServiceId,
)
from . import plan_lookup
from .service import Gateway, MAX_QUEUE, MAX_TURNS, RETENTION
from . import library_ui, execution_approval, tool_access, tool_diagnostics, tool_optimization, tool_testing, chat_plan, scheduled_tools, schedules, task_progress, tool_library, tool_history, tool_policy, tool_runtime, tool_files, skill_files as packages
from .service_batch import batch_view
from .service_cache import (
    get_cache_settings, invalidate_service_cache, list_cacheable_services, record_service_cache, save_cache_settings,
)
from .service_tools import BANK_SKILL_ID, has_web_tools, script_tools, selected_service_skills
from .sheets_mcp_client import SheetsMcpError
from .store import Store, TERMINAL, digest, encoded, uid, utc
from .web_login import COOKIE, PASSWORD_MAX, SESSION_SECONDS, WebLogin

VERSION = "1.0.0"
BODY_LIMIT = int(os.getenv("MAX_BODY_BYTES", "131072"))
RATE_LIMIT = int(os.getenv("RATE_LIMIT", "60"))
SSE_HEARTBEAT = float(os.getenv("SSE_HEARTBEAT_SECONDS", "15"))
DEFAULT_TTL = int(os.getenv("SESSION_TTL_SECONDS", "3600"))
TTL = Annotated[int, Field(ge=1, le=604800)]
Text = Annotated[str, StringConstraints(min_length=1, max_length=32000)]
KeyInstructions = InstructionText
Name = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Model = Annotated[str, StringConstraints(min_length=1, max_length=120)]
Effort = Literal["none", "minimal", "low", "medium", "high", "xhigh", "max"]
SessionStatus = Literal["active", "idle", "closed", "expired", "unavailable"]
Bearer = HTTPBearer(auto_error=False)
KEY_WEB = Path(__file__).with_name("key_web")
HOME_WEB = Path(__file__).with_name("home_web")
CHAT_WEB = Path(__file__).with_name("chat_web")
UPDATE_NOTES = Path(__file__).resolve().parent.parent / "update.md"
CHAT_COOKIE = "__Host-llm-chat"
CHAT_LOGIN_SECONDS = 30 * 24 * 60 * 60
CHAT_SKILLS_PATH = "/v1/skills"
BRAVE_KEY_PATH = CHAT_SKILLS_PATH + "/brave-key"
CHAT_SETTINGS_PATH = "/v1/settings"
CHAT_GENERAL_SETTINGS_PATH = "/v1/settings/general"
CHAT_TOOL_APPROVAL_PATH = "/v1/settings/general/tool-approval"
MEMORY_LANGUAGE_PATH = CHAT_GENERAL_SETTINGS_PATH + "/memory-language"
CHAT_GENERAL_CACHE_PATH = "/v1/settings/general/cache"
CHAT_PERMISSIONS_PATH = "/v1/settings/workspace-permissions"
CHAT_MEMORY_PATH = "/v1/settings/memory"
CHAT_SERVICES_PATH = "/v1/managed-services"
SKILLS_BODY_LIMIT = 1024 * 1024
LIBRARY_PATHS = {library_ui.SESSIONS, library_ui.SOURCE, "/v1/tool-library/first-use","/v1/tool-library/approval","/v1/tool-library/sdk","/v1/tool-library/packages",vault.PATH,tool_diagnostics.PATH,"/v1/tool-library/proposals",tool_optimization.PATH, "/v1/tool-library/shares", "/v1/tool-library/rules", "/v1/tool-library/retest", "/v1/tool-library", "/v1/tool-library/history", "/v1/tool-library/restore"}
CHAT_COOKIE_PATHS = {"/v1/settings/first-setup", "/v1/settings/lab", "/v1/friends", CHAT_GENERAL_SETTINGS_PATH+"/storage", *LIBRARY_PATHS, "/v1/improvements", "/v1/skills/export", BRAVE_KEY_PATH, CHAT_SKILLS_PATH, CHAT_SETTINGS_PATH, CHAT_GENERAL_SETTINGS_PATH, CHAT_GENERAL_CACHE_PATH, CHAT_GENERAL_SETTINGS_PATH + "/attachment-limit",
                     CHAT_MEMORY_PATH, MEMORY_LANGUAGE_PATH, CHAT_PERMISSIONS_PATH, CHAT_SERVICES_PATH, CHAT_SERVICES_PATH + "/workspace-template", CHAT_TOOL_APPROVAL_PATH,
                     "/v1/backend-usage", "/v1/capabilities", "/v1/models", "/v1/antigravity/models", "/v1/claude/models", "/v1/sessions"}
TTS_DEFAULT_VOICE = "ko-KR-SunHiNeural"
TTS_VOICES = {TTS_DEFAULT_VOICE, "ko-KR-InJoonNeural", "ko-KR-HyunsuMultilingualNeural"}
TTS_RATE = re.compile(r"[+-][0-9]{1,3}%")
TTS_TIMEOUT = 20.0
log = logging.getLogger(__name__)


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


ScriptID = Annotated[str, StringConstraints(pattern=r"^skill\.[0-9a-f]{64}$")]
VersionDigest = Annotated[str, StringConstraints(pattern=r"^[0-9a-f]{64}$")]


class Improvement(Strict):
    content: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    request_id: Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{8}(-[a-f0-9]{4}){3}-[a-f0-9]{12}$")]


class RunnerItem(Strict):
    path: Annotated[str,Field(min_length=1,max_length=1200)]
    token: Annotated[str,Field(pattern="^[a-f0-9]{64}$")]
    trash: Annotated[str,Field(pattern="^[a-f0-9]{32}$")] | None = None


class RunnerInput(Strict):
    item: RunnerItem
    field: Annotated[str,Field(min_length=1,max_length=120)]
    encoding: Literal["text","base64"]="text"


class ToolRun(Strict):
    runner_input: RunnerInput | None = None
    tool_id: ScriptID
    version: VersionDigest
    arguments: dict
    request_id: Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9_-]{12,80}$")]


DocumentID = Annotated[str, StringConstraints(pattern=r"^skill_[a-f0-9]{32}$")]


class DocumentPromotion(Strict):
    session_id: str = Field(min_length=1,max_length=150)
    skill_id: DocumentID
    version: VersionDigest
    state: VersionDigest
    confirm: Literal[True]
    name: str | None = Field(None,min_length=1,max_length=80)


class Promotion(Strict):
    session_id: str = Field(min_length=1, max_length=150)
    tool_id: ScriptID
    version: VersionDigest
    state: VersionDigest
    confirm: Literal[True]
    name: Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9_]{0,47}$")] | None = None


class ToolRestore(Strict):
    tool_id: ScriptID
    version: VersionDigest
    state: VersionDigest


LoadMode = Literal["inherit", "always", "on_demand", "disabled"]


class ToolRule(Strict):
    key: Literal["always", "on_demand", "disabled"] = "always"
    general: LoadMode = "inherit"
    instant: LoadMode = "inherit"
    services: dict[str, LoadMode] = Field(default_factory=dict, max_length=128)
    protected: bool = False
    links: list[Literal["general", "instant"]] = Field(default_factory=list, max_length=2)
    timeout: int = Field(default=300, ge=1, le=1800)


class ToolRuleEdit(Strict):
    revision: int = Field(ge=0)
    retries: int | None = Field(default=None, ge=0, le=5)
    edits: dict[str, ToolRule] = Field(max_length=512)


class RunnerSettings(Strict):
    runner_file_access: bool = False
    tool_runner_root: bool = False
    runner_enabled: bool = False
    runner_ram_gib: Annotated[int, Field(ge=1, le=16)] = 1
    runner_disk_gib: Annotated[int, Field(ge=1, le=2147483647)] = 8
    runner_external_network: bool = False

    @field_validator("runner_ram_gib")
    @classmethod
    def supported_ram(cls, value):
        if value not in (1, 2, 4, 8, 16):
            raise ValueError("Unsupported RAM limit")
        return value


Revision = Annotated[str, StringConstraints(pattern=r"^[a-f0-9]{64}$")]


class InstructionUpload(Strict):
    upload: Annotated[str, StringConstraints(pattern=r"^[a-f0-9-]{36}$")]
    sha256: Revision
    expected_revision: Revision


class KeySpec(RunnerSettings):
    purpose: Name
    display_name: Name | None = None
    access: Literal["codex", "antigravity", "both", "claude"] | Annotated[
        list[Literal["codex", "antigravity", "claude"]], Field(min_length=1, max_length=3)]
    shell_access: bool = False
    marui_execution: bool = False
    default_instructions: KeyInstructions | InstructionUpload | None = None

    @field_validator("purpose", "display_name", mode="before")
    @classmethod
    def printable_purpose(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None if value == "" else value
            if not value.isprintable():
                raise ValueError("Invalid key purpose")
        return value

    @property
    def codex(self):
        return self.access == "both" or "codex" in self.access

    @property
    def antigravity(self):
        return self.access == "both" or "antigravity" in self.access

    @property
    def claude(self):
        return "claude" in self.access


class MaruiRequest(Strict):
    request_id: Annotated[str, StringConstraints(pattern=r"^[0-9a-f-]{36}$")]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MARUI_TEXT_LIMIT)]


class MaruiResult(Strict):
    claim_id: Annotated[str, StringConstraints(pattern=r"^claim_[0-9a-f]{32}$")]
    ok: bool
    reply: Text


class WebPassword(Strict):
    password: Annotated[str, StringConstraints(min_length=1, max_length=PASSWORD_MAX)]


class KeyInstructionsEdit(RunnerSettings):
    display_name: Name | None = None
    shell_access: bool | None = None
    default_instructions: KeyInstructions | InstructionUpload | None
    marui_execution: bool | None = None

    @field_validator("display_name", mode="before")
    @classmethod
    def printable_display_name(cls, value):
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return None
            if not value.isprintable():
                raise ValueError("Invalid display name")
        return value


class RunnerChange(Strict):
    channel: Literal["general","instant"]
    action: Literal["mkdir","upload","inspect","read","download","edit","protect","copy","move",
                    "trash","restore","purge","zip","unzip","usage"]
    item: RunnerItem | None = None
    items: Annotated[list[RunnerItem],Field(max_length=100)] | None = None
    target: Annotated[str,Field(max_length=1200)] | None = None
    tree: Annotated[str,Field(pattern="^[a-f0-9]{64}$")] | None = None
    content: str | None = None
    protected: bool | None = None
    unlink: bool = False
    confirm: Literal["permanent"] | None = None
    session: str | None = None


class RunnerChannelEdit(Strict):
    connected: bool


class ChatSettingsEdit(Strict):
    expected_revision: Revision
    default_instructions: KeyInstructions | None


class MemoryLanguageEdit(Strict):
    memory_write_language: memory_language.Language


class AttachmentLimitEdit(Strict):
    attachment_limit_mib: int = Field(ge=1, le=500, strict=True)


class GeneralSettingsEdit(Strict):
    service_cache_enabled: bool
    service_session_cache_enabled: bool | None = None
    disabled_service_ids: Annotated[list[ServiceId], Field(max_length=100)] = Field(default_factory=list)
    default_backend: Literal["codex", "antigravity", "claude"] | None = None
    default_model: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    default_reasoning_effort: Annotated[str, StringConstraints(strip_whitespace=True, max_length=60)] | None = None


class ToolApprovalSettingsEdit(Strict):
    mode: Literal["ask", "conditional", "auto"]


class ExecutionEdit(Strict):
    tool_id: str
    stamp: str
    activation: int
    revision: str
    default: Literal["ask", "conditional", "auto"]
    mode: Literal["inherit", "ask", "conditional", "auto"]


class BraveKeyEdit(Strict):
    skill_id: str
    value: Annotated[str, StringConstraints(max_length=1024, pattern=r"^[!-~]+$")] | None


class SkillFile(Strict):
    path: Annotated[str, StringConstraints(min_length=1, max_length=180)]
    content: str
    encoding: Literal["base64"] | None = None
    sha256: VersionDigest | None = None

    @model_validator(mode="after")
    def check_encoding(self):
        skill_import.raw_file(self.model_dump(exclude_none=True), stored=True)
        return self

    @field_validator("path")
    @classmethod
    def relative_path(cls, value):
        parts = value.split("/")
        if value.casefold()==skill_import.BACKUP:
            raise ValueError("Reserved registration path")
        if value.casefold() in {"keys", "keys/brave-key.log"} or value.casefold().startswith("keys/brave-key.log/"):
            raise ValueError("Reserved credential path")
        if ("\\" in value or not value.isprintable() or parts[0].casefold() == "skill.md"
                or any(not part or part != part.strip() or part in {".", ".."} for part in parts)):
            raise ValueError("Invalid skill file path")
        return value


class KeySkill(Strict):
    tools: dict[str,dict] | None = None
    id: Annotated[str, StringConstraints(pattern=r"^(?:skill_[0-9a-f]{32}|google-sheet-bank-account|terminal)$")] | None = None
    files: Annotated[list[SkillFile], Field()] | None = None
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    content: Annotated[str, StringConstraints(min_length=1, max_length=12000)]

    @field_validator("content")
    @classmethod
    def nonblank(cls, value):
        if not value.strip():
            raise ValueError("empty_skill")
        return value

    @field_validator("name")
    @classmethod
    def printable_name(cls, value):
        if not value.isprintable():
            raise ValueError("Invalid skill name")
        return value


class KeySkillsEdit(Strict):
    install_request: str | None = Field(None,min_length=8,max_length=100)
    imported_index: int | None = Field(None,ge=0)
    restore_skill: str | None = None
    restore_revision: int | None = Field(None,ge=0)
    revision: Annotated[int, Field(ge=0)]
    skills: Annotated[list[KeySkill], Field()]

    @model_validator(mode="after")
    def validate_skills(self):
        if len({skill.name.casefold() for skill in self.skills}) != len(self.skills):
            raise ValueError("Skill names must be unique")
        return self


class ImportFile(Strict):
    path: Annotated[str, StringConstraints(min_length=1, max_length=400)]
    content: str
    encoding: Literal["base64"] | None = None
    sha256: VersionDigest | None = None


class SkillImport(Strict):
    source: Literal["zip", "folder", "inbox"]
    name: Annotated[str, StringConstraints(min_length=1, max_length=255)]
    archive: Annotated[str, StringConstraints(max_length=800000)] | None = None
    files: Annotated[list[ImportFile], Field(max_length=skill_import.MAX_FILES+1)] = Field(default_factory=list)


class InstantSettings(Strict):
    backend: Literal["codex", "antigravity", "claude"]
    model: Model
    reasoning_effort: Model | None
    context_minutes: Literal[0, 5, 10, 15, 30, 60, 180, 360, 720, 1440]
    context_limit: Literal[0, 8192, 16384, 32768, 65536, 131072]


class Create(Strict):
    backend: Literal["codex", "antigravity", "claude"] = "codex"
    name: Name | None = None
    model: Model = "codex"
    instructions: Text | None = None
    reasoning_effort: Effort | None = None
    ttl_seconds: TTL = DEFAULT_TTL


class ServiceSessionSpec(Create):
    # Internal service documents use the workspace upload and runtime budgets.
    instructions: str | None = None


class ServiceStart(Create):
    restart_session_id: Annotated[str, StringConstraints(pattern=r"^sess_[a-f0-9]{32}$")] | None = None
    legacy_session_id: Annotated[str, StringConstraints(pattern=r"^sess_[a-f0-9]{32}$")] | None = None


class SpreadsheetRefItem(Strict):
    spreadsheet_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None


class LedgerRefInput(Strict):
    spreadsheet_id: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)] | None = None
    title: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] | None = None
    spreadsheets: Annotated[list[SpreadsheetRefItem], Field(max_length=20)] | None = None

    @model_validator(mode="after")
    def require_at_least_one(self):
        if not self.spreadsheet_id and not self.spreadsheets:
            raise ValueError("spreadsheet_id or spreadsheets is required")
        return self


class McpBinding(Strict):
    id: ServiceId
    connection_ref: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None


class RunnerModes(Strict):
    runner_file_mode: Literal["ask", "conditional", "auto"] = "ask"
    runner_shell_mode: Literal["ask", "conditional", "auto"] = "ask"

    def modes_for(self, current):
        return tuple(getattr(self, field) if field in self.model_fields_set else current[field]
                     for field in ("runner_file_mode", "runner_shell_mode"))


class ServiceBindings(RunnerModes):
    ubuntu_runner: bool = False
    skill_ids: Annotated[list[Annotated[str, StringConstraints(pattern=r"^(?:skill_[0-9a-f]{32}|google-sheet-bank-account|terminal)$")]], Field()] = Field(default_factory=list)
    mcp_bindings: Annotated[list[McpBinding | ServiceId], Field(max_length=10)] = Field(default_factory=list)


class ServiceRunnerChoice(RunnerModes):
    ubuntu_runner: bool
    expected_revision: Annotated[int, Field(ge=0)] | None = None


class ManagedServiceCreate(ServiceBindings):
    backend: Literal["codex", "claude"] = "codex"
    workspace: dict[str, str] = Field(default_factory=dict)
    service_id: ServiceId = HOUSEHOLD_LEDGER_SERVICE_ID
    display_name: Name | None = None
    model: Model = "codex"
    instructions: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32000)] | None = None
    mcp_connection_ref: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None
    ledger_ref: LedgerRefInput | str | None = None
    enabled: bool = True


class ManagedServiceUpdate(ServiceBindings):
    backend: Literal["codex", "claude"] | None = None
    display_name: Name | None = None
    expected_revision: Annotated[int, Field(ge=0)] | None = None
    model: Model | None = None
    instructions: Annotated[str, StringConstraints(strip_whitespace=True, max_length=32000)] | None = None
    mcp_connection_ref: Annotated[str, StringConstraints(strip_whitespace=True, max_length=128)] | None = None
    ledger_ref: LedgerRefInput | str | None = None
    enabled: bool | None = None


class GeneralMemoryPutBody(Strict):
    content: str
    expected_revision: Revision


class DocumentPart(InstructionUpload):
    offset: Annotated[int, Field(ge=0)]
    chunk: Annotated[str, StringConstraints(min_length=1, max_length=96000)]
    final: bool


class Edit(Strict):
    name: Name | None = None
    pinned: bool = False

    @model_validator(mode="after")
    def require_change(self):
        if not self.model_fields_set:
            raise ValueError("Specify a session name or pin state")
        return self


class AgentOptions(Strict):
    model: Model | None = None
    reasoning: Model | None = None


class LinkReview(Strict):
    action: Literal["open", "renew", "cancel"]
    nonce: str | None = Field(None, max_length=128)


class ToolDecision(Strict):
    skills: list[str] | None = None
    name: str | None = None
    decision: Literal["extend_time","vault_renew","vault_auto","skill_choices","rename","replace","allow", "allow_turn", "allow_service", "deny", "tool_turn", "tool_auto", "read_turn"]


class Fork(Strict):
    name: Name | None = None


class PlanDecision(Strict):
    action: Literal["approve", "revise", "cancel"]
    revision: int = Field(ge=1)
    note: str = Field("", max_length=4000)


class Chat(Strict):
    show_intent: bool = False
    intent_parent: str | None = Field(None, min_length=1, max_length=128)
    reply_to_clarification: str | None = Field(None, max_length=128)
    auto_title: bool = False
    plan_mode: bool = False
    silent: bool = False
    invoke_ai: bool | None = None
    message: Text
    attachments: list[Attachment] = Field(default_factory=list)
    keep_original: bool = False
    stream: bool = False
    asynchronous: bool = Field(False, alias="async")
    marui_auto_route: bool | None = None


class TtsRequest(Strict):
    text: str
    voice: str = TTS_DEFAULT_VOICE
    rate: str = "+0%"


class Message(Strict):
    role: Literal["developer", "system", "user", "assistant"]
    content: Text


class StreamOptions(Strict):
    include_usage: bool = False


class Completion(Strict):
    model: Model
    messages: list[Message] = Field(min_length=1, max_length=2)
    stream: bool = False
    stream_options: StreamOptions | None = None


class ApiError(BackendError):
    def __init__(self, code, status, message=None, param=None):
        super().__init__(code, status)
        self.message = message
        self.param = param


def error_data(exc):
    return {"error": {
        "message": getattr(exc, "message", None) or exc.code.replace("_", " "),
        "type": "server_error" if exc.status >= 500 else "invalid_request_error",
        "code": exc.code, "param": getattr(exc, "param", None),
    }}


def error_reply(exc, request_id=None):
    headers = {"Retry-After": str(getattr(exc, "retry_after", 5))} if exc.status in (429, 503) else {}
    if request_id:
        headers["X-Request-ID"] = request_id
    return JSONResponse(error_data(exc), exc.status, headers=headers)


async def receive_chat_files(receive, stream, state):
    # UTF-8 JSON line followed by binary_size bytes for each file in selection order.
    header = bytearray()
    started = False
    checksum = hashlib.sha256()
    while True:
        event = await receive()
        if event["type"] == "http.disconnect":
            return None
        chunk = event.get("body", b"")
        if not started:
            line, sep, chunk = chunk.partition(b"\n")
            if len(header) + len(line) > CHAT_METADATA_LIMIT:
                raise ApiError("body_too_large", 413)
            header.extend(line)
            started = bool(sep)
        if chunk:
            if stream.tell() + len(chunk) > state["attachment_limit"]:
                raise ApiError("chat_attachment_total", 413)
            checksum.update(chunk)
            await asyncio.to_thread(stream.write, chunk)
        if not event.get("more_body"):
            if not started:
                raise ApiError("chat_file_invalid", 422)
            state["binary_digest"] = checksum.hexdigest()
            return bytes(header)


class RequestBoundary:
    def __init__(self, app, *, scheme, check_upload):
        self.check_upload = check_upload
        self.app = app
        self.scheme = scheme

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        state = scope.setdefault("state", {})
        request_id = state["request_id"] = uid("req")
        state["received"] = time.monotonic()
        headers = dict(scope["headers"])
        origin = headers.get(b"origin", b"").decode("latin-1")
        path = scope["path"]
        key_api = path.startswith("/v1/admin/")
        allowed_origins = {"https://localhost:5447", *os.getenv("ALLOWED_ORIGINS", "").split()}
        same_origin = self.scheme + "://" + headers.get(b"host", b"").decode("latin-1")
        if key_api or self.scheme == "http":
            allowed_origins = {same_origin}
        elif path.startswith("/v1/"):
            allowed_origins.add(same_origin)
        if origin and origin not in allowed_origins:
            await error_reply(ApiError("origin_forbidden", 403), request_id)(scope, receive, send)
            return
        if (scope["method"] == "POST" and re.fullmatch(r"/v1/sessions/[^/]+/chat", path)
                and headers.get(b"content-type", b"").split(b";")[0].lower() == CHAT_MEDIA_TYPE):
            # One authenticated request. Keep file bytes out of the JSON parser and model history.
            try:
                directory = await self.check_upload(Request(scope))
            except ApiError as exc:
                await error_reply(exc, request_id)(scope, receive, send)
                return
            with tempfile.TemporaryFile(dir=directory) as stream:
                try:
                    meta = await receive_chat_files(receive, stream, state)
                except ApiError as exc:
                    await error_reply(exc, request_id)(scope, receive, send)
                    return
                if meta is None:
                    return
                scope["headers"] = [(k,v) for k,v in scope["headers"] if k not in
                    (b"content-type",b"content-length")] + [(b"content-type",b"application/json"),
                                                             (b"content-length",str(len(meta)).encode())]
                state["binary_upload"] = stream
                original_receive = receive
                async def metadata():
                    nonlocal meta
                    if meta is None:
                        return await original_receive()
                    value, meta = meta, None
                    return {"type":"http.request","body":value,"more_body":False}
                await self.app(scope, metadata, send)
            return
        if scope["method"] in {"POST", "PATCH", "PUT"}:
            limit = BODY_LIMIT
            if re.fullmatch(r"/v1/sessions/[^/]+/chat", path):
                limit = ATTACHMENT_BODY_LIMIT
            elif path == CHAT_GENERAL_SETTINGS_PATH + "/runner/upload":
                limit = 23*1024**2
            elif path == CHAT_GENERAL_SETTINGS_PATH + "/runner/files":
                limit = 2*1024**2
            elif path == CHAT_SKILLS_PATH:
                limit = SKILLS_BODY_LIMIT
            body = bytearray()
            while True:
                part = await receive()
                if part["type"] == "http.disconnect":
                    return
                chunk = part.get("body", b"")
                # Authenticate before buffering more than the old chat limit.
                if limit == ATTACHMENT_BODY_LIMIT and len(body) <= 2*1024**2 < len(body) + len(chunk):
                    try:
                        await self.check_upload(Request(scope))
                    except ApiError as exc:
                        await error_reply(exc, request_id)(scope, receive, send)
                        return
                body.extend(chunk)
                if len(body) > limit:
                    await error_reply(ApiError("body_too_large", 413), request_id)(scope, receive, send)
                    return
                if not part.get("more_body"):
                    break
            original = receive

            async def replay():
                nonlocal body
                if body is not None:
                    result, body = body, None
                    return {"type": "http.request", "body": bytes(result), "more_body": False}
                return await original()

            receive = replay

        async def with_id(message):
            if message["type"] == "http.response.start":
                reply_headers = message.setdefault("headers", [])
                reply_headers.append((b"x-request-id", request_id.encode()))
                if (key_api or path in {"/keys", "/guides", "/conversions", "/marui", "/offline.html", "/manifest.webmanifest", "/manifest.json", "/sw.js"}
                        or path.startswith(("/keys/", "/guides/", "/conversions/", "/v1/browser/"))):
                    media_sources = b"img-src 'self' blob:; media-src 'self' blob:; frame-src 'self' blob: https://www.youtube-nocookie.com; " if path in {"/conversions", "/marui", "/conversions/updates", "/offline.html"} else b"img-src 'self'; "
                    reply_headers.extend([
                        (b"cache-control", b"no-store"),
                        (b"x-content-type-options", b"nosniff"),
                        (b"referrer-policy", b"no-referrer"),
                        (b"content-security-policy", b"default-src 'none'; script-src 'self'; style-src 'self'; worker-src 'self'; manifest-src 'self'; "
                         + media_sources + b"connect-src 'self'; frame-ancestors 'none'; form-action 'none'; base-uri 'none'"),
                    ])
                elif path in LIBRARY_PATHS or path == CHAT_SKILLS_PATH or (path.startswith("/v1/") and headers.get(b"x-chat-client") == b"web"):
                    reply_headers.append((b"cache-control", b"no-store"))
            await send(message)

        await self.app(scope, receive, with_id)


# A routed reply can arrive after its originating turn has finished.
LAST_MESSAGE_AT_SQL = """(
    SELECT MAX(at) FROM (
        SELECT MAX(t.completed_at) AS at
        FROM turns t WHERE t.session_id=s.session_id AND t.status='completed' AND t.superseded_by_turn_id IS NULL
        AND NOT EXISTS (SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)
        UNION ALL
        SELECT MAX(COALESCE(r.completed_at, r.created_at))
        FROM marui_requests r WHERE r.session_id=s.session_id
        UNION ALL
        SELECT MAX(r.completed_at) FROM turns t JOIN marui_requests r ON r.source_turn_id=t.turn_id
        WHERE t.session_id=s.session_id
        AND NOT EXISTS (SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)
        UNION ALL
        SELECT MAX(task.completed_at) FROM turns t JOIN service_tasks task ON task.source_turn_id=t.turn_id
        WHERE t.session_id=s.session_id
        AND NOT EXISTS (SELECT 1 FROM schedule_outbox o WHERE o.turn_id=t.turn_id)
    )
)"""


def view_session(row):
    names = ("session_id", "parent_session_id", "backend", "model", "reasoning_effort", "name", "status", "ttl_seconds")
    if row.get("managed_service_id"):
        channel_type = "managed_service"
    elif row.get("service_connection_id"):
        channel_type = "service_channel"
    else:
        channel_type = "conversation"
    return {
        **{name: row[name] for name in names},
        **({"instant": True, "context_minutes": row["context_minutes"], "context_limit": row["context_limit"]}
           if row.get("instant") else {}),
        "channel_type": channel_type,
        "connection_id": row.get("service_connection_id"),
        "registration_id": row.get("managed_service_id"),
        "service_id": row.get("service_id"),
        **{name: utc(row[name]) for name in ("created_at", "updated_at", "last_used_at", "pinned_at")},
    }


def view_turn(row, timings=None):
    return {
        "session_id": row["session_id"], "turn_id": row["turn_id"], "request_id": row["request_id"],
        "status": row["status"], "message": chat_plan.assistant_message(row["output"])
        if row["output"] is not None else None,
        "usage": json.loads(row["usage"]) if row["usage"] else None,
        **({"context_event": row["context_event"]} if row.get("context_event") else {}),
        "metrics": timings or {}, "error": row["error"],
        **({"intent_chip": json.loads(row["intent_chip"])} if row.get("intent_chip") not in (None, "{}") else {}),
        **({"intent_parent": row["intent_parent"]} if row.get("intent_parent") else {}),
        **({"intent_attempts": json.loads(row["intent_attempts"])} if row.get("intent_attempts") else {}),
        **({"topic": f"T{row['topic_no']}"} if row.get("topic_no") else {}),
        **({"backend_message": row["backend_message"]} if row.get("backend_message") else {}),
        **{name: utc(row[name]) for name in ("created_at", "started_at", "completed_at")},
    }


def openai_usage(usage):
    return {
        "prompt_tokens": usage["input_tokens"], "completion_tokens": usage["output_tokens"],
        "total_tokens": usage["total_tokens"],
    } if usage and usage.get("total_tokens") is not None else None


def chat_assets(chat, keys):
    """Give open clients a stable update signal whenever shipped chat assets change."""
    assets = [chat / "index.html", *sorted(chat.glob("*.js")), *sorted(chat.glob("*.css")),
              chat / "vendor" / "markdown-it.js", keys / "actions.js", keys / "style.css"]
    revision = hashlib.sha256()
    for asset in assets:
        revision.update(asset.name.encode() + b"\0" + hashlib.sha256(asset.read_bytes()).digest())
    build = revision.hexdigest()[:20]
    page = (chat / "index.html").read_bytes().replace(b"__CHAT_BUILD__", build.encode(), 1)
    # Existing WebViews already call registration.update() when returning to foreground.
    worker = (chat / "sw.js").read_bytes() + f"\n// chat-release {build}\n".encode()
    return build, page, worker


def create_app(store=None, backend=None, antigravity=None, sheets_mcp=None):
    secure = os.getenv("GATEWAY_DIRECT_HTTP") != "1"
    scheme = "https" if secure else "http"
    admin_cookie = COOKIE if secure else "llm-admin-http"
    chat_cookie = CHAT_COOKIE if secure else "llm-chat-http"
    db = store or Store()
    codex = backend or Codex()
    antigravity = antigravity or Antigravity()
    service = Gateway(db, codex, antigravity, sheets_mcp=sheets_mcp)
    web_login = WebLogin(db)
    rates = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(_):
        await db.open()
        db.tool_runtime = tool_runtime.Runtime(db, os.getenv("KEY_RUNNER_CONTROL_SOCKET"))
        db.tool_runtime.gateway = service
        db.diagnostic_tasks={}
        async with db.tx():
            await result_inbox.migrate(db)
            await db.run("UPDATE tool_diagnostics SET status='unchecked',reason='interrupted' WHERE status='running'")
        await db.tool_runtime.start()
        await service.start()
        comparison = asyncio.create_task(tool_library.index_existing(db))
        maintenance = asyncio.create_task(storage_management.automatic(db))
        timer = asyncio.create_task(schedules.worker(service))
        db.optimize_wake=asyncio.Event()
        optimizer=asyncio.create_task(tool_optimization.worker(service))
        from . import key_runner
        runner_socket = os.getenv("KEY_RUNNER_CONTROL_SOCKET")
        controller_sync = asyncio.create_task(key_runner.reconcile(db, runner_socket)) if runner_socket else None
        try:
            yield
        finally:
            if controller_sync is not None:
                controller_sync.cancel()
                await asyncio.gather(controller_sync, return_exceptions=True)
            maintenance.cancel()
            await asyncio.gather(maintenance,return_exceptions=True)
            optimizer.cancel()
            await asyncio.gather(optimizer,return_exceptions=True)
            timer.cancel()
            await asyncio.gather(timer, return_exceptions=True)
            comparison.cancel()
            await asyncio.gather(comparison, return_exceptions=True)
            await service.stop()
            pending=list(db.diagnostic_tasks.values())
            for task in pending:
                task.cancel()
            await asyncio.gather(*pending,return_exceptions=True)
            await db.tool_runtime.close()
            await db.close()

    app = FastAPI(
        title="Codex LLM Gateway", version=VERSION, lifespan=lifespan,
        docs_url=None, redoc_url=None, openapi_url=None,
    )
    async def check_upload(request):
        if "authorization" in request.headers:
            client = await bearer_client(await Bearer(request))
        else:
            client = await browser_client(request, "chat")
        if request.headers.get("content-type","").split(";")[0].lower()==CHAT_MEDIA_TYPE.decode():
            async with db.lock:
                target = await session_row(client["owner_id"],request.url.path.split("/")[3])
                request.state.attachment_limit = (await chat_uploads.limit_mib(db, client["owner_id"])) << 20
                if target["managed_service_id"] or target["service_connection_id"] or request.headers.get("x-marui-claim"):
                    raise ApiError("service_channel_execution_only",403)
                if target["status"] not in ("active","idle"):
                    raise ApiError("session_requires_resume",409)
        return db.path

    app.add_middleware(RequestBoundary, scheme=scheme, check_upload=check_upload)
    app.state.gateway = service

    @app.exception_handler(BackendError)
    async def backend_error(_, exc):
        return error_reply(exc)

    @app.exception_handler(RequestValidationError)
    async def invalid(_, exc):
        issue = exc.errors()[0]
        param = ".".join(map(str, issue["loc"]))
        if "chat/completions" in _.url.path and (
            issue["type"] == "extra_forbidden" or (param.startswith("body.messages") and issue["type"] != "missing")
        ):
            return error_reply(ApiError("unsupported_parameter", 501, param=param))
        return error_reply(ApiError("validation_error", 422, param=param))

    @app.exception_handler(Exception)
    async def unexpected(request, _):
        log.error("Unhandled request error %s", request.state.request_id)
        return error_reply(ApiError("internal_error", 500), request.state.request_id)

    async def bearer_client(credentials):
        if credentials is None or len(credentials.credentials) > 256:
            raise ApiError("invalid_api_key", 401)
        candidate = digest(credentials.credentials)
        async with db.lock:
            clients = await db.all("""
                SELECT owner_id, role, token_hash, codex_access, antigravity_access, claude_access, shell_access,
                       service_development_access, marui_execution, ledger_execution
                FROM clients WHERE enabled=1
            """)
        match = None
        for client in clients:
            if hmac.compare_digest(candidate, client["token_hash"]):
                match = client
        if not match:
            raise ApiError("invalid_api_key", 401)
        return match

    # Keep browser refresh traffic bounded per owner, independent of message submission.
    browser_buckets = {
        "messages": "automation_updates", "seen": "automation_updates",
        "sessions": "conversation_reads", "get_session": "conversation_reads",
        "history": "conversation_reads", "get_agent_options": "conversation_reads",
        "turn": "turn_status", "replay_events": "turn_status",
        "follow_work": "turn_status", "get_marui_request": "turn_status",
        "turn_image": "conversation_media", "download_artifact": "conversation_media",
        "preview_controls": "conversation_media", "card_state": "conversation_media",
        "session_jobs": "job_status", "live_frame": "stream_frames",
        "list_runner_files": "runner_files", "change_runner_file": "runner_files",
        "runner_download": "runner_files", "decide_tool": "approval_decision",
    }

    def charge_client(match, bucket="general"):
        now = time.monotonic()
        requests = rates[match["owner_id"], bucket]
        while requests and requests[0] <= now - 60:
            requests.popleft()
        limit = max(RATE_LIMIT, 4200) if bucket == "stream_frames" else RATE_LIMIT
        if len(requests) >= limit:
            exc = ApiError("rate_limit", 429)
            exc.retry_after = max(1, math.ceil(requests[0] + 60 - now)) if requests else 60
            raise exc
        requests.append(now)
        return match

    async def principal(request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(Bearer)]):
        route = request.scope["route"].name
        sid = request.path_params.get("session_id")
        if sid and "/artifacts/" not in request.url.path and "/images/" not in request.url.path:
            async with db.lock:
                private = await db.one("SELECT purpose FROM automation_spaces WHERE session_id=?",(sid,))
            if private and not (private["purpose"]=="execution" and ("/schedules" in request.url.path
                    or route=="tools_for_schedule")):
                raise ApiError("session_not_found",404)
        if "authorization" in request.headers:
            match = await bearer_client(credentials)
        else:
            match = await browser_client(request, route)
        if request.url.path.startswith("/v1/sessions"):
            async with db.lock:
                device = await mobile_data.device_proof(db, request)
                match["mobile_device"] = device
                if route != "mobile":
                    await mobile_data.require_access(db, sid or request.path_params.get("sid") or request.query_params.get("sid"), device, ApiError)
                if request.url.path.startswith("/v1/sessions/instant"):
                    private = await db.one("""SELECT 1 FROM sessions s JOIN mobile_sessions m USING(session_id)
                        WHERE s.owner_id=? AND s.instant=1 AND m.device<>?""",(match["owner_id"],device))
                    if private:
                        raise ApiError("session_not_found",404)
        if "authorization" in request.headers:
            return charge_client(match, "approval_decision" if route == "decide_tool" else "general")
        if request.method == "GET" and request.url.path.startswith("/v1/services/tasks/"):
            return match
        return charge_client(match, browser_buckets.get(route, "general"))

    async def browser_client(request, route):
        path = request.url.path
        token = request.cookies.get(chat_cookie, "")
        artifact_download = request.method == "GET" and route == "download_artifact"
        if not (len(token) == 43 and (request.headers.get("x-chat-client") == "web" or artifact_download)
                and (path in CHAT_COOKIE_PATHS or path.startswith((CHAT_GENERAL_SETTINGS_PATH + "/runner/", CHAT_MEMORY_PATH + "/", "/v1/sessions/", "/v1/services/tasks/", "/v1/friends/")))):
            raise ApiError("invalid_api_key", 401)
        if request.method not in {"GET", "HEAD"}:
            require_browser_origin(request)
        async with db.lock:
            match = await db.one("""
                SELECT l.session_hash AS login, c.owner_id, c.role, c.codex_access, c.antigravity_access, c.claude_access, c.shell_access,
                       c.service_development_access, c.marui_execution, c.ledger_execution
                FROM chat_logins l JOIN clients c ON c.owner_id=l.owner_id
                WHERE l.session_hash=? AND l.expires_at>? AND c.enabled=1 AND c.token_hash=l.key_hash
            """, (digest(token), time.time()))
        if not match:
            raise ApiError("invalid_api_key", 401)
        return match

    Owner = Depends(principal)

    def require_browser_origin(request):
        if request.headers.get("origin") != scheme + "://" + request.headers.get("host", ""):
            raise ApiError("origin_forbidden", 403)

    async def console_admin(
        request: Request, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(Bearer)],
    ):
        if "authorization" in request.headers:
            if charge_client(await bearer_client(credentials))["role"] != "operator":
                raise ApiError("operator_required", 403)
            return
        if request.method not in {"GET", "HEAD"}:
            require_browser_origin(request)
        await web_login.authorize(request.cookies.get(admin_cookie))

    ConsoleAdmin = Depends(console_admin)
    storage_management.routes(app,service,Owner,ConsoleAdmin,ApiError)

    def require_backend(who, backend):
        if backend == "claude":
            if not who["claude_access"]:
                raise ApiError("claude_access_required", 403)
        elif backend == "antigravity":
            antigravity.require_owner(who["owner_id"], who["antigravity_access"])
        elif not who["codex_access"]:
            raise ApiError("codex_access_required", 403)

    def key_summary(row, managed_services=()):
        backends = ["codex"] if row["codex_access"] else []
        if row["antigravity_access"] or row["owner_id"] == antigravity.owner:
            backends.append("antigravity")
        if row["claude_access"]:
            backends.append("claude")
        return {
            "owner_id": row["owner_id"], "purpose": row["purpose"], "display_name": row.get("display_name"), "role": row["role"],
            "enabled": bool(row["enabled"]), "created_at": utc(row["created_at"]), "backends": backends,
            "shell_access": can_approve_service_terminal(row),
            "runner_file_access": row["role"]=="operator" or bool(row["runner_file_access"]),
            "tool_runner_root": bool(row["tool_runner_root"]),
            "runner_enabled": bool(row["runner_enabled"]),
            "runner_ram_gib": row["runner_ram_gib"],
            "runner_status": key_runner.status(db, row["owner_id"], row["runner_ram_gib"]) if row["runner_enabled"] else "disabled",
            "runner_disk_gib": row["runner_disk_gib"],
            "runner_external_network": bool(row["runner_external_network"]),
            "marui_execution": bool(row["marui_execution"]),
            "ledger_execution": bool(row["ledger_execution"]),
            "can_copy": bool(row["enabled"] and row["can_copy"]),
            "default_instructions": db.general_context.instructions(row["owner_id"]) or None,
            "instruction_revision": digest(db.general_context.instructions(row["owner_id"]) or ""),
            "protected": row["role"] == "operator" or row["owner_id"] == antigravity.owner,
            "managed_services": list(managed_services),
        }

    async def save_runner_settings(owner_id, body):
        fields = body.model_fields_set
        if "tool_runner_root" in fields:
            await db.run("UPDATE clients SET tool_runner_root=? WHERE owner_id=?", (int(body.tool_runner_root), owner_id))
        if "runner_file_access" in fields:
            await db.run("UPDATE clients SET runner_file_access=? WHERE owner_id=?", (int(body.runner_file_access),owner_id))
            if not body.runner_file_access:
                await db.run("DELETE FROM runner_downloads WHERE owner_id=?", (owner_id,))
        capacity = getattr(db, "runner_capacity", None)
        if "runner_ram_gib" in fields and capacity is not None and body.runner_ram_gib * 2**30 > capacity:
            raise ApiError("runner_ram_exceeds_host", 422)
        if "runner_enabled" in fields and not body.runner_enabled:
            await db.run("DELETE FROM runner_downloads WHERE owner_id=?",(owner_id,))
        if {"runner_enabled", "runner_ram_gib", "runner_disk_gib", "runner_external_network"} & fields:
            await db.run("""
                UPDATE clients SET runner_enabled=COALESCE(?,runner_enabled), runner_disk_gib=COALESCE(?,runner_disk_gib),
                    runner_ram_gib=COALESCE(?,runner_ram_gib), runner_external_network=COALESCE(?,runner_external_network) WHERE owner_id=?
            """, (int(body.runner_enabled) if "runner_enabled" in fields else None,
                  body.runner_disk_gib if "runner_disk_gib" in fields else None,
                  body.runner_ram_gib if "runner_ram_gib" in fields else None,
                  int(body.runner_external_network) if "runner_external_network" in fields else None, owner_id))

    def service_access(client, row):
        return bool(client[row["backend"] + "_access"])

    async def owner_managed_services(owner_id, client):
        rows = await db.all("""
            SELECT m.*, s.status AS session_status, p.display_name, p.skill_ids, p.mcp_bindings, p.revision
            FROM managed_services m LEFT JOIN sessions s ON s.session_id=m.session_id
            LEFT JOIN managed_service_profiles p USING (registration_id)
            WHERE m.owner_id=? ORDER BY m.created_at, m.registration_id
        """, (owner_id,))
        return [service_view(r, codex_access=service_access(client, r), session_status=r.get("session_status")) for r in rows]

    async def key_row(owner_id):
        row = await db.one("""
            SELECT owner_id, purpose, display_name, role, enabled, created_at, codex_access, antigravity_access, claude_access, shell_access, runner_file_access, tool_runner_root, runner_enabled, runner_ram_gib, runner_disk_gib, runner_external_network,
                   service_development_access, marui_execution, ledger_execution, token_ciphertext IS NOT NULL AS can_copy
            FROM clients WHERE owner_id=?
        """, (owner_id,))
        if row is None:
            raise ApiError("key_not_found", 404)
        services_list = await owner_managed_services(owner_id, row)
        return key_summary(row, services_list)

    @app.api_route("/", methods=["GET", "HEAD"], include_in_schema=False)
    async def home():
        return RedirectResponse("/marui", headers={"Cache-Control": "no-store"})

    @app.api_route("/guides", methods=["GET", "HEAD"], include_in_schema=False)
    async def home_page():
        return FileResponse(HOME_WEB / "index.html", media_type="text/html")

    @app.api_route("/favicon.ico", methods=["GET", "HEAD"], include_in_schema=False)
    async def favicon():
        return FileResponse(HOME_WEB / "favicon.ico", media_type="image/x-icon")

    @app.api_route("/apple-touch-icon.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def touch_icon():
        return FileResponse(HOME_WEB / "apple-touch-icon.png", media_type="image/png")

    @app.get("/guides/style.css", include_in_schema=False)
    async def home_styles():
        return FileResponse(HOME_WEB / "style.css", media_type="text/css")

    @app.get("/guides/app.js", include_in_schema=False)
    async def home_script():
        return FileResponse(HOME_WEB / "app.js", media_type="application/javascript")

    chat_build, chat_html, worker_js = chat_assets(CHAT_WEB, KEY_WEB)

    @app.api_route("/conversions", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/marui", methods=["GET", "HEAD"], include_in_schema=False)
    async def chat_page():
        return Response(chat_html, media_type="text/html", headers={"X-Marui-Chat-Build": chat_build})

    @app.api_route("/marui/", methods=["GET", "HEAD"], include_in_schema=False)
    async def marui_slash():
        return RedirectResponse("/marui", headers={"Cache-Control": "no-store"})

    @app.api_route("/conversions/cat-icon.svg", methods=["GET", "HEAD"], include_in_schema=False)
    async def chat_cat_icon():
        return FileResponse(CHAT_WEB / "cat-icon.svg", media_type="image/svg+xml")

    @app.api_route("/conversions/marui-logo.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def chat_marui_logo():
        return FileResponse(CHAT_WEB / "marui-logo.png", media_type="image/png")

    @app.api_route("/conversions/cat-touch-icon.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def chat_cat_touch_icon():
        return FileResponse(CHAT_WEB / "cat-touch-icon.png", media_type="image/png")

    @app.api_route("/conversions/icon-192.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_icon_192():
        return FileResponse(CHAT_WEB / "icon-192.png", media_type="image/png")

    @app.api_route("/conversions/icon-512.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_icon_512():
        return FileResponse(CHAT_WEB / "icon-512.png", media_type="image/png")

    @app.api_route("/conversions/icon-maskable-512.png", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_icon_maskable_512():
        return FileResponse(CHAT_WEB / "icon-maskable-512.png", media_type="image/png")

    @app.api_route("/manifest.webmanifest", methods=["GET", "HEAD"], include_in_schema=False)
    @app.api_route("/manifest.json", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_manifest():
        return FileResponse(CHAT_WEB / "manifest.webmanifest", media_type="application/manifest+json")

    @app.api_route("/sw.js", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_service_worker():
        return Response(
            worker_js,
            media_type="application/javascript",
            headers={"Service-Worker-Allowed": "/"},
        )

    @app.api_route("/offline.html", methods=["GET", "HEAD"], include_in_schema=False)
    async def pwa_offline_page():
        return FileResponse(CHAT_WEB / "offline.html", media_type="text/html")

    @app.get("/conversions/pwa.js", include_in_schema=False)
    async def chat_pwa_script():
        return FileResponse(CHAT_WEB / "pwa.js", media_type="application/javascript")

    @app.get("/conversions/style.css", include_in_schema=False)
    async def chat_styles():
        return FileResponse(CHAT_WEB / "style.css", media_type="text/css")

    @app.get("/conversions/intent.js", include_in_schema=False)
    async def intent_script():
        return FileResponse(CHAT_WEB / "intent.js", media_type="application/javascript")

    @app.get("/conversions/app.js", include_in_schema=False)
    async def chat_script():
        return FileResponse(CHAT_WEB / "app.js", media_type="application/javascript")

    @app.get("/conversions/calendar.js", include_in_schema=False)
    async def calendar_script():
        return FileResponse(CHAT_WEB / "calendar.js", media_type="application/javascript")

    @app.get("/conversions/schedules.js", include_in_schema=False)
    async def schedule_script():
        return FileResponse(CHAT_WEB / "schedules.js", media_type="application/javascript")

    @app.get("/conversions/themes.css", include_in_schema=False)
    async def chat_themes_css():
        return FileResponse(CHAT_WEB / "themes.css", media_type="text/css")

    @app.get("/conversions/themes.json", include_in_schema=False)
    async def chat_themes_json():
        return FileResponse(CHAT_WEB / "themes.json", media_type="application/json")

    @app.get("/conversions/theme.js", include_in_schema=False)
    async def chat_theme_script():
        return FileResponse(CHAT_WEB / "theme.js", media_type="application/javascript")

    @app.get("/conversions/runner.js", include_in_schema=False)
    async def chat_runner_script():
        return FileResponse(CHAT_WEB / "runner.js", media_type="application/javascript")

    @app.get("/conversions/skills.js", include_in_schema=False)
    async def chat_skills_script():
        return FileResponse(CHAT_WEB / "skills.js", media_type="application/javascript")

    async def has_valid_chat_cookie(request: Request) -> bool:
        token = request.cookies.get(chat_cookie, "")
        if len(token) != 43:
            return False
        async with db.lock:
            row = await db.one("""
                SELECT 1 FROM chat_logins l JOIN clients c USING (owner_id)
                WHERE l.session_hash=? AND l.expires_at>? AND c.enabled=1 AND c.token_hash=l.key_hash
            """, (digest(token), time.time()))
        return row is not None

    @app.get("/conversions/markdown-it.js", include_in_schema=False)
    async def chat_markdown():
        return FileResponse(CHAT_WEB / "vendor" / "markdown-it.js", media_type="application/javascript")

    @app.get("/conversions/updates.js", include_in_schema=False)
    async def chat_updates_script():
        return FileResponse(CHAT_WEB / "updates.js", media_type="application/javascript")

    @app.get("/conversions/friends.js", include_in_schema=False)
    async def chat_friends_script():
        return FileResponse(CHAT_WEB / "friends.js", media_type="application/javascript")

    @app.api_route("/conversions/updates", methods=["GET", "HEAD"], include_in_schema=False)
    async def chat_updates_page(request: Request):
        if not await has_valid_chat_cookie(request):
            return RedirectResponse("/conversions", status_code=302, headers={"Cache-Control": "no-store"})
        return FileResponse(CHAT_WEB / "updates.html", media_type="text/html")

    @app.get("/conversions/update.md", include_in_schema=False)
    async def chat_update_notes(request: Request, credentials: HTTPAuthorizationCredentials | None = Depends(Bearer)):
        authorized = False
        if credentials is not None:
            try:
                await bearer_client(credentials)
                authorized = True
            except ApiError:
                authorized = False
        if not authorized and await has_valid_chat_cookie(request):
            authorized = True
        if not authorized:
            raise ApiError("invalid_api_key", 401)
        if not UPDATE_NOTES.is_file():
            raise ApiError("update_notes_not_found", 404)
        return PlainTextResponse(
            UPDATE_NOTES.read_text(encoding="utf-8"),
            media_type="text/markdown; charset=utf-8",
        )

    @app.post("/v1/browser/login", include_in_schema=False)
    async def chat_login(request: Request, who=Owner):
        require_browser_origin(request)
        token = secrets.token_urlsafe(32)
        previous = request.cookies.get(chat_cookie, "")
        now = time.time()
        async with db.tx():
            await db.run("DELETE FROM chat_logins WHERE expires_at<=?", (now,))
            if len(previous) == 43:
                await db.run("DELETE FROM chat_logins WHERE session_hash=?", (digest(previous),))
            await db.run("""
                INSERT INTO chat_logins (session_hash, owner_id, key_hash, expires_at) VALUES (?,?,?,?)
            """, (digest(token), who["owner_id"], who["token_hash"], now + CHAT_LOGIN_SECONDS))
        response = JSONResponse({"status": "signed_in"})
        response.set_cookie(chat_cookie, token, secure=secure, httponly=True, samesite="strict",
                            max_age=CHAT_LOGIN_SECONDS)
        return response

    @app.post("/v1/browser/logout", include_in_schema=False)
    async def chat_logout(request: Request):
        require_browser_origin(request)
        token = request.cookies.get(chat_cookie, "")
        if len(token) == 43:
            async with db.tx():
                await db.run("DELETE FROM chat_logins WHERE session_hash=?", (digest(token),))
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(chat_cookie, secure=secure, httponly=True, samesite="strict")
        return response

    @app.get("/keys", include_in_schema=False)
    async def key_page():
        return FileResponse(KEY_WEB / "index.html", media_type="text/html")

    @app.get("/keys/style.css", include_in_schema=False)
    async def key_styles():
        return FileResponse(KEY_WEB / "style.css", media_type="text/css")

    @app.get("/keys/actions.js", include_in_schema=False)
    async def shared_actions():
        return FileResponse(KEY_WEB / "actions.js", media_type="application/javascript")

    @app.get("/keys/app.js", include_in_schema=False)
    async def key_script():
        return FileResponse(KEY_WEB / "app.js", media_type="application/javascript")

    @app.post("/v1/admin/login", include_in_schema=False)
    async def admin_login(request: Request, body: WebPassword):
        require_browser_origin(request)
        token = await web_login.login(body.password, request.cookies.get(admin_cookie))
        response = JSONResponse({"status": "signed_in"})
        response.set_cookie(admin_cookie, token, secure=secure, httponly=True, samesite="strict", max_age=SESSION_SECONDS)
        return response

    @app.post("/v1/admin/logout", include_in_schema=False)
    async def admin_logout(request: Request):
        require_browser_origin(request)
        web_login.logout(request.cookies.get(admin_cookie))
        response = JSONResponse({"status": "signed_out"})
        response.delete_cookie(admin_cookie, secure=secure, httponly=True, samesite="strict")
        return response

    @app.get("/v1/admin/keys")
    async def list_keys(_=ConsoleAdmin):
        async with db.lock:
            rows = await db.all("""
                SELECT owner_id, purpose, display_name, role, enabled, created_at, codex_access, antigravity_access, claude_access, shell_access, runner_file_access, tool_runner_root, runner_enabled, runner_ram_gib, runner_disk_gib, runner_external_network,
                       service_development_access, marui_execution, ledger_execution, token_ciphertext IS NOT NULL AS can_copy
                FROM clients WHERE enabled=1 ORDER BY created_at DESC, owner_id
            """)
            svc_rows = await db.all("""
                SELECT m.*, s.status AS session_status, p.display_name
                FROM managed_services m LEFT JOIN sessions s ON s.session_id=m.session_id
                LEFT JOIN managed_service_profiles p USING(registration_id)
                ORDER BY m.created_at, m.registration_id
            """)
        by_owner = defaultdict(list)
        clients_by_owner = {row["owner_id"]: row for row in rows}
        for svc in svc_rows:
            if svc["owner_id"] in clients_by_owner:
                by_owner[svc["owner_id"]].append(
                    service_view(svc, codex_access=service_access(clients_by_owner[svc["owner_id"]], svc), session_status=svc.get("session_status"))
                )
        return {"data": [key_summary(row, by_owner.get(row["owner_id"], ())) for row in rows]}

    async def set_marui_execution(owner_id, enabled):
        await db.run("UPDATE clients SET marui_execution=? WHERE owner_id=?", (enabled, owner_id))
        if enabled:
            return
        await db.run("""
            UPDATE marui_requests SET status='failed', completed_at=?, reply=?
            WHERE status='queued' AND session_id IN (SELECT session_id FROM sessions WHERE owner_id=?)
        """, (time.time(), "외부 기기에서의 실행 권한이 해제됐습니다.", owner_id))

    async def update_legacy_marui_execution(owner_id, row, enabled):
        if enabled is None or enabled == row["marui_execution"]:
            return
        await set_marui_execution(owner_id, enabled)

    def admin_upload_path(ref):
        return db.path / "instruction-uploads" / digest(ref.upload + ref.sha256 + ref.expected_revision)

    @app.put("/v1/admin/instruction-uploads")
    async def upload_key_instructions(body: DocumentPart, _=ConsoleAdmin):
        async with db.lock:
            path = admin_upload_path(body)
            path.parent.mkdir(mode=0o700, exist_ok=True)
            if not body.offset:
                for old in path.parent.iterdir():
                    if old.is_file() and old.stat().st_mtime < time.time() - 3600:
                        old.unlink()
            try:
                return db.general_context.write_part(path, body)
            except ServiceMemoryError as exc:
                raise ApiError(exc.code, exc.status, exc.message) from exc

    def resolve_instructions(value, owner=None):
        if not isinstance(value, InstructionUpload):
            return value
        path = admin_upload_path(value)
        if not path.is_file() or path.is_symlink():
            raise ApiError("upload_not_found", 409)
        if value.expected_revision != digest((db.general_context.instructions(owner) or "") if owner else ""):
            raise ApiError("memory_version_conflict", 409)
        try:
            text = db.general_context.finish_upload(path, value.sha256)
        except ServiceMemoryError as exc:
            raise ApiError(exc.code, exc.status, exc.message) from exc
        if "\x00" in text:
            raise ApiError("invalid_document_content", 422)
        return text

    @app.post("/v1/admin/keys", status_code=201)
    async def create_key(request: Request, body: KeySpec, _=ConsoleAdmin):
        async with db.tx():
            owner_id, token = await issue(db, body.purpose, display_name=body.display_name, codex=body.codex, antigravity=body.antigravity, claude=body.claude,
                                          shell=body.shell_access,
                                          default_instructions=resolve_instructions(body.default_instructions),
                                          marui_execution=body.marui_execution)
            await save_runner_settings(owner_id, body)
            created = await key_row(owner_id)
        if "authorization" in request.headers:
            created["token"] = token
        return created

    @app.post("/v1/admin/keys/{owner_id}/runner/restart", status_code=202)
    async def restart_key_runner(owner_id: str, _=ConsoleAdmin):
        if not os.getenv("KEY_RUNNER_CONTROL_SOCKET"):
            raise ApiError("runner_controller_unavailable", 503)
        async with db.tx():
            updated = await db.run("""UPDATE clients SET runner_restart_generation=runner_restart_generation+1
                WHERE owner_id=? AND enabled=1 AND runner_enabled=1""", (owner_id,))
            if not updated:
                raise ApiError("runner_disabled", 409)
        return {"requested": True}

    @app.post("/v1/admin/keys/{owner_id}/copy")
    async def key_copy(request: Request, owner_id: str):
        require_browser_origin(request)
        if "authorization" in request.headers:
            raise ApiError("web_login_required", 401)
        await web_login.authorize(request.cookies.get(admin_cookie))
        async with db.lock:
            row = await db.one("""
                SELECT token_hash, token_ciphertext FROM clients WHERE owner_id=? AND enabled=1
            """, (owner_id,))
            if not row or row["token_ciphertext"] is None:
                raise ApiError("key_original_unavailable", 404)
            try:
                token = copy_token(db, row)
            except (InvalidToken, ValueError):
                raise ApiError("key_copy_unavailable", 503) from None
        return {"token": token}

    @app.patch("/v1/admin/keys/{owner_id}")
    async def edit_key(owner_id: str, body: KeySpec, _=ConsoleAdmin):
        async with db.tx():
            row = await key_row(owner_id)
            if row["protected"] or not row["enabled"]:
                raise ApiError("key_edit_forbidden", 409)
            await save_runner_settings(owner_id, body)
            shell = int(body.shell_access) if "shell_access" in body.model_fields_set else None
            update_name = "display_name" in body.model_fields_set
            await db.run("""
                UPDATE clients SET purpose=?, display_name=CASE WHEN ? THEN ? ELSE display_name END,
                       codex_access=?, antigravity_access=?, claude_access=?, shell_access=COALESCE(?,shell_access)
                WHERE owner_id=?
            """, (body.purpose, int(update_name), body.display_name, int(body.codex), int(body.antigravity), int(body.claude), shell, owner_id))
            if not body.codex:
                service.classifiers.discard_owner(owner_id)
            await update_legacy_marui_execution(
                owner_id, row, body.marui_execution if "marui_execution" in body.model_fields_set else None,
            )
            if "default_instructions" in body.model_fields_set:
                db.general_context.write_instructions(owner_id, resolve_instructions(body.default_instructions, owner_id) or "")
            return await key_row(owner_id)

    @app.patch("/v1/admin/keys/{owner_id}/instructions")
    async def edit_key_instructions(owner_id: str, body: KeyInstructionsEdit, _=ConsoleAdmin):
        async with db.tx():
            row = await key_row(owner_id)
            if not row["enabled"]:
                raise ApiError("key_edit_forbidden", 409)
            await save_runner_settings(owner_id, body)
            if "display_name" in body.model_fields_set:
                await db.run("UPDATE clients SET display_name=? WHERE owner_id=?", (body.display_name, owner_id))
            if row["role"] != "operator" and body.shell_access is not None:
                await db.run("UPDATE clients SET shell_access=? WHERE owner_id=?", (int(body.shell_access),owner_id))
            await update_legacy_marui_execution(owner_id, row, body.marui_execution)
            db.general_context.write_instructions(owner_id, resolve_instructions(body.default_instructions, owner_id) or "")
            return await key_row(owner_id)

    async def key_skills(owner_id):
        row = await db.one("SELECT enabled FROM clients WHERE owner_id=?", (owner_id,))
        if row is None:
            raise ApiError("key_not_found", 404)
        if not row["enabled"]:
            raise ApiError("key_edit_forbidden", 409)
        return await packages.load(db, owner_id)

    def skill_files(entry, previous):
        files = [file.model_dump(exclude_none=True) for file in entry.files] if entry.files is not None else previous
        paths = {file["path"].casefold() for file in files}
        if len(paths) != len(files) or any(
            path.rsplit("/", depth)[0] in paths
            for path in paths for depth in range(1, path.count("/") + 1)
        ):
            raise ApiError("conflicting_skill_paths", 422)
        return files

    def validate_skill_scripts(item):
        if item.get("tools") or any((file["path"].startswith("scripts/") and file["path"].endswith(".py"))
               for file in item["files"]):
            try:
                script_tools([item])
                for file in item["files"]:
                    if file["path"].startswith("scripts/") and file["path"].endswith(".py"):
                        compile(file["content"], file["path"], "exec")
            except (SheetsMcpError, SyntaxError, ValueError, RecursionError, OverflowError) as exc:
                if isinstance(exc, SheetsMcpError) and exc.code in {"unsupported_tool_schema","invalid_tool_dependencies"}:
                    raise ApiError(exc.code, 422)
                raise ApiError("invalid_service_skill_files", 422)

    async def persist_skills(owner_id, current, skills, reason, origins=None):
        files = [file for skill in skills for file in skill["files"]]
        if sum(len(file["content"]) for file in files if file.get("encoding")) > 800000:
            raise ApiError("skill_files_limit", 422)
        for item in skills:
            validate_skill_scripts(item)
        if skills == current["skills"] and not origins:
            return current
        revision = current["revision"] + 1
        await tool_history.record(db, owner_id, current["revision"], current["skills"], "baseline")
        await tool_testing.pending(db,owner_id,current["skills"],skills)
        await packages.save(db, owner_id, revision, skills, reason=reason, origins=origins)
        await tool_history.record(db, owner_id, revision, skills, reason)
        return await key_skills(owner_id)

    def validate_skill_shape(skill):
        entry=KeySkill.model_validate(skill)
        skill["files"]=skill_files(entry,[])
        skill["name"]=entry.name

    db.validate_skill_shape=validate_skill_shape

    async def save_managed_skills(owner, catalog, skills, reason, origins=None):
        body = KeySkillsEdit.model_validate(dict(revision=catalog["revision"], skills=skills))
        for entry, skill in zip(body.skills, skills):
            skill["files"] = skill_files(entry, [])
            skill["name"] = entry.name
        return await persist_skills(owner, catalog, skills, reason, origins)

    db.save_managed_skills = save_managed_skills

    async def update_key_skills(owner_id, body):
        async with db.tx():
            current = await key_skills(owner_id)
            if body.install_request is not None:
                if body.imported_index is None:
                    raise ApiError("invalid_skill_id",422)
                signature=tool_history.fingerprint(body.model_dump())
                receipt=await db.one("SELECT signature FROM package_receipts WHERE owner_id=? AND request=?",
                                     (owner_id,body.install_request))
                if receipt:
                    if receipt["signature"]!=signature:
                        raise ApiError("key_skills_changed",409)
                    return current
                await db.run("INSERT INTO package_receipts VALUES(?,?,?)",(owner_id,body.install_request,signature))
            if body.revision != current["revision"]:
                raise ApiError("key_skills_changed", 409)
            by_id = {skill["id"]: skill for skill in current["skills"]}
            by_name = {skill["name"].casefold(): skill for skill in current["skills"]}
            skills = []
            if body.restore_skill is not None or body.restore_revision is not None:
                sid=body.restore_skill
                if sid not in by_id or body.skills or body.imported_index is not None:
                    raise ApiError("invalid_skill_id",422)
                old=await skill_history.previous(db,owner_id,sid,body.restore_revision)
                if not old:
                    raise ApiError("skill_version_missing",404)
                restored=[old if s["id"]==sid else s for s in current["skills"]]
                if len({s["name"].casefold() for s in restored})!=len(restored):
                    raise ApiError("duplicate_skill_tool",409)
                return await save_managed_skills(owner_id,current,restored,"restore")
            origins={}
            if body.imported_index is not None and body.imported_index>=len(body.skills):
                raise ApiError("invalid_skill_id",422)
            for index,entry in enumerate(body.skills):
                if entry.id is not None and entry.id not in by_id:
                    raise ApiError("invalid_skill_id", 422)
                previous = by_id[entry.id] if entry.id else by_name.get(entry.name.casefold())
                files = skill_files(entry, previous["files"] if previous else [])
                skills.append({
                    "id": previous["id"] if previous else uid("skill"),
                    "name": entry.name, "content": entry.content, "files": files,
                })
                skill=skills[-1]
                if entry.tools is not None:
                    skill["tools"]=entry.tools
                elif previous and index!=body.imported_index and not any(f["path"]=="scripts.json" for f in files):
                    skill["tools"]=previous.get("tools",{})
                try:
                    skill_format.normalize(skill)
                    KeySkill.model_validate(skill)
                except (ValueError,TypeError,RecursionError) as exc:
                    raise ApiError("invalid_service_skill_files",422) from exc
                if index==body.imported_index:
                    await db.run("""DELETE FROM skill_session_grants WHERE skill_id=? AND session_id IN
                                    (SELECT session_id FROM sessions WHERE owner_id=?)""",(skill["id"],owner_id))
                    origins[skills[-1]["id"]]="import"
                elif previous is None:
                    origins[skills[-1]["id"]]="manual"
            if len({skill["id"] for skill in skills}) != len(skills):
                raise ApiError("invalid_skill_id", 422)
            reinstall=body.imported_index is not None and skills[body.imported_index]["id"] in by_id
            return await persist_skills(owner_id, current, skills, "reinstall" if reinstall else "edit", origins)

    async def brave_skill_id(owner, skills):
        if owner != os.getenv("BRAVE_KEY_OWNER_ID"):
            return None
        row = await db.one("""SELECT p.skill_ids FROM managed_services m
            JOIN managed_service_profiles p USING(registration_id)
            WHERE m.owner_id=? AND m.service_id='web-search'""", (owner,))
        linked = json.loads(row["skill_ids"]) if row else []
        return next((s["id"] for s in skills if s["id"] in linked and has_web_tools([s])), None)

    async def skills_view(owner):
        async with db.lock:
            result = await key_skills(owner)
            skill_id = await brave_skill_id(owner, result["skills"])
            if skill_id:
                key = web_research.BRAVE_KEY
                result["brave_key"] = {"skill_id": skill_id, "configured": key.is_file() and key.stat().st_size > 0}
            root = skill_import.inbox(db, owner)
            available = sorted(p.name for p in root.iterdir() if not p.is_symlink() and
                               (p.is_dir() or (p.is_file() and p.suffix.lower() == ".zip")))
            cfg=await tool_policy.settings(db,owner)
            metadata={}
            for skill in result["skills"]:
                sid=skill["id"]
                metadata[sid]=dict(origin=await skill_history.origin(db,owner,sid),description=skill_format.description(skill),
                    warnings=skill_review.warnings(skill),
                    tools=[dict(id=t.tool_id,name=t.name) for t in skill_edits.scripts(owner,skill).values()],
                    channels=skill_edits.channels(cfg,skill_edits.scripts(owner,skill)),
                    service_linked=await skill_edits.shared(db,owner,sid),
                    history=await skill_history.history(db,owner,sid))
            return {**result, "can_edit": True, "imports": available, "skill_info":metadata}

    @app.get("/v1/skills/export")
    async def export_skill(skill_id: str, revision: int, tool_id: str | None = None, backup: bool = False, who=Owner):
        async with db.lock:
            catalog = await key_skills(who["owner_id"])
        if revision != catalog["revision"]:
            raise ApiError("key_skills_changed", 409)
        skill = next((s for s in catalog["skills"] if s["id"] == skill_id), None)
        if not skill:
            raise ApiError("skill_not_found", 404)
        try:
            name, data = await asyncio.to_thread(skill_import.export, who["owner_id"], skill, tool_id, backup=backup)
        except (ValueError, KeyError, SyntaxError, skill_import.yaml.YAMLError, RecursionError) as exc:
            raise ApiError("skill_export_blocked", 422) from exc
        return Response(data, media_type="application/zip", headers={
            "Content-Disposition": artifact_disposition(name+".zip"), "Cache-Control":"no-store"})

    share_path="/v1/tool-library/shares"

    async def share_target(owner,tid,version):
        current=await packages.load(db,owner)
        script=tool_history.target(owner,current,tid)
        eligible=await db.one("""SELECT 1 FROM tool_checks JOIN clients USING(owner_id)
            WHERE owner_id=? AND tool_id=? AND version=? AND status='verified' AND enabled""",(owner,tid,version))
        if not eligible or not script or script.version!=version or script.entry.get("operations"):
            raise ApiError("share_unavailable",409)
        return script

    @app.get(share_path)
    async def shares(who=Owner):
        admin=who["role"]=="operator"
        async with db.lock:
            rows=await db.all("""SELECT id,name,version,approved,owner_id=? AS mine FROM tool_shares
                JOIN clients USING(owner_id) WHERE enabled AND (approved OR owner_id=? OR ?)
                ORDER BY approved,tool_shares.rowid DESC LIMIT 200""",
                (who["owner_id"],who["owner_id"],int(admin)))
        return {"operator":admin,"items":[dict(row) for row in rows]}

    @app.post(share_path)
    async def propose_share(tool_id:ScriptID,version:VersionDigest,who=Owner):
        owner=who["owner_id"]
        async with db.tx():
            script=await share_target(owner,tool_id,version)
            try:
                skill_import.export(owner,script.skill,tool_id,backup=True)
            except (ValueError,KeyError,RecursionError) as exc:
                raise ApiError("skill_export_blocked",422) from exc
            await db.run("INSERT OR IGNORE INTO tool_shares VALUES(?,?,?,?,?,0)",
                         (secrets.token_hex(16),owner,tool_id,version,script.name))
        return {"submitted":True}

    @app.put(share_path)
    async def manage_share(id:str,action:Literal["approve","remove","review","import"],who=Owner):
        admin=who["role"]=="operator"
        async with db.tx():
            row=await db.one("SELECT * FROM tool_shares WHERE id=?",(id,))
            if not row or not (admin or row["owner_id"]==who["owner_id"] and action=="remove"
                               or row["approved"] and action=="import"):
                raise ApiError("share_forbidden",403)
            if action=="remove":
                await db.run("DELETE FROM tool_shares WHERE id=?",(id,))
                return {"removed":True}
            owner=row["owner_id"]
            script=await share_target(owner,row["tool_id"],row["version"])
            if action=="approve":
                await db.run("UPDATE tool_shares SET approved=1 WHERE id=?",(id,))
                return {"approved":True}
            if action=="review":
                return {"version":script.version,"manifest":script.entry,"files":tool_testing.sources(script)}
            if not row["approved"]:
                raise ApiError("share_unavailable",409)
            try:
                name,data=skill_import.export(owner,script.skill,script.tool_id,backup=True)
            except (ValueError,KeyError,RecursionError) as exc:
                raise ApiError("skill_export_blocked",422) from exc
            return {"source":"zip","name":name+".zip","archive":base64.b64encode(data).decode()}

    @app.post(CHAT_SKILLS_PATH)
    async def preview_import(body: SkillImport, who=Owner):
        try:
            item = KeySkill.model_validate(await asyncio.to_thread(skill_import.preview, db, who["owner_id"], body))
            skill_files(item, [])
            entry = item.model_dump(exclude_none=True)
            validate_skill_scripts({**entry, "id": "preview"})
            return entry
        except (ValueError, SyntaxError, OSError, EOFError, RuntimeError, skill_import.zipfile.BadZipFile, skill_import.zlib.error) as exc:
            code = str(exc) if str(exc) in {"skill_main_required", "skill_import_limit"} else "invalid_skill_package"
            raise ApiError(code, 422) from exc

    async def manual_context(owner,sid,tid,version,args,session,request,*,card=False):
        channel="instant" if session["instant"] else "general"
        if card:
            item,temporary=await skill_versions.bound(db,owner,sid,tid,version,channel)
        else:
            item=tool_history.target(owner,await packages.load(db,owner),tid)
            temporary=item is None
            if temporary:
                item=await tool_runtime.temporary_target(db,owner,sid,tid,version)
        if not item or item.version!=version:
            raise ApiError("tool_version_changed",409)
        cfg=await tool_policy.settings(db,owner)
        if not temporary and channel not in tool_policy.rule(cfg,tid)["links"]:
            raise ApiError("tool_not_allowed",409)
        proof=await execution_approval.interactive(db,owner,sid,item,args,channel,request,ApiError,temporary=temporary)
        return ({} if item.entry.get("operations") else None),proof

    @app.post("/v1/sessions/{session_id}/tool-jobs", status_code=202)
    async def run_tool(session_id: str, body: ToolRun, request:Request, who=Owner):
        owner = who["owner_id"]
        async with db.lock:
            row = await session_row(owner,session_id)
        if row["managed_service_id"] or row["service_connection_id"]:
            raise ApiError("tool_not_allowed",403)
        try:
            arguments=body.arguments
            if source:=body.runner_input:
                if source.item.trash or source.field in arguments:
                    raise ApiError("invalid_runner_request",422)
                channel="instant" if row["instant"] else "general"
                async with service.session_lock("workspace:"+owner):
                    raw=await tool_files.download(db,owner,channel,source.item.model_dump(exclude_none=True))
                if len(raw)>96000:
                    raise ApiError("runner_size_limit",422)
                value=raw.decode("utf-8") if source.encoding=="text" else base64.b64encode(raw).decode()
                arguments={**arguments,source.field:value}
            async with db.tx():
                cb,proof=await manual_context(owner,session_id,body.tool_id,body.version,arguments,row,request)
            return await db.tool_runtime.enqueue(owner,session_id,body.tool_id,body.version,arguments,
                                                 body.request_id,backend=row["backend"],file_input=bool(source),operations=cb,secret_proof=proof)
        except (OSError,TimeoutError,ValueError) as exc:
            raise ApiError("invalid_runner_request",422) from exc
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from exc

    @app.post("/v1/sessions/{session_id}/tool-jobs/{job_id}/answer")
    async def answer_tool(session_id:str, job_id:str, body:dict, who=Owner):
        async with db.lock:
            job=await db.one("""SELECT * FROM tool_jobs WHERE job_id=? AND owner_id=? AND session_id=?
                AND finished IS NULL AND cancel=0""",(job_id,who["owner_id"],session_id))
            request=db.tool_runtime.questions.get(job_id)
            if not job or not request:
                raise ApiError("tool_job_not_found",404)
            prompt,answer=request
            if (prompt["id"]!=body.get("id") or body.get("choice") not in prompt["choices"]
                or answer.done() or prompt["expires"]<=time.time()):
                raise ApiError("approval_expired",409)
            inputs=body.get("inputs",{})
            if (not isinstance(inputs,dict) or set(inputs)!={f["id"] for f in prompt["fields"]}
                    or not all(isinstance(v,str) for v in inputs.values())):
                raise ApiError("invalid_tool_arguments",422)
            answer.set_result((body["choice"],inputs))
        return {"accepted":True}

    @app.get("/v1/sessions/{session_id}/tool-jobs")
    async def session_jobs(session_id: str, who=Owner):
        owner = who["owner_id"]
        async with db.lock:
            await session_row(owner,session_id)
            rows = await db.all("""SELECT *,job_id IN (SELECT job_id FROM tool_network_jobs) AS net FROM tool_jobs WHERE owner_id=? AND session_id=?
                AND ((request_id NOT LIKE 'scheduled:%' AND request_id NOT LIKE 'live:%' AND background) OR finished IS NULL) ORDER BY (finished IS NULL) DESC,created DESC LIMIT 100""",
                (owner,session_id))
            data = []
            for j in rows:
                if j["request_id"].startswith(("scheduled:","live:")) and not (
                    j["job_id"] in db.tool_runtime.questions or j["job_id"] in db.tool_runtime.progress):
                    continue
                try:
                    await db.tool_runtime.check(j,for_result=True)
                except SheetsMcpError:
                    continue
                item = tool_runtime.receipt(j)
                item["turn_id"] = j["turn_id"]
                item["background"] = bool(j["background"])
                if j["job_id"] in db.tool_runtime.questions:
                    item["question"]=db.tool_runtime.questions[j["job_id"]][0]
                item["progress"]=db.tool_runtime.progress.get(j["job_id"])
                item["slot"]="network" if j["net"] else "offline"
                if j["status"]=="queued":
                    item["waiting"]="실행 자리 대기"
                if j["result"]:
                    item["result"] = json.loads(db.key_cipher.decrypt(j["result"]))
                    files = tool_runtime.delivery(item["result"],chat=j["channel"] in tool_policy.CHAT_CHANNELS)
                    item["result"].pop("_attachments",None)
                    item["files"] = [{"kind":"file","name":name,"size":len(content),
                        "purpose":purpose,
                        "url":f"/v1/sessions/{session_id}/turns/turn_{j['job_id']}/artifacts/{i}"}
                        for i,(name,content,purpose) in enumerate(files)]
                data.append(item)
        return JSONResponse({"jobs":data},headers={"Cache-Control":"no-store"})

    @app.post("/v1/sessions/{session_id}/tool-jobs/{job_id}/cancel")
    async def cancel_job(session_id: str, job_id: str, who=Owner):
        async with db.tx():
            row = await db.one("SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=? AND job_id=?",
                               (who["owner_id"],session_id,job_id))
            if not row:
                raise ApiError("tool_job_not_found",404)
            if not row["finished"]:
                await db.run("UPDATE tool_jobs SET cancel=1 WHERE job_id=?",(job_id,))
                row["cancel"] = 1
        if not row["finished"]:
            await db.tool_runtime.cancel(who["owner_id"],job_id)
        return tool_runtime.receipt(row)

    @app.get(tool_diagnostics.PATH)
    async def diagnostics(who=Owner):
        async with db.lock:
            return await tool_diagnostics.status(db,who["owner_id"])

    @app.post(tool_diagnostics.PATH,status_code=202)
    async def start_diagnostics(body:tool_diagnostics.Request,who=Owner):
        try:
            return await tool_diagnostics.start(db,who["owner_id"],body)
        except SheetsMcpError as error:
            raise ApiError(error.code,409)
        except tool_library.CatalogChanged:
            raise ApiError("tool_library_changed",409)

    @app.post("/v1/tool-library/retest")
    async def retest(tool_id: ScriptID, version: VersionDigest, who=Owner):
        async with db.tx():
            changed = await db.run("""UPDATE tool_checks SET status='pending', error=NULL
                WHERE owner_id=? AND tool_id=? AND version=? AND status='failed'""",
                (who["owner_id"], tool_id, version))
            if not changed:
                raise ApiError("tool_version_changed",409)
        return {"status":"pending"}

    def vault_transport(request):
        if not secure or (request.url.scheme!="https" and request.headers.get("x-forwarded-proto")!="https"):
            raise ApiError("secure_transport_required",403)

    @app.get(vault.PATH)
    async def vault_list(request:Request,who=Owner):
        vault_transport(request)
        try:
            async with db.lock:
                return JSONResponse(await vault.catalog(db,who["owner_id"]),headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,403) from None

    @app.post(vault.PATH)
    async def vault_edit(request:Request,body:dict,who=Owner):
        vault_transport(request)
        require_browser_origin(request)
        if not who.get("login"):
            raise ApiError("settings_login_required",403)
        try:
            async with db.tx():
                result=await vault.change(db,who["owner_id"],body)
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None
        except (TypeError,KeyError,ValueError,AttributeError):
            raise ApiError("vault_invalid",422) from None


    from . import sdk_packages

    @app.get("/v1/tool-library/packages")
    async def sdk_packages_list(_=Owner):
        return {"items":await sdk_packages.available(db.tool_runtime)}

    @app.get("/v1/admin/packages")
    async def package_review(_=ConsoleAdmin):
        return await db.tool_runtime.api("GET","/packages?pending=1")

    @app.post("/v1/admin/packages")
    async def package_approve(item:dict,_=ConsoleAdmin):
        result=await db.tool_runtime.api("POST","/packages",item)
        if not result.get("digest"):
            raise BackendError("package_changed",409)
        return result

    @app.get("/v1/tool-library/sdk")
    async def sdk_catalog(who=Owner):
        checks = None
        if can_approve_general_tools(who):
            async with db.lock:
                checks = await execution_approval.targets(db, who["owner_id"])
        return {"items": list(sdk_settings.items(checks))}

    @app.get("/v1/tool-library/proposals")
    async def tool_proposals(who=Owner):
        async with db.lock:
            return {"proposals":await tool_development.receipts(db,who["owner_id"])}


    @app.get(tool_optimization.PATH)
    async def optimization_status(who=Owner):
        async with db.lock:
            return await tool_optimization.status(db,who["owner_id"])

    @app.put(tool_optimization.PATH)
    async def optimization_settings(body: tool_optimization.Policy,who=Owner):
        async with db.tx():
            await tool_optimization.configure(db,who["owner_id"],body,time.time())
            return await tool_optimization.status(db,who["owner_id"])

    @app.post(tool_optimization.PATH)
    async def optimize(body: tool_optimization.Request,who=Owner):
        try:
            async with db.tx():
                result=await tool_optimization.enqueue(db,who["owner_id"],"manual:"+body.request_id,time.time(),body.retry)
        except ValueError:
            raise ApiError("optimization_unavailable",409) from None
        db.optimize_wake.set()
        return result

    @app.get(library_ui.SESSIONS)
    async def library_sessions(who=Owner):
        async with db.lock:
            return await library_ui.list_sessions(db, who["owner_id"])

    @app.get(library_ui.SOURCE)
    async def library_source(version: VersionDigest, tool_id: ScriptID | None = None, session_id: str | None = None, skill_id: DocumentID | None = None, who=Owner):
        try:
            async with db.lock:
                if bool(tool_id)==bool(skill_id) or (skill_id and not session_id):
                    raise ApiError("invalid_skill_id",422)
                if skill_id:
                    return await library_ui.document_source(db,who["owner_id"],session_id,skill_id,version)
                return await library_ui.source(db, who["owner_id"], session_id, tool_id, version)
        except SheetsMcpError as exc:
            raise ApiError(exc.code, 409)

    @app.post(library_ui.SESSIONS)
    async def promote_session_tool(body: Promotion | DocumentPromotion, who=Owner):
        try:
            if isinstance(body,DocumentPromotion):
                async with db.tx():
                    return await skill_edits.publish_document(db,who["owner_id"],body.session_id,body.skill_id,
                                                               body.version,body.name,state=body.state)
            return await library_ui.promote(service, who["owner_id"], body)
        except SheetsMcpError as exc:
            raise ApiError(exc.code, 409)

    @app.get("/v1/tool-library")
    async def library_index(who=Owner):
        owner = who["owner_id"]
        try:
            report = await tool_library.inventory(db, owner)
        except tool_library.CatalogChanged:
            raise ApiError("tool_library_changed", 409)
        if report is None:
            raise ApiError("unauthorized", 401)
        async with db.lock:
            await tool_policy.decorate(db, owner, report)
            await execution_approval.decorate(db, owner, report)
            report["diagnostics"]=await tool_diagnostics.status(db,owner)
            report["optimization"]=await tool_optimization.status(db,owner)
            report["optimization"]["storage"]=await tool_optimization.version_storage(db,owner,report)
            await library_ui.decorate(db, owner, report)
        return report

    @app.put("/v1/tool-library/first-use")
    async def first_use_settings(body:list[str],who=Owner):
        if not can_approve_general_tools(who):
            raise ApiError("service_development_access_required",403)
        if not set(body)<=tool_capabilities.GENERAL|{"gateway.file.*"}:
            raise ApiError("invalid_tool_arguments",422)
        async with db.tx():
            await db.run("INSERT OR REPLACE INTO first_use_settings VALUES(?,?)",
                         (who["owner_id"],encoded(sorted(set(body)))))
        return {"first_use":sorted(set(body))}

    @app.put("/v1/tool-library/approval")
    async def save_execution(body: ExecutionEdit, who=Owner):
        async with db.tx():
            result = await execution_approval.save(db,who["owner_id"],body.tool_id,body.model_dump(),body.mode)
            if result is None:
                raise ApiError("tool_library_changed",409)
            return result

    @app.put("/v1/tool-library/rules")
    async def put_rules(body: ToolRuleEdit, who=Owner):
        owner = who["owner_id"]
        try:
            report = await tool_library.inventory(db, owner)
            if not report:
                raise ApiError("unauthorized", 401)
            return await tool_policy.save(db, owner, report, {k:v.model_dump() for k,v in body.edits.items()},
                                          body.revision,body.retries)
        except tool_library.CatalogChanged:
            raise ApiError("tool_library_changed", 409)
        except ValueError:
            raise ApiError("invalid_tool_rule", 422)


    async def history_target(owner, tool_id):
        current = await key_skills(owner)
        target = tool_history.target(owner, current, tool_id)
        if target is None:
            raise ApiError("tool_history_not_found", 404)
        snapshot = await tool_library.source(db, owner)
        state = tool_history.fingerprint([tool_id, snapshot, target.version])
        services = []
        for svc in snapshot[1]:
            try:
                linked = json.loads(svc["skill_ids"] or "[]")
                if not isinstance(linked, list) or not all(isinstance(i, str) for i in linked):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ApiError("tool_restore_incompatible", 409) from exc
            if target.skill["id"] in linked:
                services.append(svc)
        return current, target, state, services

    @app.get("/v1/tool-library/history")
    async def library_history(tool_id: ScriptID, before: Annotated[int, Query(gt=0, le=2**63-1)] | None = None,
                              who=Owner):
        owner = who["owner_id"]
        async with db.tx():
            current, target, state, services = await history_target(owner, tool_id)
            await tool_history.record(db, owner, current["revision"], current["skills"], "baseline")
            data = await tool_history.history(db, owner, tool_id, target, before)
            return {**data, "state": state, "revision": current["revision"],
                    "services": [s["display_name"] or s["service_id"] for s in services]}

    @app.post("/v1/tool-library/restore")
    async def library_restore(body: ToolRestore, who=Owner):
        owner = who["owner_id"]
        async with db.tx():
            current, _, state, services = await history_target(owner, body.tool_id)
            if state != body.state:
                raise ApiError("tool_library_changed", 409)
            # Work on a separate copy. Keep SKILL.md, unrelated files and other skills intact.
            candidate = deepcopy(current)
            target = tool_history.target(owner, candidate, body.tool_id)
            blocked = await tool_history.restore(db, owner, body.tool_id, target, body.version)
            if blocked:
                raise ApiError("tool_restore_" + blocked, 404 if blocked == "not_found" else 409)
            try:
                KeySkillsEdit.model_validate(candidate)
                for svc in services:
                    script_tools(selected_service_skills(encoded(candidate["skills"]), svc))
            except (ValidationError, SheetsMcpError, ValueError) as exc:
                raise ApiError("tool_restore_incompatible", 409) from exc
            saved = await persist_skills(owner, current, candidate["skills"], "restore")
            for svc in services:
                await invalidate_service_cache(db, owner, svc["service_id"])
            return {"revision": saved["revision"], "version": body.version}

    @app.get(CHAT_SKILLS_PATH)
    async def chat_skills(who=Owner):
        return await skills_view(who["owner_id"])

    @app.put(CHAT_SKILLS_PATH)
    async def save_chat_skills(body: KeySkillsEdit, who=Owner):
        await update_key_skills(who["owner_id"], body)
        return await skills_view(who["owner_id"])

    @app.put(BRAVE_KEY_PATH)
    async def save_brave_key(body: BraveKeyEdit, who=Owner):
        owner = who["owner_id"]
        async with db.lock:
            current = await key_skills(owner)
            if body.skill_id != await brave_skill_id(owner, current["skills"]):
                raise ApiError("brave_key_forbidden", 403)
            try:
                web_research.save_brave_key(body.value)
            except OSError:
                raise ApiError("brave_key_write_failed", 503) from None
        return {"configured": bool(body.value)}

    @app.get(CHAT_SETTINGS_PATH)
    async def chat_settings(who=Owner):
        async with db.lock:
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],)):
                raise ApiError("invalid_api_key", 401)
            current=db.general_context.instructions(who["owner_id"])
            return {"default_instructions":db.general_context.markdown(who["owner_id"],"AGENTS.md"),"revision":digest(current or "")}

    @app.put(CHAT_SETTINGS_PATH)
    async def save_chat_settings(body: ChatSettingsEdit, who=Owner):
        async with db.tx():
            owner=who["owner_id"]
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1",(owner,)):
                raise ApiError("invalid_api_key",401)
            ctx=db.general_context
            if not ctx.markdown_path(owner,"AGENTS.md").exists() and body.expected_revision!=digest(""):
                raise ApiError("memory_version_conflict",409)
            try:
                await service_documents.apply(db, owner, None, [{
                    "action":"update" if ctx.markdown(owner,"AGENTS.md") is not None else "create",
                    "path":"AGENTS.md","expected_revision":body.expected_revision,
                    "content":body.default_instructions or ""}],"settings","설정에서 직접 편집")
            except ServiceMemoryError as exc:
                raise ApiError(exc.code,exc.status,exc.message) from exc
        return {"default_instructions":body.default_instructions or ""}

    async def general_settings_view(owner_id: str) -> dict:
        settings = await get_cache_settings(db, owner_id)
        services = await list_cacheable_services(db, owner_id)
        setup = await first_setup.view(db, owner_id)
        return {
            **({"first_setup": setup} if setup.get("defaults") else {}),
            "attachment_limit_mib": await chat_uploads.limit_mib(db, owner_id),
            "memory_write_language": await memory_language.get(db, owner_id),
            "service_cache_enabled": settings["enabled"],
            "service_session_cache_enabled": settings["service_session_cache_enabled"],
            "disabled_service_ids": settings["disabled_service_ids"],
            "default_backend": settings["default_backend"],
            "default_model": settings["default_model"],
            "default_reasoning_effort": settings["default_reasoning_effort"],
            "services": services,
            "total_cached_count": sum(item["cached_count"] for item in services),
        }

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/files")
    async def list_runner_files(channel: Literal["general", "instant"], path: str=Query("",max_length=1200),
                                q: str=Query("",max_length=120), sort: Literal["name","size","modified"]="name",
                                offset: int=Query(0,ge=0,le=20000), trash:bool=False, who=Owner):
        try:
            return await tool_files.browse(db,who["owner_id"],channel,path,q,sort,offset,trash)
        except (SheetsMcpError,OSError,ValueError,TimeoutError) as exc:
            raise ApiError(getattr(exc,"code","runner_path_unavailable"),409) from exc

    def file_error(exc):
        code=getattr(exc,"code","runner_path_unavailable")
        return ApiError(code,403 if code in ("runner_file_access_required","runner_attachment_denied") else 409)

    @app.post(CHAT_GENERAL_SETTINGS_PATH + "/runner/upload")
    @app.post(CHAT_GENERAL_SETTINGS_PATH + "/runner/files")
    async def change_runner_file(body:RunnerChange,request:Request,who=Owner):
        owner=who["owner_id"]
        if (body.action=="upload") != request.url.path.endswith("/upload"):
            raise ApiError("invalid_runner_request",422)
        args=body.model_dump(exclude_none=True,exclude={"channel"})
        try:
            if body.action=="download":
                if (not body.item or body.item.trash or not await tool_files.permission(db,owner)
                        or not await key_runner.channel_enabled(db,owner,body.channel)):
                    raise ApiError("runner_file_access_required",403)
                number=secrets.token_hex(16)
                async with db.tx():
                    await db.run("DELETE FROM runner_downloads WHERE expires<=?",(time.time(),))
                    await db.run("INSERT INTO runner_downloads VALUES(?,?,?,?)",
                        (number,owner,time.time()+120,json.dumps([body.channel,args["item"]])))
                return {"url":CHAT_GENERAL_SETTINGS_PATH+"/runner/download/"+number}
            lock=service.session_lock("workspace:"+owner)
            if lock.locked() and body.action not in {"read","inspect","usage"}:
                raise ApiError("runner_file_busy",409)
            async with lock:
                return await tool_files.action(db,owner,body.channel,args)
        except (SheetsMcpError,OSError,ValueError,TimeoutError,KeyError,TypeError) as exc:
            raise file_error(exc) from exc

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/download/{number}")
    async def runner_download(number:str,who=Owner):
        owner=who["owner_id"]
        async with db.tx():
            row=await db.one("SELECT request FROM runner_downloads WHERE id=? AND owner_id=? AND expires>?",
                             (number,owner,time.time()))
            if not row:
                raise ApiError("runner_download_expired",404)
            await db.run("DELETE FROM runner_downloads WHERE id=?",(number,))
        channel,item=json.loads(row["request"])
        try:
            async with service.session_lock("workspace:"+owner):
                data=await tool_files.download(db,owner,channel,item)
        except (SheetsMcpError,OSError,ValueError,TimeoutError) as exc:
            raise file_error(exc) from exc
        filename=item["path"].split("/")[-1].replace(":","_")
        if filename.startswith("."):
            filename="_"+filename
        return Response(data,media_type="application/octet-stream",headers={"Cache-Control":"no-store",
            "Content-Disposition":artifact_disposition(filename),"X-Content-Type-Options":"nosniff"})

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/environments")
    async def tool_environments(who=Owner):
        try:
            return await tool_files.environments(db,who["owner_id"])
        except (ClientError,TimeoutError,ValueError,SheetsMcpError) as exc:
            raise ApiError("isolation_unavailable",409) from exc

    @app.delete(CHAT_GENERAL_SETTINGS_PATH + "/runner/environments/{eid}")
    async def cleanup_environment(eid:VersionDigest,who=Owner):
        data=await tool_environments(who)
        if not data["manage"]:
            raise ApiError("runner_file_access_required",403)
        if not any(e["id"]==eid and e["ready"] and not e["tools"] for e in data["environments"]):
            raise ApiError("environment_in_use",409)
        try:
            result=await db.tool_runtime.api("POST","/environments/"+eid+"/delete",{"scope":digest(who["owner_id"])})
            if result.get("removed"):
                return result
        except (ClientError,TimeoutError,ValueError):
            pass
        raise ApiError("environment_in_use",409)

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/channels")
    async def runner_channels(who=Owner):
        async with db.lock:
            key = await db.one("SELECT runner_enabled FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],))
            if not key:
                raise ApiError("invalid_api_key", 401)
            rows = await db.all("SELECT channel, connected FROM runner_channels WHERE owner_id=?", (who["owner_id"],))
        channels = {"general": False, "instant": False}
        channels.update({row["channel"]: bool(row["connected"]) for row in rows})
        return {"enabled": bool(key["runner_enabled"]), "channels": channels}

    from . import runner_maintenance
    runner_maintenance.routes(app, service, Owner, ApiError, CHAT_GENERAL_SETTINGS_PATH + "/runner")

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/storage")
    async def runner_storage(who=Owner):
        settings = await runner_channels(who)
        # Both channels share the same Ubuntu filesystem. Do not enumerate files.
        channel = next((c for c in ("general", "instant") if settings["channels"][c]), None)
        if not settings["enabled"] or not channel:
            return {**settings, "capacity": None}
        try:
            data = await tool_files.exchange(db, who["owner_id"], channel, {"action": "capacity"})
            capacity = {key: data[key] for key in ("total", "used", "free")}
            if (any(type(n) is not int or n < 0 for n in capacity.values())
                    or not capacity["total"] or capacity["used"] + capacity["free"] > capacity["total"]):
                raise ValueError
            return {**settings, "capacity": capacity, "manage": await tool_files.permission(db, who["owner_id"])}
        except (SheetsMcpError, OSError, TimeoutError, KeyError, ValueError) as exc:
            raise ApiError(getattr(exc, "code", "runner_path_unavailable"), 409) from exc

    @app.get(CHAT_GENERAL_SETTINGS_PATH + "/runner/execution")
    async def runner_execution(who=Owner):
        try:
            return await tool_files.execution_status(db, who["owner_id"])
        except (ClientError, TimeoutError, KeyError, TypeError, ValueError, SheetsMcpError) as exc:
            raise ApiError("isolation_unavailable", 409) from exc

    @app.put(CHAT_GENERAL_SETTINGS_PATH + "/runner/{channel}")
    async def set_channel_runner(channel: Literal["general", "instant"], body: RunnerChannelEdit, who=Owner):
        async with db.tx():
            owner = who["owner_id"]
            key = await db.one("SELECT runner_enabled FROM clients WHERE owner_id=? AND enabled=1", (owner,))
            if not key or (body.connected and not key["runner_enabled"]):
                raise ApiError("runner_disabled", 403)
            if not body.connected:
                await db.run("DELETE FROM runner_downloads WHERE owner_id=?", (owner,))
            await db.run("""INSERT INTO runner_channels(owner_id,channel,connected) VALUES(?,?,?)
                ON CONFLICT(owner_id,channel) DO UPDATE SET connected=excluded.connected""",
                (owner, channel, int(body.connected)))
        return {"channel": channel, "connected": body.connected}

    @app.put(MEMORY_LANGUAGE_PATH)
    async def save_memory_language(body: MemoryLanguageEdit, who=Owner):
        owner = who["owner_id"]
        async with db.tx():
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (owner,)):
                raise ApiError("invalid_api_key", 401)
            await db.run("""INSERT INTO memory_language_settings(owner_id,language) VALUES(?,?)
                ON CONFLICT(owner_id) DO UPDATE SET language=excluded.language""",
                         (owner, body.memory_write_language))
        return body

    @app.put(CHAT_GENERAL_SETTINGS_PATH + "/attachment-limit")
    async def save_attachment_limit(body: AttachmentLimitEdit, who=Owner):
        async with db.tx():
            await db.run("""INSERT INTO chat_attachment_settings(owner_id,limit_mib) VALUES(?,?)
                ON CONFLICT(owner_id) DO UPDATE SET limit_mib=excluded.limit_mib""",
                (who["owner_id"], body.attachment_limit_mib))
        return body

    @app.get(CHAT_GENERAL_SETTINGS_PATH)
    async def get_general_settings(who=Owner):
        async with db.lock:
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],)):
                raise ApiError("invalid_api_key", 401)
            return await general_settings_view(who["owner_id"])

    @app.put(CHAT_GENERAL_SETTINGS_PATH)
    async def put_general_settings(body: GeneralSettingsEdit, who=Owner):
        async with db.tx():
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],)):
                raise ApiError("invalid_api_key", 401)
            update_defaults = bool(
                body.model_fields_set & {"default_backend", "default_model", "default_reasoning_effort"}
            )
            await save_cache_settings(
                db, who["owner_id"],
                enabled=body.service_cache_enabled,
                service_session_cache_enabled=body.service_session_cache_enabled,
                disabled_service_ids=body.disabled_service_ids,
                default_backend=body.default_backend,
                default_model=body.default_model,
                default_reasoning_effort=body.default_reasoning_effort,
                update_defaults=update_defaults,
            )
            return await general_settings_view(who["owner_id"])

    @app.get(CHAT_TOOL_APPROVAL_PATH)
    async def get_tool_approval_settings(scope: Literal["tool"] | None = None,
                                         backend: Literal["antigravity"] = "antigravity", who=Owner):
        async with db.lock:
            client = await db.one("""
                SELECT role, service_development_access, general_tool_approval_mode
                FROM clients WHERE owner_id=? AND enabled=1
            """, (who["owner_id"],))
            if client is None:
                raise ApiError("invalid_api_key", 401)
            return {"enabled": can_approve_general_tools(client), "mode": client["general_tool_approval_mode"]}

    @app.put(CHAT_TOOL_APPROVAL_PATH)
    async def put_tool_approval_settings(body: ToolApprovalSettingsEdit, scope: Literal["tool"] | None = None,
                                         backend: Literal["antigravity"] = "antigravity", who=Owner):
        async with db.tx():
            client = await db.one("SELECT role, service_development_access FROM clients WHERE owner_id=? AND enabled=1",
                                  (who["owner_id"],))
            if client is None:
                raise ApiError("invalid_api_key", 401)
            if not can_approve_general_tools(client):
                raise ApiError("service_development_access_required", 403)
            await db.run("UPDATE clients SET general_tool_approval_mode=? WHERE owner_id=?", (body.mode, who["owner_id"]))
            return {"enabled": True, "mode": body.mode}

    @app.delete(CHAT_GENERAL_CACHE_PATH)
    async def clear_general_service_cache(service_id: str | None = None, who=Owner):
        async with db.tx():
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],)):
                raise ApiError("invalid_api_key", 401)
            cleared = await invalidate_service_cache(db, who["owner_id"], service_id)
            view = await general_settings_view(who["owner_id"])
            return {**view, "cleared": cleared}

    def permissions_view(rules):
        return {"content": rules, "revision": digest(rules)}

    @app.get(CHAT_PERMISSIONS_PATH)
    async def workspace_permissions(who=Owner):
        async with db.lock:
            return permissions_view(await db.workspace_permissions(who["owner_id"]))

    @app.put(CHAT_PERMISSIONS_PATH)
    async def change_workspace_permissions(body: GeneralMemoryPutBody, who=Owner):
        from .approvals import approval_policy_blocks
        from .general_fact_policy import POLICY_BLOCK, fact_policy
        owner = who["owner_id"]
        rules = body.content
        if (len(approval_policy_blocks(rules)) > 1 or "\x00" in rules
                or ("marui-memory" in rules and (len(POLICY_BLOCK.findall(rules)) != 1 or not fact_policy(rules)))):
            raise ApiError("invalid_workspace_permissions", 422)
        async with db.tx():
            if digest(await db.workspace_permissions(owner)) != body.expected_revision:
                raise ApiError("memory_version_conflict", 409)
            await db.run("""INSERT INTO workspace_permissions(owner_id,rules) VALUES (?,?)
                ON CONFLICT(owner_id) DO UPDATE SET rules=excluded.rules""", (owner, rules))
            return permissions_view(rules)

    @app.get("/v1/settings/first-setup")
    async def first_setup_status(who=Owner):
        async with db.lock:
            return await first_setup.view(db, who["owner_id"])

    @app.post("/v1/settings/first-setup")
    async def complete_first_setup(body: first_setup.Submission, who=Owner):
        owner = who["owner_id"]
        try:
            async with db.tx():
                if body.session_id is not None:
                    session = await session_row(owner, body.session_id)
                    if session["managed_service_id"] or session["service_connection_id"]:
                        raise ApiError("personal_session_required", 403)
                return await first_setup.save(db, owner, body)
        except ServiceMemoryError as exc:
            raise ApiError(exc.code, exc.status, exc.message) from exc
        except OSError as exc:
            raise ApiError("workspace_setup_failed", 503) from exc

    @app.get(CHAT_MEMORY_PATH)
    async def chat_memory(names_only: bool = False, who=Owner):
        async with db.lock:
            if names_only:
                return {"topics": [{"name": name} for name in db.general_context.topic_names(who["owner_id"])]}
            return {"topics": db.general_context.read_topics(who["owner_id"])}

    @app.get(CHAT_MEMORY_PATH + "/documents")
    async def general_documents(who=Owner):
        async with db.lock:
            context = db.general_context
            owner = who["owner_id"]
            names = context.documents(owner)
            if context.uses_knowledge(owner):
                paths = [n for n in names if "/" not in n]
                folders = {"knowledge", "memory", *(n.split("/",1)[0] for n in names if "/" in n)}
                for folder in sorted(folders):
                    paths.append(folder + "/")
                    paths.extend(n for n in names if n.startswith(folder + "/"))
                return {"paths": paths, "memory_layout": "knowledge"}
            return {"paths": [*(n for n in names if "/" not in n), "memory/", *(n for n in names if "/" in n)]}

    @app.get(CHAT_MEMORY_PATH + "/documents/{name:path}")
    async def general_document(name: str, who=Owner):
        async with db.lock:
            try:
                return db.general_context.document_view(who["owner_id"], name)
            except ServiceMemoryError as exc:
                raise ApiError(exc.code, exc.status, exc.message) from exc

    @app.put(CHAT_MEMORY_PATH + "/uploads/{name:path}")
    async def upload_general_document(name: str, body: DocumentPart, who=Owner):
        async with db.tx():
            if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (who["owner_id"],)):
                raise ApiError("invalid_api_key", 401)
            try:
                return await service_documents.settings_save(db,who["owner_id"],None,name,body)
            except ServiceMemoryError as exc:
                raise ApiError(exc.code, exc.status, exc.message) from exc

    @app.put(CHAT_MEMORY_PATH + "/documents/{name:path}")
    async def save_general_document(name: str, body: GeneralMemoryPutBody, who=Owner):
        async with db.tx():
            try:
                return await service_documents.settings_save(db,who["owner_id"],None,name,body)
            except ServiceMemoryError as exc:
                raise ApiError(exc.code, exc.status, exc.message) from exc

    @app.delete("/v1/admin/keys/{owner_id}")
    async def revoke_key(owner_id: str, _=ConsoleAdmin):
        async with db.tx():
            row = await key_row(owner_id)
            if row["protected"]:
                raise ApiError("key_edit_forbidden", 409)
            if not await revoke(db, owner_id):
                raise ApiError("key_sessions_busy", 409)
            service.classifiers.discard_owner(owner_id)
            service.memory.purge_owner(owner_id)
            return {"owner_id": owner_id, "status": "deleted", "enabled": False}

    async def target_client_row(owner_id: str):
        row = await db.one("""
            SELECT owner_id, role, enabled, codex_access, antigravity_access, claude_access, shell_access
            FROM clients WHERE owner_id=?
        """, (owner_id,))
        if row is None:
            raise ApiError("key_not_found", 404)
        if not row["enabled"]:
            raise ApiError("key_edit_forbidden", 409)
        return row

    async def managed_service_row(owner_id: str, registration_id: str):
        row = await db.one("""
            SELECT m.*, s.status AS session_status, p.display_name, p.skill_ids, p.mcp_bindings, p.revision
            FROM managed_services m LEFT JOIN sessions s ON s.session_id=m.session_id
            LEFT JOIN managed_service_profiles p USING (registration_id)
            WHERE m.owner_id=? AND m.registration_id=?
        """, (owner_id, registration_id))
        if row is None:
            raise ApiError("service_not_found", 404)
        return row

    async def managed_service_busy(registration_id: str, session_id: str | None):
        if session_id and await busy(session_id):
            return True
        return bool(await db.one("""
            SELECT 1 FROM service_tasks WHERE registration_id=? AND status IN ('queued','running') LIMIT 1
        """, (registration_id,)))

    async def resolve_managed_model(requested_model: str, provider: str):
        if provider == "claude":
            if requested_model in ("codex", "claude"):
                return "sonnet"
            if requested_model not in claude_models:
                raise ApiError("model_not_available", 404)
            return requested_model
        try:
            return await codex.model(requested_model)
        except BackendError as exc:
            if exc.code in {"inference_disabled", "codex_sign_in_required", "backend_unavailable", "backend_backoff"}:
                return requested_model
            raise

    def parse_mcp_bindings_input(raw_bindings, fallback_ref=None):
        entries = [item.model_dump() if isinstance(item, McpBinding) else item for item in raw_bindings]
        raw_ids = [item["id"] if isinstance(item, dict) else item for item in entries]
        if len(set(raw_ids)) != len(raw_ids):
            raise ApiError("invalid_service_mcp_binding", 422)
        return normalize_mcp_bindings(entries, fallback_ref)

    async def validate_service_bindings(owner_id, skill_ids, mcp_bindings):
        skills = await key_skills(owner_id)
        known = {item["id"] for item in skills["skills"]}
        if len(set(skill_ids)) != len(skill_ids) or set(skill_ids) - known:
            raise ApiError("invalid_service_skill", 422)
        connector_ids = [item["id"] for item in mcp_bindings]
        if len(set(connector_ids)) != len(connector_ids) or set(connector_ids) - service.connectors.keys():
            raise ApiError("invalid_service_mcp_binding", 422)

    async def save_service_profile(registration_id, display_name, skill_ids, mcp_bindings):
        await db.run("""
            INSERT INTO managed_service_profiles(registration_id, display_name, skill_ids, mcp_bindings, revision)
            VALUES (?,?,?,?,1)
            ON CONFLICT(registration_id) DO UPDATE SET display_name=excluded.display_name,
                skill_ids=excluded.skill_ids, mcp_bindings=excluded.mcp_bindings, revision=revision+1
        """, (registration_id, display_name, encoded(skill_ids), encoded(mcp_bindings)))

    @app.get("/v1/admin/services/catalog")
    async def list_service_catalog(_=ConsoleAdmin):
        return {
            "data": [
                {
                    "service_id": item.service_id,
                    "display_name": item.display_name,
                    "description": item.description,
                    "backend": item.backend,
                    "default_instructions": item.default_instructions,
                }
                for item in SERVICE_CATALOG.values()
            ]
        }

    @app.get("/v1/admin/keys/{owner_id}/services")
    async def list_managed_services(owner_id: str, _=ConsoleAdmin):
        async with db.lock:
            client = await target_client_row(owner_id)
            return {"data": await owner_managed_services(owner_id, client)}

    @app.post("/v1/admin/keys/{owner_id}/services", status_code=201)
    async def create_managed_service(owner_id: str, body: ManagedServiceCreate, _=ConsoleAdmin):
        definition = get_service_definition(body.service_id)
        for filename, content in body.workspace.items():
            try:
                if filename not in service_workspace.DEFAULT_DOCUMENTS:
                    raise ApiError("invalid_markdown_filename",422)
                service_workspace.validate_document(filename, content)
            except ServiceMemoryError as exc:
                raise ApiError(exc.code, exc.status, exc.message) from exc
        if definition is None and not body.display_name:
            raise ApiError("service_display_name_required", 422)
        display_name = body.display_name or definition.display_name
        skill_ids = body.skill_ids
        mcp_ref = (body.mcp_connection_ref or "").strip() or None
        raw_mcp_bindings = body.mcp_bindings
        if body.service_id == HOUSEHOLD_LEDGER_SERVICE_ID:
            if "mcp_bindings" not in body.model_fields_set:
                raw_mcp_bindings = [McpBinding(id="google-sheets", connection_ref=mcp_ref)]
        mcp_bindings = parse_mcp_bindings_input(raw_mcp_bindings, mcp_ref)
        mcp_ref = primary_mcp_ref(mcp_bindings, mcp_ref)
        async with service.session_lock("managed-service:" + owner_id + ":" + body.service_id):
            async with db.lock:
                client = await target_client_row(owner_id)
                require_backend(client, body.backend)
                existing = await db.one(
                    "SELECT registration_id FROM managed_services WHERE owner_id=? AND service_id=?",
                    (owner_id, body.service_id),
                )
                if existing:
                    raise ApiError("service_already_registered", 409)
                profile = (await packages.ledger_profile(db, owner_id)
                           if body.service_id == HOUSEHOLD_LEDGER_SERVICE_ID else {})
            model = await resolve_managed_model(body.model, body.backend)
            instructions = body.workspace.get("AGENTS.md", body.instructions)
            if instructions is None and definition:
                instructions = profile.get("default_instructions", definition.default_instructions)
            ledger_serialized = serialize_ledger_ref(
                body.ledger_ref.model_dump() if isinstance(body.ledger_ref, LedgerRefInput) else body.ledger_ref
            )
            spec = ServiceSessionSpec(
                backend=body.backend, name=f"{display_name} 서비스",
                model=model, instructions=instructions, ttl_seconds=604800,
            )
            now = time.time()
            reg_id = uid("svc")
            async with db.tx():
                client = await target_client_row(owner_id)
                require_backend(client, body.backend)
                if await db.one(
                    "SELECT 1 FROM managed_services WHERE owner_id=? AND service_id=?",
                    (owner_id, body.service_id),
                ):
                    raise ApiError("service_already_registered", 409)
                if body.service_id == "terminal" and "skill_ids" not in body.model_fields_set:
                    catalog = await key_skills(owner_id)
                    skill_ids = [s["id"] for s in catalog["skills"] if s["id"] == "terminal"]
                if body.service_id == HOUSEHOLD_LEDGER_SERVICE_ID and "skill_ids" not in body.model_fields_set:
                    catalog = await key_skills(owner_id)
                    skill_ids = [s["id"] for s in catalog["skills"] if s["id"] == BANK_SKILL_ID]
                await validate_service_bindings(owner_id, skill_ids, mcp_bindings)
                await db.run("""
                    INSERT INTO managed_services (
                        registration_id, owner_id, service_id, enabled, ubuntu_runner, backend, model,
                        instructions,mcp_connection_ref,ledger_ref,session_id,created_at,updated_at,runner_file_mode,runner_shell_mode
                    ) VALUES (?,?,?,?,?,?,?,?,?,?,NULL,?,?,?,?)
                """, (reg_id, owner_id, body.service_id, int(body.enabled), int(body.ubuntu_runner), body.backend, model,
                      instructions, mcp_ref, ledger_serialized, now, now,
                      body.runner_file_mode, body.runner_shell_mode))
                sid = await new_session(owner_id, spec, model, managed_service_id=reg_id)
                if not definition or body.display_name or skill_ids or mcp_bindings:
                    await save_service_profile(reg_id, display_name, skill_ids, mcp_bindings)
                await db.run("UPDATE managed_services SET session_id=?, updated_at=? WHERE registration_id=?",
                             (sid, now, reg_id))
                row = await managed_service_row(owner_id, reg_id)
                service_workspace.ensure(db, owner_id, reg_id, display_name, instructions,
                                         creating=True, drafts=body.workspace)
                return service_view(row, codex_access=service_access(client, row), session_status=row["session_status"])

    @app.patch("/v1/admin/keys/{owner_id}/services/{registration_id}")
    async def update_managed_service(owner_id: str, registration_id: str, body: ManagedServiceUpdate, _=ConsoleAdmin):
        async with service.session_lock("managed-service-reg:" + registration_id):
            async with db.lock:
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
            provider = body.backend or current["backend"]
            switching = provider != current["backend"]
            if switching or body.model is not None:
                require_backend(client, provider)
            model = current["model"]
            if "model" in body.model_fields_set and body.model is not None:
                model = await resolve_managed_model(body.model, provider)
            elif switching:
                model = await resolve_managed_model(provider, provider)
            instructions = body.instructions if "instructions" in body.model_fields_set else current["instructions"]
            mcp_ref = ((body.mcp_connection_ref or "").strip() or None) if "mcp_connection_ref" in body.model_fields_set else current["mcp_connection_ref"]
            if "ledger_ref" in body.model_fields_set:
                ledger_serialized = serialize_ledger_ref(
                    body.ledger_ref.model_dump() if isinstance(body.ledger_ref, LedgerRefInput) else body.ledger_ref
                )
            else:
                ledger_serialized = current["ledger_ref"]
            enabled = int(body.enabled) if "enabled" in body.model_fields_set and body.enabled is not None else current["enabled"]
            if enabled:
                require_backend(client, provider)
            now = time.time()
            async with db.tx():
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                if enabled or switching or body.model is not None:
                    require_backend(client, provider)
                if switching or (model != current["model"] and "model" in body.model_fields_set):
                    if await managed_service_busy(registration_id, current["session_id"]):
                        raise ApiError("service_channel_busy", 409)
                    await db.run("""UPDATE sessions SET backend=?,model=?,codex_thread_id=NULL,
                        service_tool_signature=NULL,service_config_revision=0 WHERE session_id=? AND owner_id=?""",
                        (provider,model,current["session_id"],owner_id))
                if body.expected_revision is not None and body.expected_revision != (current["revision"] or 0):
                    raise ApiError("service_config_changed", 409)
                if "instructions" not in body.model_fields_set:
                    instructions = current["instructions"]
                runner = body.ubuntu_runner if "ubuntu_runner" in body.model_fields_set else current["ubuntu_runner"]
                if runner != current["ubuntu_runner"] and await managed_service_busy(registration_id, current["session_id"]):
                    raise ApiError("service_channel_busy", 409)
                profile_fields = {"backend", "runner_file_mode", "runner_shell_mode", "ubuntu_runner", "instructions", "skill_ids", "mcp_bindings", "display_name", "model",
                                  "mcp_connection_ref", "ledger_ref"}
                if body.model_fields_set & profile_fields:
                    skill_ids = body.skill_ids if "skill_ids" in body.model_fields_set else json.loads(current["skill_ids"] or "[]")
                    if "mcp_bindings" in body.model_fields_set:
                        fallback_ref = mcp_ref if "mcp_connection_ref" in body.model_fields_set else None
                        mcp_bindings = parse_mcp_bindings_input(body.mcp_bindings, fallback_ref)
                        mcp_ref = primary_mcp_ref(mcp_bindings, mcp_ref if "mcp_connection_ref" in body.model_fields_set else None)
                    else:
                        mcp_bindings = normalize_mcp_bindings(current["mcp_bindings"], current["mcp_connection_ref"])
                        if "mcp_connection_ref" in body.model_fields_set and len(mcp_bindings) == 1:
                            mcp_bindings = [{"id": mcp_bindings[0]["id"], "connection_ref": mcp_ref}]
                        elif "mcp_connection_ref" in body.model_fields_set:
                            for item in mcp_bindings:
                                if item["id"] == "google-sheets":
                                    item["connection_ref"] = mcp_ref
                    if body.model_fields_set & {"skill_ids", "mcp_bindings"}:
                        await validate_service_bindings(owner_id, skill_ids, mcp_bindings)
                    await save_service_profile(registration_id, body.display_name or current["display_name"], skill_ids, mcp_bindings)
                await db.run("""
                    UPDATE managed_services
                    SET backend=?, model=?, instructions=?, mcp_connection_ref=?, ledger_ref=?, enabled=?, ubuntu_runner=?, updated_at=?,
                        runner_file_mode=?,runner_shell_mode=?
                    WHERE registration_id=? AND owner_id=?
                """, (provider, model, instructions, mcp_ref, ledger_serialized, enabled, int(runner), now,
                      *body.modes_for(current),
                      registration_id, owner_id))
                await service_documents.record_history(db,owner_id,registration_id,(current["revision"] or 0)+1,
                                                       current["instructions"],instructions)
                if not enabled:
                    await db.run("""
                        UPDATE service_tasks SET status='cancelled', completed_at=?, reply=?
                        WHERE registration_id=? AND status='queued'
                    """, (now, "서비스가 일시중지되어 대기 중인 요청을 취소했습니다.", registration_id))
                await invalidate_service_cache(db, owner_id, current["service_id"])
                row = await managed_service_row(owner_id, registration_id)
                return service_view(row, codex_access=service_access(client, row), session_status=row["session_status"])

    @app.get(CHAT_SERVICES_PATH)
    async def chat_managed_services(who=Owner):
        async with db.lock:
            skills = await key_skills(who["owner_id"])
            connected = await db.all("""
                SELECT s.*, c.service_id, settings.instructions AS work_instructions, settings.revision
                FROM service_connections c
                JOIN sessions s ON s.session_id=c.session_id AND s.owner_id=c.owner_id
                LEFT JOIN connected_service_settings settings USING (connection_id)
                WHERE c.owner_id=? AND s.ephemeral=0 AND s.status!='closed'
                ORDER BY s.created_at DESC, s.session_id
            """, (who["owner_id"],))
            now = time.time()
            return {
                "data": await owner_managed_services(who["owner_id"], who),
                "connected_services": [
                    connected_service_view(row, who, now)
                    for row in connected
                ],
                "skills": [{"id": item["id"], "name": item["name"]} for item in skills["skills"]],
                "mcp_bindings": [{"id": name, "name": name} for name in sorted(service.connectors)],
            }

    def verify_runner_modes(body, who):
        if body and not can_approve_service_terminal(who) and any(
            getattr(body, field) != "ask" for field in ("runner_file_mode", "runner_shell_mode")
        ):
            raise ApiError("shell_access_required", 403)

    @app.get(CHAT_SERVICES_PATH + "/workspace-template")
    async def service_document_templates(service_id: str = "", who=Owner):
        definition = get_service_definition(service_id)
        instructions = definition.default_instructions if definition else None
        if service_id == HOUSEHOLD_LEDGER_SERVICE_ID:
            async with db.lock:
                profile = await packages.ledger_profile(db, who["owner_id"])
            instructions = profile.get("default_instructions", instructions)
        return {"documents": service_workspace.defaults("{{name}}", instructions)}

    @app.post(CHAT_SERVICES_PATH, status_code=201)
    async def chat_create_managed_service(body: ManagedServiceCreate, who=Owner):
        verify_runner_modes(body, who)
        return await create_managed_service(who["owner_id"], body)

    async def owned_managed_service(who, session_id):
        async with db.lock:
            session = await session_row(who["owner_id"], session_id)
            registration_id = session["managed_service_id"]
            if not registration_id:
                raise ApiError("service_not_found", 404)
            service_row = await managed_service_row(who["owner_id"], registration_id)
            if service_row["session_id"] != session_id:
                raise ApiError("service_config_changed", 409)
        return registration_id

    def connected_service_view(row, who, now):
        return {
            **view_session(row),
            "display_name": row["name"] or ("마루이 서비스" if row["service_id"] == "marui" else row["service_id"]),
            "service_online": marui_session_fields(row, who, now)["service_online"],
            "instructions": row["work_instructions"],
            "revision": row["revision"] or 0,
        }

    async def connected_service_row(owner_id, session_id):
        return await db.one("""
            SELECT s.*, c.service_id, settings.instructions AS work_instructions, settings.revision
            FROM sessions s JOIN service_connections c
                ON c.connection_id=s.service_connection_id AND c.session_id=s.session_id AND c.owner_id=s.owner_id
            LEFT JOIN connected_service_settings settings USING (connection_id)
            WHERE s.owner_id=? AND s.session_id=? AND s.ephemeral=0 AND s.status!='closed'
        """, (owner_id, session_id))

    @app.patch("/v1/sessions/{session_id}/service-settings")
    async def chat_update_managed_service(session_id: str, body: ManagedServiceUpdate, who=Owner):
        verify_runner_modes(body, who)
        owner_id = who["owner_id"]
        async with db.tx():
            session = await session_row(owner_id, session_id)
            if session["service_connection_id"]:
                row = await connected_service_row(owner_id, session_id)
                if row is None:
                    raise ApiError("service_config_changed", 409)
                if body.model_fields_set - {"instructions", "expected_revision"}:
                    raise ApiError("connected_service_settings_read_only", 403)
                revision = row["revision"] or 0
                if body.expected_revision is not None and body.expected_revision != revision:
                    raise ApiError("service_config_changed", 409)
                changes = body.model_dump(include={"instructions"}, exclude_unset=True)
                if changes:
                    settings=changes
                    await service_documents.persist_instructions(db,owner_id,row["service_connection_id"],True,
                        revision,row["work_instructions"],settings["instructions"],"설정")
                    await service_documents.record_history(db,owner_id,row["service_connection_id"],revision+1,
                                                           row["work_instructions"],settings["instructions"])
                    await invalidate_service_cache(db,owner_id,row["service_id"])
                    row.update(work_instructions=settings["instructions"],revision=revision+1)
                return connected_service_view(row, who, time.time())
        registration_id = await owned_managed_service(who, session_id)
        return await update_managed_service(who["owner_id"], registration_id, body)

    @app.post("/v1/sessions/{session_id}/service-pause")
    async def chat_pause_managed_service(session_id: str, who=Owner):
        registration_id = await owned_managed_service(who, session_id)
        return await pause_managed_service(who["owner_id"], registration_id)

    @app.post("/v1/sessions/{session_id}/service-resume")
    async def chat_resume_managed_service(session_id: str, body: ServiceRunnerChoice | None = None, who=Owner):
        verify_runner_modes(body, who)
        registration_id = await owned_managed_service(who, session_id)
        return await resume_managed_service(who["owner_id"], registration_id, body)

    @app.post("/v1/sessions/{session_id}/service-restart")
    async def chat_restart_managed_service(session_id: str, body: ServiceRunnerChoice | None = None, who=Owner):
        verify_runner_modes(body, who)
        registration_id = await owned_managed_service(who, session_id)
        return await restart_managed_service(who["owner_id"], registration_id, body)

    @app.delete("/v1/sessions/{session_id}/service")
    async def chat_delete_managed_service(session_id: str, who=Owner):
        registration_id = await owned_managed_service(who, session_id)
        return await delete_managed_service(who["owner_id"], registration_id)

    async def service_memory_scope(who, session_id):
        async with db.lock:
            session = await session_row(who["owner_id"], session_id)
            if session["service_connection_id"]:
                row = await connected_service_row(who["owner_id"], session_id)
                if row is None:
                    raise ApiError("service_config_changed", 409)
                return row["service_connection_id"]
        return await owned_managed_service(who, session_id)

    async def service_workspace_request(who, session_id, name=None, body=None):
        owner = who["owner_id"]
        reg = await service_memory_scope(who, session_id)
        try:
            async with db.tx():
                row = await service_workspace.registration(db, owner, reg)
                if row["session_id"] != session_id:
                    raise ApiError("service_config_changed", 409)
                if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (owner,)):
                    raise ApiError("invalid_api_key", 401)
                root = service_workspace.workspace(db, owner, row)
                if name is None:
                    return {"paths": service_workspace.names(root), "service_revision": row["revision"]}
                if body is None:
                    return service_workspace.read(root, name)
                return await service_documents.settings_save(db,owner,row,name,body)
        except ServiceMemoryError as exc:
            raise ApiError(exc.code, exc.status, exc.message) from exc

    workspace_path = "/v1/sessions/{session_id}/service-workspace"

    @app.get(workspace_path + "/documents")
    async def service_workspace_list(session_id: str, who=Owner):
        return await service_workspace_request(who, session_id)

    @app.get(workspace_path + "/documents/{name:path}")
    async def service_workspace_read(session_id: str, name: str, who=Owner):
        return await service_workspace_request(who, session_id, name)

    @app.put(workspace_path + "/documents/{name:path}")
    async def service_workspace_put(session_id: str, name: str, body: GeneralMemoryPutBody, who=Owner):
        return await service_workspace_request(who, session_id, name, body)

    @app.put(workspace_path + "/uploads/{name:path}")
    async def service_workspace_upload(session_id: str, name: str, body: DocumentPart, who=Owner):
        return await service_workspace_request(who, session_id, name, body)


    @app.post("/v1/admin/keys/{owner_id}/services/{registration_id}/pause")
    async def pause_managed_service(owner_id: str, registration_id: str, _=ConsoleAdmin):
        return await update_managed_service(owner_id, registration_id, ManagedServiceUpdate(enabled=False))

    async def apply_runner_choice(current, choice):
        if choice is None:
            return
        if choice.expected_revision is not None and choice.expected_revision != (current["revision"] or 0):
            raise ApiError("service_config_changed", 409)
        modes = choice.modes_for(current)
        if choice.ubuntu_runner == bool(current["ubuntu_runner"]) and modes == (current["runner_file_mode"], current["runner_shell_mode"]):
            return
        registration = current["registration_id"]
        if await managed_service_busy(registration, current["session_id"]):
            raise ApiError("service_channel_busy", 409)
        await db.run("UPDATE managed_services SET ubuntu_runner=?,runner_file_mode=?,runner_shell_mode=? WHERE registration_id=?",
                     (int(choice.ubuntu_runner), *modes, registration))
        await db.run("""INSERT INTO managed_service_profiles(registration_id,revision) VALUES (?,1)
                        ON CONFLICT(registration_id) DO UPDATE SET revision=revision+1""", (registration,))
        await invalidate_service_cache(db, current["owner_id"], current["service_id"])

    @app.post("/v1/admin/keys/{owner_id}/services/{registration_id}/resume")
    async def resume_managed_service(owner_id: str, registration_id: str, body: ServiceRunnerChoice | None = None, _=ConsoleAdmin):
        async with service.session_lock("managed-service-reg:" + registration_id):
            async with db.lock:
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                require_backend(client, current["backend"])
            definition = get_service_definition(current["service_id"])
            now = time.time()
            async with db.tx():
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                require_backend(client, current["backend"])
                await apply_runner_choice(current, body)
                sid = current["session_id"]
                if not sid or current["session_status"] == "closed":
                    label = current.get("display_name") or (definition.display_name if definition else current["service_id"])
                    spec = ServiceSessionSpec(
                        backend=current["backend"],
                        name=f"{label} 서비스",
                        model=current["model"], instructions=current["instructions"], ttl_seconds=604800,
                    )
                    sid = await new_session(owner_id, spec, current["model"], managed_service_id=registration_id)
                await db.run("""
                    UPDATE managed_services SET enabled=1, session_id=?, updated_at=?
                    WHERE registration_id=? AND owner_id=?
                """, (sid, now, registration_id, owner_id))
                row = await managed_service_row(owner_id, registration_id)
                return service_view(row, codex_access=service_access(client, row), session_status=row["session_status"])

    @app.post("/v1/admin/keys/{owner_id}/services/{registration_id}/restart")
    async def restart_managed_service(owner_id: str, registration_id: str, body: ServiceRunnerChoice | None = None, _=ConsoleAdmin):
        async with service.session_lock("managed-service-reg:" + registration_id):
            async with db.lock:
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                require_backend(client, current["backend"])
                old_id = current["session_id"]
                if await managed_service_busy(registration_id, old_id):
                    raise ApiError("service_channel_busy", 409)
                old_session = await db.one("SELECT * FROM sessions WHERE session_id=?", (old_id,)) if old_id else None
            definition = get_service_definition(current["service_id"])
            model = await resolve_managed_model(current["model"], current["backend"])
            label = current.get("display_name") or (definition.display_name if definition else current["service_id"])
            spec = ServiceSessionSpec(
                backend=current["backend"],
                name=f"{label} 서비스",
                model=model, instructions=current["instructions"], ttl_seconds=604800,
            )
            now = time.time()
            async with db.tx():
                client = await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                require_backend(client, current["backend"])
                old_id = current["session_id"]
                if await managed_service_busy(registration_id, old_id):
                    raise ApiError("service_channel_busy", 409)
                await apply_runner_choice(current, body)
                new_id = await new_session(owner_id, spec, model, managed_service_id=registration_id)
                if old_id:
                    await db.run("UPDATE sessions SET status='closed', updated_at=? WHERE session_id=?", (now, old_id))
                await db.run(
                    "UPDATE managed_services SET session_id=?, model=?, updated_at=? WHERE registration_id=? AND owner_id=?",
                    (new_id, model, now, registration_id, owner_id),
                )
                row = await managed_service_row(owner_id, registration_id)
                result = service_view(row, codex_access=service_access(client, row), session_status=row["session_status"])
            if old_session:
                await dispose_replaced_session(old_session, client, delete=False)
            return result

    @app.delete("/v1/admin/keys/{owner_id}/services/{registration_id}")
    async def delete_managed_service(owner_id: str, registration_id: str, _=ConsoleAdmin):
        async with service.session_lock("managed-service-reg:" + registration_id):
            async with db.tx():
                await target_client_row(owner_id)
                current = await managed_service_row(owner_id, registration_id)
                if await managed_service_busy(registration_id, current["session_id"]):
                    raise ApiError("service_channel_busy", 409)
                old_id = current["session_id"]
                if old_id:
                    await db.run("UPDATE sessions SET status='closed', updated_at=? WHERE session_id=?", (time.time(), old_id))
                await db.run("DELETE FROM managed_services WHERE registration_id=? AND owner_id=?", (registration_id, owner_id))
                await invalidate_service_cache(db, owner_id, current["service_id"])
            await db.run("DELETE FROM markdown_versions WHERE owner_id=? AND scope=?",(owner_id,registration_id))
            service.memory.purge_service(owner_id, registration_id)
            return {"registration_id": registration_id, "status": "deleted"}

            raise ApiError(exc.code, exc.status, exc.message) from exc

    @app.get("/v1/services/tasks/{task_id}/activity")
    async def task_activity(task_id: str, after: int = Query(0, ge=0), who=Owner):
        owner = who["owner_id"]
        async with db.lock:
            if not await db.one("SELECT 1 FROM service_tasks WHERE task_id=? AND owner_id=? AND service_id='terminal'",
                                (task_id, owner)):
                raise ApiError("service_task_not_found", 404)

        async def follow():
            cursor = after
            heartbeat = time.monotonic() + SSE_HEARTBEAT
            while True:
                async with db.lock:
                    task = await db.one("SELECT t.status FROM service_tasks t JOIN clients c USING(owner_id) "
                                        "WHERE t.task_id=? AND t.owner_id=? AND c.enabled=1", (task_id, owner))
                    rows = await terminal_activity(db, task_id, cursor) if task else []
                for row in rows:
                    cursor = row["id"]
                    yield f"id: {cursor}\nevent: terminal.activity\ndata: {encoded(row)}\n\n"
                if not task or task["status"] not in {"queued", "running"}:
                    return
                if time.monotonic() >= heartbeat:
                    yield ": heartbeat\n\n"
                    heartbeat = time.monotonic() + SSE_HEARTBEAT
                await asyncio.sleep(0.3)

        return StreamingResponse(follow(), media_type="text/event-stream",
                                 headers={"Cache-Control":"no-store", "X-Accel-Buffering":"no"})

    async def service_progress(task_id, source_session_id):
        # Only project fixed stage codes. Internal event payloads can contain private content.
        event = await db.one("""
            SELECT e.event_type, CASE WHEN e.event_type='turn.progress'
                THEN json_extract(e.payload, '$.stage') END AS stage
            FROM service_tasks m JOIN turns t ON t.service_task_id=m.task_id
            JOIN sessions s ON s.session_id=t.session_id AND s.owner_id=m.owner_id
            JOIN events e ON e.turn_id=t.turn_id
            WHERE m.task_id=? AND m.source_session_id=? AND m.status='running'
              AND t.session_id=m.service_session_id AND t.status='running'
              AND e.event_type IN ('turn.progress','message.delta')
            ORDER BY e.sequence DESC LIMIT 1
        """, (task_id, source_session_id))
        if event:
            if event["event_type"] == "message.delta":
                return "writing"
            if event["stage"] in {"model_wait", "tool", "web", "tool_returned", "retry", "error"}:
                return event["stage"]
        return "running"

    async def request_token_totals(root_turn_id, task_id=None):
        if root_turn_id:
            rows = await db.all("""
                WITH base(id) AS (
                    SELECT ?
                    UNION ALL
                    SELECT part_turn_id FROM service_batch_parts WHERE batch_turn_id=?
                ),
                related(id) AS (
                    SELECT id FROM base
                    UNION
                    SELECT t.turn_id FROM turns t
                    JOIN service_tasks m ON m.task_id=t.service_task_id
                    WHERE m.source_turn_id IN (SELECT id FROM base)
                )
                SELECT t.usage,s.model FROM turns t JOIN sessions s USING(session_id) WHERE t.turn_id IN (SELECT id FROM related) AND t.usage IS NOT NULL
            """, (root_turn_id, root_turn_id))
        elif task_id:
            rows = await db.all(
                "SELECT t.usage,s.model FROM turns t JOIN sessions s USING(session_id) WHERE t.service_task_id=? AND t.usage IS NOT NULL", (task_id,),
            )
        else:
            return None
        usages = []
        for entry in rows:
            try:
                usages.append(json.loads(entry["usage"]))
            except (TypeError, ValueError):
                pass
        totals = usage_meter.request_totals(usages)
        if totals:
            return {"token_totals": totals, "token_details": usage_meter.request_details(usages, [r["model"] for r in rows])}

    @app.get("/v1/services/tasks/{task_id}")
    async def get_service_task(task_id: str, who=Owner):
        async with db.lock:
            row = await db.one(
                """SELECT t.*, p.display_name FROM service_tasks t
                   LEFT JOIN managed_service_profiles p ON p.registration_id=t.registration_id
                   WHERE t.task_id=? AND t.owner_id=?""",
                (task_id, who["owner_id"]),
            )
            approval_details = ({"activity": await terminal_activity(db, task_id)}
                                if row and row["service_id"] == "terminal" else {})
            attachments = await artifact_references(db, row["source_session_id"], row["source_turn_id"]) if row else []
            if row:
                approval_details["reports"] = await task_progress.snapshot(db, row["source_turn_id"])
                if history := await work_history.snapshot(db, row["source_turn_id"]):
                    approval_details["work_history"] = history
                if totals := await request_token_totals(row["source_turn_id"], row["task_id"]):
                    approval_details.update(totals)
            if row and row["status"] == "completed":
                approval_details["expired_vault_reviews"] = await vault.expired_cards(db,row["source_turn_id"])
            if row and row["status"] == "running":
                approval_details["stage"] = await service_progress(task_id, row["source_session_id"])
                internal = await db.one(
                    """SELECT turn_id, session_id FROM turns WHERE service_task_id=?
                       AND status='running' AND cancel_requested=0""", (task_id,),
                )
                scopes = []
                if can_approve_service_terminal(who):
                    scopes.append("service_terminal")
                if can_approve_general_tools(who):
                    scopes.append("general")
                if internal and (pending := service.approvals.pending_for(internal["turn_id"], scopes=scopes)):
                    approval_details.update(approval_turn=internal, approvals=pending)
        if row is None:
            raise ApiError("service_task_not_found", 404)
        parsed_result = json.loads(row["result_json"]) if row.get("result_json") else None
        defn = get_service_definition(row["service_id"])
        return {
            "task_id": row["task_id"],
            "registration_id": row["registration_id"],
            "service_id": row["service_id"],
            "display_name": row.get("display_name") or (defn.display_name if defn else row["service_id"]),
            "source_session_id": row["source_session_id"],
            "source_turn_id": row["source_turn_id"],
            "request": row["message"],
            "status": row["status"],
            "awaiting_confirmation": row["status"] == "awaiting_confirmation",
            "reply": row["reply"],
            "result": parsed_result,
            "created_at": utc(row["created_at"]),
            "started_at": utc(row["started_at"]),
            "completed_at": utc(row["completed_at"]),
            **({"attachments": attachments} if attachments else {}),
            **approval_details,
        }

    async def session_row(owner, session_id):
        result = await db.one(
            """SELECT s.*, COALESCE(c.service_id, m.service_id) AS service_id,
                      m.enabled AS managed_enabled, m.mcp_connection_ref AS managed_mcp_ref,
                      m.ledger_ref AS managed_ledger_ref, p.mcp_bindings AS managed_mcp_bindings
               FROM sessions s
               LEFT JOIN service_connections c ON c.connection_id=s.service_connection_id
               LEFT JOIN managed_services m ON m.registration_id=s.managed_service_id
               LEFT JOIN managed_service_profiles p ON p.registration_id=m.registration_id
               WHERE s.session_id=? AND s.owner_id=? AND s.ephemeral=0""",
            (session_id, owner),
        )
        if not result:
            raise ApiError("session_not_found", 404)
        return result

    async def session_row_for_member(owner, session_id):
        from . import friends as friends_mod
        shared = await friends_mod.shared_membership(db, owner, session_id)
        if shared:
            result = await db.one(
                """SELECT s.*, COALESCE(c.service_id, m.service_id) AS service_id,
                          m.enabled AS managed_enabled, m.mcp_connection_ref AS managed_mcp_ref,
                          m.ledger_ref AS managed_ledger_ref, p.mcp_bindings AS managed_mcp_bindings
                   FROM sessions s
                   LEFT JOIN service_connections c ON c.connection_id=s.service_connection_id
                   LEFT JOIN managed_services m ON m.registration_id=s.managed_service_id
                   LEFT JOIN managed_service_profiles p ON p.registration_id=m.registration_id
                   WHERE s.session_id=? AND s.ephemeral=0""",
                (session_id,),
            )
            if not result:
                raise ApiError("session_not_found", 404)
            return result, shared
        return await session_row(owner, session_id), None

    async def turn_row(session_id, turn_id):
        result = await db.one("SELECT * FROM turns WHERE session_id=? AND turn_id=?", (session_id, turn_id))
        if not result:
            raise ApiError("turn_not_found", 404)
        return result

    async def current_turn(result, viewer_owner=None):
        metric = await db.one("""SELECT (SELECT timings FROM metrics WHERE turn_id=?) AS timings,
            (SELECT answer_start FROM reply_boundaries WHERE turn_id=?) AS answer_start,
            (SELECT model FROM sessions WHERE session_id=?) AS model""",
            (result["turn_id"], result["turn_id"], result["session_id"]))
        item = view_turn(result, json.loads(metric["timings"]) if metric["timings"] else None)
        if result.get("sender_owner_id"):
            item["sender_owner_id"] = result["sender_owner_id"]
            item["sender_name"] = result.get("sender_name") or "사용자"
            if viewer_owner is not None:
                item["is_self"] = result["sender_owner_id"] == viewer_owner
        if result.get("human_only"):
            item["human_only"] = True
            item["message"] = None
        start = metric["answer_start"]
        if start and item["message"] and item["message"]["content"] == result["output"] and start < len(result["output"]):
            item["message"]["progress"] = result["output"][:start]
        # Resolve only same-owner origins. Original artifact routes retain their
        # channel checks and interactive state, without copying executable data.
        media_sid, media_tid = result["session_id"], result["turn_id"]
        delivery = await db.one("""SELECT src.session_id,orig.turn_id FROM schedule_results r
            JOIN sessions dst ON dst.session_id=?
            LEFT JOIN sessions src ON src.session_id=r.source_session_id AND src.owner_id=dst.owner_id
            LEFT JOIN turns orig ON orig.turn_id=r.source_turn_id AND orig.session_id=src.session_id
            WHERE r.turn_id=?""", (media_sid, media_tid))
        if delivery:
            item["schedule_result"] = {"source_session_id": delivery["session_id"]}
            if delivery["turn_id"] and not await db.one("SELECT 1 FROM automation_spaces WHERE session_id=?",(media_sid,)):
                media_sid, media_tid = delivery["session_id"], delivery["turn_id"]
        if item["message"] is not None:
            images = await db.all("SELECT position, mime FROM reply_images WHERE turn_id=? ORDER BY position", (media_tid,))
            if images:
                item["message"]["images"] = [reply_reference(media_sid, media_tid, image["position"], image["mime"])
                                             for image in images]
        if result.get("marui_auto_route"):
            forwarded = await db.one("""
                SELECT r.*, c.service_id, s.service_connection_id AS connection_id
                FROM marui_requests r JOIN sessions s USING (session_id)
                LEFT JOIN service_connections c ON c.connection_id=s.service_connection_id
                WHERE r.source_turn_id=?
            """, (result["turn_id"],))
            if forwarded:
                route = result_view(forwarded, time.time())
                item["marui_forward"] = {
                    "session_id": forwarded["session_id"], "request_id": route["request_id"],
                    "status": route["status"], "request": forwarded["message"], "completed_at": route["completed_at"],
                    "service_id": forwarded["service_id"] or "marui", "connection_id": forwarded["connection_id"],
                }
                if route["reply"]:
                    item["message"] = chat_plan.assistant_message(route["reply"])
        svc_task = await db.one(
            """SELECT t.*, p.display_name FROM service_tasks t
               LEFT JOIN managed_service_profiles p ON p.registration_id=t.registration_id
               WHERE t.source_turn_id=?""",
            (result["turn_id"],),
        )
        if svc_task:
            parsed_result = json.loads(svc_task["result_json"]) if svc_task.get("result_json") else None
            defn = get_service_definition(svc_task["service_id"])
            item["service_forward"] = {
                "task_id": svc_task["task_id"],
                "created_at": item["created_at"],
                "activity": await terminal_activity(db, svc_task["task_id"]),
                "registration_id": svc_task["registration_id"],
                "service_id": svc_task["service_id"],
                "display_name": svc_task.get("display_name") or (defn.display_name if defn else svc_task["service_id"]),
                "status": svc_task["status"], "request": svc_task["message"],
                "awaiting_confirmation": svc_task["status"] == "awaiting_confirmation",
                "completed_at": utc(svc_task["completed_at"]),
                "result": parsed_result,
            }
            if svc_task["reply"]:
                item["message"] = chat_plan.assistant_message(svc_task["reply"])
        if item["message"] is not None:
            attachments = await artifact_references(db, media_sid, media_tid)
            if attachments:
                item["message"]["attachments"] = attachments
        plan = await db.one("SELECT * FROM chat_plans WHERE turn_id=?", (result["turn_id"],))
        if plan and result["status"] not in {"failed","unknown","timed_out","cancelled"}:
            tasks = json.loads(plan["tasks"])
            phase = plan["phase"]
            config = json.loads(result["service_route_config"] or "[]")
            labels = {e["service_id"]: e.get("display_name", e["service_id"]) for e in config}
            labels["general"] = "일반 대화"
            state = {"phase": phase, "revision": plan["revision"], "approvals": []}
            rows = await chat_plan.results(db, result["turn_id"], time.time())
            recovery = await db.one("SELECT history FROM plan_recovery WHERE turn_id=?",(result["turn_id"],))
            if recovery:
                state["changes"] = json.loads(recovery["history"])
                state["reviewing"] = bool(await db.one("""SELECT 1 FROM service_batch_parts b
                    JOIN turns t ON t.turn_id=b.part_turn_id WHERE batch_turn_id=? AND position<0
                    AND t.status IN ('queued','running')""",(result["turn_id"],)))
                state["amendment"] = phase=="approval" and bool(state["changes"])
            state["step_statuses"] = [r["status"] for r in rows if r["position"] < len(tasks)]
            state["deliveries"] = [
                {"service_id": r["service_id"], "display_name": r["display_name"], "status": r["status"],
                 "task_id": r["task_id"], "activity": await terminal_activity(db, r["task_id"]),
                 "request": r["managed_request"] if r["task_id"] else r["message"]}
                for r in rows if r["task_id"] or r["request_id"]
            ]
            if phase in {"approval", "planning"}:
                lines = ["계획 중…" if phase == "planning" else "계획 완료 · 승인 대기"]
                if phase == "approval" and plan["preview"]:
                    lines.append(plan["preview"])
                elif phase == "approval":
                    for i,t in enumerate(tasks,1):
                        after = ", ".join(map(str,t["after"]))
                        approach = t.get("approach") or t["request"]  # Plans stored before approach was introduced.
                        lines.append(f"{i}. {labels.get(t['service_id'],t['service_id'])} — {approach}" +
                                     (f" ({after}번 이후)" if after else ""))
                item["message"] = {"role":"assistant","content":"\n\n".join(lines)}
            elif phase in {"executing","summarizing","summary_failed"}:
                parts = [r for r in rows if r["position"] < len(tasks)]
                done = [r for r in parts if r["status"] not in {"queued","running"}]
                heading = {"summarizing":"결과 정리 중…","summary_failed":"결과 정리에 실패했습니다."}.get(
                    phase, f"계획완료\n실행중 ({len(done)}/{len(tasks)})")
                active = [tasks[r["position"]].get("title") for r in parts if r["status"] == "running"]
                state["active_titles"] = [title for title in active if title]
                state["total_steps"] = len(tasks)
                if phase == "executing":
                    heading += "".join(f"\n- {title}" for title in active if title)
                previews = [r["display_name"] + " · " + (r["output"] or r["error"] or r["status"]) for r in done]
                item["message"] = {"role":"assistant", "content":"\n\n".join([heading,*previews]),
                                   **({"attachments":attachments} if attachments else {})}
                state["running_steps"] = 0
                for part in parts:
                    if part["status"] != "running":
                        continue
                    internal = await db.one("SELECT session_id,turn_id FROM turns WHERE service_task_id=? AND status='running'",
                                            (part["task_id"],)) if part["task_id"] else {"session_id":result["session_id"],"turn_id":part["part_turn_id"]}
                    scopes = ("service_terminal", "general") if part["task_id"] else ("general", "general_other")
                    if internal and (pending := service.approvals.pending_for(internal["turn_id"], scopes=scopes)):
                        state["approvals"].append({"approval_turn":internal,"approvals":pending})
                    else:
                        state["running_steps"] += 1
            # Planning and the final summary can also consume a full slice.
            if phase in ("planning", "summarizing"):
                targets = [result["turn_id"]] if phase == "planning" else [
                    r["part_turn_id"] for r in rows if r["position"] >= len(tasks)]
                for tid in targets:
                    if pending := service.approvals.pending_for(tid, scopes=()):
                        state["approvals"].append({"approval_turn": {"session_id": result["session_id"],
                            "turn_id": tid}, "approvals": pending})
            item["plan"] = state
        elif (batch := await batch_view(db, result["turn_id"], time.time())) is not None:
            item["message"] = {**(item["message"] or {}), "role": "assistant", "content": batch.pop("content")}
            for part in batch["parts"]:
                files = await artifact_references(db, result["session_id"], part.pop("part_turn_id"))
                if files:
                    item["message"].setdefault("attachments", []).extend(files)
            item["service_batch"] = batch
        if history := await work_history.snapshot(db, result["turn_id"]):
            item["work_history"] = history
        reports = await task_progress.snapshot(db, result["turn_id"])
        if reports:
            item["reports"] = reports
            if svc_task:
                item["service_forward"]["reports"] = reports
        if item.get("plan"):
            deliveries = item["plan"]["deliveries"]
        elif item.get("service_batch"):
            deliveries = item["service_batch"]["parts"]
        else:
            deliveries = [item["service_forward"]] if svc_task else []
        for delivery in deliveries:
            if delivery.get("task_id") and delivery["status"] == "running":
                delivery["stage"] = await service_progress(delivery["task_id"], result["session_id"])
        message = item["message"] or {}
        if item["status"] == "completed" and not (message.get("content") or "").strip() and not (message.get("images") or message.get("attachments")):
            item.update(status="failed", error="empty_response", message=None)
        notices = await db.all("SELECT code FROM turn_notices WHERE turn_id=? ORDER BY rowid", (media_tid,))
        if plan:
            # The original turn can finish before its children. Project verified memory
            # receipts on reload without replaying writes or appending events after completion.
            notices += await db.all("""
                SELECT COALESCE(n.code, t.error) AS code FROM service_batch_parts b
                JOIN turns t ON t.turn_id=b.part_turn_id AND t.session_id=?
                LEFT JOIN turn_notices n ON n.turn_id=t.turn_id AND (n.code GLOB 'general_*' OR n.code GLOB 'library_edit:*')
                WHERE b.batch_turn_id=? AND b.service_id IN ('general','summary')
                  AND (n.code IS NOT NULL OR t.error='general_memory_write_failed')
            """, (result["session_id"], result["turn_id"]))
        if notices:
            item["notices"] = list(dict.fromkeys(notice["code"] for notice in notices))
        if ("schedule_result" not in item and item["status"]=="completed" and
                ("approval_timed_out" in item.get("notices",[]) or svc_task or plan or item.get("service_batch"))):
            if cards := await vault.expired_cards(db, result["turn_id"]):
                item["expired_vault_reviews"] = cards
        if result.get("superseded_by_turn_id"):
            item["superseded_by_turn_id"] = result["superseded_by_turn_id"]
        cards=await db.all("""WITH source(id) AS (
            SELECT ? UNION ALL SELECT part_turn_id FROM service_batch_parts WHERE batch_turn_id=?),
            links AS (
              SELECT turn_id,0 AS pos,schedule_id FROM automation_cards WHERE turn_id IN source
              UNION ALL SELECT turn_id,position,schedule_id FROM automation_extra_cards WHERE turn_id IN source)
            SELECT q.* FROM links a JOIN schedules q USING(schedule_id)
            WHERE q.session_id=? AND q.status IN ('active','paused')
            ORDER BY a.turn_id,a.pos""",(result["turn_id"],result["turn_id"],result["session_id"]))
        if cards:
            item["schedule"]=schedules.view(cards[0])
            if len(cards)>1:
                item["schedules"]=[schedules.view(card) for card in cards]
        if run:=await db.one("SELECT * FROM tool_optimizations WHERE turn_id=?",(result["turn_id"],)):
            item["optimization"]=tool_optimization.view(run)
        if event:=await scheduled_tools.card(db,result["turn_id"]):
            item["tool_schedule"]=event
        if svc_task or plan or item.get("service_batch"):
            summary = await request_token_totals(result["turn_id"])
            if summary:
                item.update(summary)
                if svc_task:
                    item["service_forward"].update(summary)
        elif totals := usage_meter.request_totals([item["usage"]]):
            item["token_totals"] = totals
            item["token_details"] = usage_meter.request_details([item["usage"]], [metric["model"]])
        return item

    async def busy(session_id):
        return await db.one(
            "SELECT 1 FROM turns WHERE session_id=? AND status IN ('queued','running')", (session_id,),
        )

    def idempotent(request, body):
        key = request.headers.get("idempotency-key")
        if key is None:
            return None
        if not key.isascii() or not 1 <= len(key) <= 128 or not key.isprintable():
            raise ApiError("invalid_idempotency_key", 400)
        fields = body.model_dump(mode="json")
        if isinstance(body, Chat):
            if not body.show_intent:
                fields.pop("show_intent")
            if body.intent_parent is None:
                fields.pop("intent_parent")
            if body.reply_to_clarification is None:
                fields.pop("reply_to_clarification")
            if not body.plan_mode:
                fields.pop("plan_mode", None)
            if not body.keep_original:
                fields.pop("keep_original")
            if not body.attachments:
                fields.pop("attachments")
            else:
                for item in fields["attachments"]:
                    if item.get("source_size") is None:
                        item.pop("source_size", None)
                    if not item.get("frame_sizes"):
                        item.pop("frame_sizes", None)
                    if item.get("binary_size") is None:
                        item.pop("binary_size",None)
                if getattr(request.state,"binary_digest",None):
                    fields["binary_digest"] = request.state.binary_digest
            if body.marui_auto_route is None:
                fields.pop("marui_auto_route")
        if isinstance(body, Create) and body.backend == "codex":
            fields.pop("backend")
        return (request.url.path, key, digest(encoded(fields)))

    async def previous(owner, idem):
        if idem is None:
            return None
        route, key, body_hash = idem
        result = await db.one(
            "SELECT * FROM idempotency WHERE owner_id=? AND route=? AND key=? AND expiry>?",
            (owner, route, key, time.time()),
        )
        if result and result["body_hash"] != body_hash:
            raise ApiError("idempotency_conflict", 409)
        return result["result_reference"] if result else None

    async def remember(owner, idem, ref):
        if idem:
            await db.run("INSERT OR REPLACE INTO idempotency VALUES (?,?,?,?,?,?)", (owner, *idem, ref, time.time() + RETENTION))

    async def new_session(owner, spec, model, *, parent=None, thread=None, agent_session=None, ephemeral=False,
                          connection_id=None, managed_service_id=None, general_memory_tools=0):
        if not await db.one("SELECT 1 FROM clients WHERE owner_id=? AND enabled=1", (owner,)):
            raise ApiError("invalid_api_key", 401)
        sid = uid("sess")
        now = time.time()
        await db.run("""
            INSERT INTO sessions(session_id, owner_id, codex_thread_id, parent_session_id, model, reasoning_effort,
                name, instructions, status, created_at, updated_at, last_used_at, ttl_seconds, ephemeral,
                backend, antigravity_session_id, service_connection_id, managed_service_id, general_memory_tools)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (sid, owner, thread, parent, model, spec.reasoning_effort, spec.name, spec.instructions,
             "active", now, now, now, spec.ttl_seconds, int(ephemeral), spec.backend, agent_session,
             connection_id, managed_service_id, int(general_memory_tools)),
        )
        return sid

    async def queue(request, sid, message, marui_request_id=None, marui_policy=None, service_route_config=None, urgent=False):
        outstanding = await db.one("SELECT COUNT(*) AS n FROM turns WHERE status='queued'")
        if outstanding["n"] >= MAX_QUEUE:
            raise ApiError("queue_full", 429)
        tid = uid("turn")
        result = {"turn_id": tid, "session_id": sid, "request_id": request.state.request_id}
        await db.run("""
            INSERT INTO turns(turn_id, session_id, status, request_id, input, created_at, marui_request_id,
                              marui_auto_route, marui_policy, service_route_config, urgent)
            VALUES (?,?,'queued',?,?,?,?,?,?,?,?)""",
            (tid, sid, result["request_id"], encoded(message), time.time(), marui_request_id,
             int(marui_policy is not None), marui_policy, service_route_config, int(bool(urgent))),
        )
        await db.event(result, "turn.queued", request_id=result["request_id"])
        return tid

    async def events(sid, tid, cursor=0, work=None, device=None):
        heartbeat = time.monotonic() + SSE_HEARTBEAT
        while True:
            async with db.lock:
                turn = await db.one("SELECT status FROM turns WHERE session_id=? AND turn_id=?", (sid, tid))
                if not turn:
                    return
                if device is not None and await db.one(
                        "SELECT 1 FROM mobile_sessions WHERE session_id=? AND device<>?",(sid,device)):
                    return
                rows = await db.all(
                    "SELECT * FROM events WHERE turn_id=? AND sequence>? ORDER BY sequence LIMIT 64", (tid, cursor),
                )
                jobs = None
                if work and turn["status"] not in TERMINAL and len(rows) < 64:
                    jobs = await work.changed(db, sid, tid)
            for row in rows:
                cursor = row["sequence"]
                yield row
            if device and (channel := service.mobile_channels.get(tid)):
                if channel.session == sid and (call := channel.next_event(device)):
                    yield {"event_type":"mobile.call", "payload":encoded(call)}
            if work and work.history:
                yield {"event_type": "work.history", "payload": encoded(work.history)}
                work.history = None
            if jobs is not None:
                yield {"event_type": "work.jobs", "payload": encoded({"jobs": jobs})}
            if not rows and turn["status"] in TERMINAL:
                return
            if time.monotonic() >= heartbeat:
                yield None
                heartbeat = time.monotonic() + SSE_HEARTBEAT
            if not rows:
                await asyncio.sleep(0.12)

    async def session_stream(sid, tid, cursor=0, work=None, device=""):
        async for row in events(sid, tid, cursor, work, device):
            if row and row["event_type"] in ("work.jobs", "work.history", "mobile.call"):
                yield f"event: {row['event_type']}\ndata: {row['payload']}\n\n"
            elif row:
                yield f"id: {row['sequence']}\nevent: {row['event_type']}\ndata: {row['payload']}\n\n"
            else:
                yield ": heartbeat\n\n"

    def streaming(source, tid):
        return StreamingResponse(source, media_type="text/event-stream", headers={
            "Cache-Control": "no-cache, no-transform", "X-Accel-Buffering": "no", "X-Turn-ID": tid,
        })

    async def wait_turn(sid, tid):
        async for _ in events(sid, tid):
            pass
        async with db.lock:
            result = await turn_row(sid, tid)
            if result["status"] != "completed":
                raise ApiError(result["error"] or result["status"], result["error_status"] or 502)
            return result, await current_turn(result)

    @app.get("/health")
    async def health():
        return {"status": "ok"}

    @app.get(android_updates.UPDATE_INFO_PATH, include_in_schema=False)
    async def android_update_info():
        loaded = android_updates.load_release(db.path)
        payload = loaded[0] if loaded is not None else {"available": False}
        return JSONResponse(payload, headers={"Cache-Control": "no-store"})

    @app.get(android_updates.APK_DOWNLOAD_PATH, include_in_schema=False)
    async def android_update_apk():
        loaded = android_updates.load_release(db.path)
        if loaded is None:
            raise ApiError("android_release_not_found", 404)
        info, apk_path = loaded
        return FileResponse(
            apk_path,
            media_type="application/vnd.android.package-archive",
            filename=info["apk_filename"],
            headers={
                "Cache-Control": "no-store",
                "X-APK-SHA256": info["sha256"],
            },
        )

    @app.get("/ready")
    async def ready(who=Owner):
        async with db.lock:
            await db.one("SELECT 1")
        if who["codex_access"]:
            await codex.ready()
        elif who["claude_access"] and not antigravity.allowed(who["owner_id"], who["antigravity_access"]):
            status = await service.backends.status("claude", owner=who["owner_id"])
            if not status["ready"]:
                raise ApiError(status["reason"], 503)
        else:
            require_backend(who, "antigravity")
            await antigravity.connect()
        return {"status": "ready"}

    from .backend_usage import Usage
    usage = Usage(service.backends)

    def allowed_providers(who):
        return (["codex"] if who["codex_access"] else []) + (
            ["antigravity"] if antigravity.allowed(who["owner_id"], who["antigravity_access"]) else []) + (
            ["claude"] if who["claude_access"] else [])

    @app.get("/v1/backend-usage")
    async def backend_usage(who=Owner):
        results = await asyncio.gather(*(usage.read(key, who["owner_id"]) for key in allowed_providers(who)))
        return {"data": results}

    @app.get("/v1/capabilities")
    async def capabilities(who=Owner):
        return {
            "version": VERSION, "codex_version": CODEX_VERSION,
            "agent_backends": allowed_providers(who),
            "features": {"session_chat": True, "stream": True, "event_replay": True, "fork": True,
                         "include_usage": True, "tools": False, "images": False, "codex_exec": False,
                         "tool_approvals": True,
                         "marui_execution": bool(who["marui_execution"]), "service_channels": True,
                         "live_inference_enabled": codex.live, "openai_multimessage_history": False},
            "openai_text_roles": [["user"], ["system", "user"], ["developer", "user"]],
            "limits": {"concurrent_turns": MAX_TURNS, "queue_size": MAX_QUEUE, "events_retention_seconds": RETENTION},
        }

    @app.get("/openapi.json", include_in_schema=False)
    async def openapi(_=Owner):
        return app.openapi()

    @app.get("/v1/models")
    async def models(details: bool = False, who=Owner):
        catalog = []
        for model in await codex.models() if who["codex_access"] else []:
            model_id = model.get("model") or model["id"]
            item = {"id": model_id, "object": "model", "created": 0, "owned_by": "openai"}
            if details:
                item.update(
                    name=model.get("displayName") or model_id,
                    default=bool(model.get("isDefault")),
                    reasoning_efforts=[level["reasoningEffort"] for level in model.get("supportedReasoningEfforts", [])],
                    default_reasoning_effort=model.get("defaultReasoningEffort"),
                    image_input="image" in model.get("inputModalities", ["text", "image"]),
                )
            catalog.append(item)
        if who["claude_access"] and not details:
            catalog.extend({"id": "claude-"+name, "object": "model", "created": 0, "owned_by": "anthropic"}
                           for name in claude_models)
        return {"object": "list", "data": catalog}

    @app.post("/v1/tts", response_class=Response, responses={200: {"content": {"audio/mpeg": {
        "schema": {"type": "string", "format": "binary"},
    }}}})
    async def synthesize_tts(body: TtsRequest, _=Owner):
        speech = body.text.strip()
        if not speech or sum(not char.isspace() for char in speech) > 2000:
            raise ApiError("validation_error", 422, "text must contain 1 to 2000 non-whitespace characters", "body.text")

        voice = body.voice.strip()
        if voice not in TTS_VOICES:
            voice = TTS_DEFAULT_VOICE
        rate = body.rate.strip() or "+0%"
        if TTS_RATE.fullmatch(rate) is None:
            raise ApiError("validation_error", 422, "invalid rate format (expected e.g. +0% or -15%)", "body.rate")

        audio = bytearray()
        try:
            async with asyncio.timeout(TTS_TIMEOUT):
                stream = edge_tts.Communicate(speech, voice=voice, rate=rate).stream()
                async for chunk in stream:
                    if chunk["type"] == "audio":
                        audio.extend(chunk["data"])
        except TimeoutError as exc:
            raise ApiError("tts_timeout", 503, "TTS synthesis timed out") from exc
        except NoAudioReceived as exc:
            raise ApiError("tts_empty_audio", 502, "TTS returned empty audio") from exc
        except (ClientError, EdgeTTSException) as exc:
            raise ApiError("tts_upstream_error", 502, "TTS synthesis failed") from exc

        if not audio:
            raise ApiError("tts_empty_audio", 502, "TTS returned empty audio")
        return Response(bytes(audio), media_type="audio/mpeg", headers={"Cache-Control": "no-store"})

    from .claude_chat import EFFORTS
    claude_models = {"sonnet": "Sonnet", "opus": "Opus", "haiku": "Haiku"}

    @app.get("/v1/claude/models")
    async def claude_catalog(who=Owner):
        require_backend(who, "claude")
        status = await service.backends.status("claude", owner=who["owner_id"])
        return {"data": [{"id": key, "name": name, "default": key == "sonnet",
                          "reasoning_efforts": EFFORTS[key], "image_input": True}
                         for key, name in claude_models.items()], **status}

    @app.get("/v1/antigravity/models")
    async def antigravity_models(details: bool = False, who=Owner):
        antigravity.require_owner(who["owner_id"], who["antigravity_access"])
        sid, options = await antigravity.open()
        try:
            model = next((option for option in options if option["category"] == "model"), None)
            if not model or not model["choices"]:
                raise ApiError("antigravity_models_unavailable", 503)
            result = {"data": model["choices"], "default": model["current_value"]}
            if details:
                result["reasoning"] = next((item for item in options if item["category"] == "reasoning"), None)
                result["image_input"] = antigravity.image_input
            return result
        finally:
            await antigravity.close(sid)

    @asynccontextmanager
    async def allocate_session(who, body, *, default_medium=False):
        require_backend(who, body.backend)
        if body.backend == "claude":
            model = "sonnet" if body.model in ("claude", "codex") else body.model
            if model not in claude_models:
                raise ApiError("model_not_available", 404)
            if body.reasoning_effort and body.reasoning_effort not in EFFORTS[model]:
                raise ApiError("unsupported_reasoning_effort", 422)
            yield model, None, body.reasoning_effort
            return
        if body.backend == "codex":
            resolved = await codex.model(body.model, body.reasoning_effort)
            effort = body.reasoning_effort
            if default_medium and effort is None:
                for entry in await codex.models():
                    if resolved in (entry.get("model"), entry.get("id")):
                        levels = {item["reasoningEffort"] for item in entry.get("supportedReasoningEfforts", [])}
                        if "medium" in levels:
                            effort = "medium"
                        break
            yield resolved, None, effort
            return
        if isinstance(body, Create) and body.instructions is not None:
            raise ApiError("antigravity_custom_instructions_unsupported", 501)
        agent_session, options = await antigravity.open(tools=True)
        try:
            selected = None if body.model in {"codex", "antigravity"} else body.model
            requested_reasoning = body.reasoning_effort
            if selected:
                options = await antigravity.configure(agent_session, model=selected)
            if default_medium and requested_reasoning is None:
                reason_opt = next((item for item in options if item["category"] == "reasoning"), None)
                if reason_opt:
                    medium_choice = next(
                        (choice["value"] for choice in reason_opt.get("choices", []) if choice["value"].lower() == "medium"),
                        None,
                    )
                    if medium_choice:
                        requested_reasoning = medium_choice
            if requested_reasoning:
                options = await antigravity.configure(agent_session, reasoning=requested_reasoning)
            model = next((item["current_value"] for item in options if item["category"] == "model"), "antigravity")
            effort = next((item["current_value"] for item in options if item["category"] == "reasoning"), requested_reasoning)
            yield model, agent_session, effort
        except BaseException:
            try:
                await antigravity.close(agent_session)
            except BackendError:
                log.warning("Unable to close unused Antigravity session")
            raise

    def protect_instant(session):
        if session.get("instant"):
            raise ApiError("instant_session_protected", 409)

    @app.post("/v1/sessions/instant")
    async def instant_session(who=Owner):
        owner = who["owner_id"]
        async with service.session_lock("instant:" + owner):
            async with db.lock:
                row = await db.one("SELECT * FROM sessions WHERE owner_id=? AND instant=1", (owner,))
                db.general_context.ensure_documents(owner)
                if row:
                    return view_session(row)
            if who["codex_access"]:
                catalog = await codex.models()
                model = next((m["id"] for m in catalog if "gpt-6.2-sol" in (m["id"], m.get("model"))), "codex")
                spec = Create(name="Instant", model=model)
            else:
                provider = "antigravity" if antigravity.allowed(owner, who["antigravity_access"]) else "claude"
                spec = Create(name="Instant", backend=provider)
            async with allocate_session(who, spec, default_medium=True) as (model, agent, effort):
                if agent:
                    await antigravity.delete(agent)
                async with db.tx():
                    sid = await new_session(owner, spec.model_copy(update={"reasoning_effort": effort}), model)
                    await db.run("UPDATE sessions SET instant=1 WHERE session_id=?", (sid,))
                    await tool_optimization.flush(db,owner)
                    return view_session(await session_row(owner, sid))

    @app.put("/v1/sessions/instant")
    async def configure_instant(body: InstantSettings, who=Owner):
        current = await instant_session(who)
        sid = current["session_id"]
        async with service.session_lock(sid):
            async with allocate_session(who, body) as (model, agent, effort):
                if agent:
                    await antigravity.delete(agent)
                async with db.tx():
                    if await busy(sid):
                        raise ApiError("session_busy", 409)
                    await db.run("""UPDATE sessions SET model=?, backend=?, reasoning_effort=?, context_minutes=?,
                                 context_limit=?, updated_at=? WHERE session_id=? AND instant=1""",
                                 (model, body.backend, effort, body.context_minutes, body.context_limit, time.time(), sid))
                    return view_session(await session_row(who["owner_id"], sid))

    @app.post("/v1/sessions", status_code=201)
    async def create(request: Request, body: Create, who=Owner):
        owner, idem = who["owner_id"], idempotent(request, body)
        require_backend(who, body.backend)
        async with service.session_lock("create-session:" + owner):
            async with db.lock:
                ref = await previous(owner, idem)
                if ref:
                    return view_session(await session_row(owner, ref))
            async with allocate_session(who, body, default_medium=True) as (model, agent_session, effort):
                spec = body.model_copy(update={"reasoning_effort": effort})
                async with db.tx():
                    ref = await new_session(owner, spec, model, agent_session=agent_session)
                    await remember(owner, idem, ref)
                    return view_session(await session_row(owner, ref))

    async def dispose_replaced_session(session, who, *, delete):
        try:
            if session["backend"] == "antigravity":
                if delete and antigravity.allowed(who["owner_id"], who["antigravity_access"]):
                    await antigravity.delete(session["antigravity_session_id"])
                else:
                    await antigravity.close(session["antigravity_session_id"])
            elif session["codex_thread_id"]:
                await codex.unload(session["codex_thread_id"])
        except BackendError:
            log.warning("Unable to release replaced provider session")

    @app.post("/v1/sessions/{session_id}/restart")
    async def restart_conversation(request: Request, session_id: str, body: Create, who=Owner):
        owner, idem = who["owner_id"], idempotent(request, body)
        if idem is None:
            raise ApiError("idempotency_key_required", 400)
        async with service.session_lock(session_id):
            async with db.tx():
                ref = await previous(owner, idem)
                if ref:
                    return view_session(await session_row(owner, ref))
                old = await session_row(owner, session_id)
                protect_instant(old)
                await expire_marui_requests(session_id, time.time())
                if old["service_connection_id"] or old["managed_service_id"]:
                    raise ApiError("conversation_restart_required", 409)
                if await service_busy(session_id):
                    raise ApiError("session_busy", 409)
            async with allocate_session(who, body, default_medium=True) as (model, agent_session, effort):
                spec = body.model_copy(update={"reasoning_effort": effort})
                async with db.tx():
                    current = await session_row(owner, session_id)
                    await expire_marui_requests(session_id, time.time())
                    if await service_busy(session_id):
                        raise ApiError("session_busy", 409)
                    ref = await new_session(owner, spec, model, agent_session=agent_session)
                    if current["pinned_at"] is not None:
                        await db.run("UPDATE sessions SET pinned_at=? WHERE session_id=?", (current["pinned_at"], ref))
                    await db.run("""
                        DELETE FROM idempotency WHERE result_reference=? OR result_reference IN
                        (SELECT turn_id FROM turns WHERE session_id=?)
                    """, (session_id, session_id))
                    await db.run("DELETE FROM sessions WHERE session_id=?", (session_id,))
                    await remember(owner, idem, ref)
                    replacement = view_session(await session_row(owner, ref))
        await dispose_replaced_session(old, who, delete=True)
        return replacement

    def service_token(request):
        token = request.headers.get("x-service-token", "")
        if "authorization" not in request.headers or not re.fullmatch(r"[a-f0-9]{64}", token):
            raise ApiError("service_token_required", 403)
        return digest(token)

    async def service_binding(owner, connection_id, request):
        binding = await db.one("""
            SELECT * FROM service_connections WHERE owner_id=? AND connection_id=? AND token_hash=?
        """, (owner, connection_id, service_token(request)))
        if binding is None or not binding["session_id"]:
            raise ApiError("service_connection_not_found", 404)
        return binding

    async def service_busy(session_id):
        return await busy(session_id) or await db.one("""
            SELECT 1 FROM marui_requests WHERE session_id=? AND status IN ('queued','running')
        """, (session_id,))

    @app.post("/v1/service-connections/{service_id}/start")
    async def start_service(request: Request, service_id: ServiceId, body: ServiceStart, who=Owner):
        owner, token_hash = who["owner_id"], service_token(request)
        async with service.session_lock("service-start:" + owner + ":" + service_id + ":" + token_hash):
            async with db.lock:
                binding = await db.one("""
                    SELECT * FROM service_connections WHERE owner_id=? AND service_id=? AND token_hash=?
                """, (owner, service_id, token_hash))
                old_id = binding["session_id"] if binding else None
                if old_id and body.restart_session_id != old_id:
                    return {**view_session(await session_row(owner, old_id)), "service_id": service_id}
            connection_id = binding["connection_id"] if binding else uid("conn")
            async with service.session_lock(old_id or connection_id):
                async with db.tx():
                    if old_id:
                        await expire_marui_requests(old_id, time.time())
                        if await service_busy(old_id):
                            raise ApiError("service_channel_busy", 409)
                    old = await session_row(owner, old_id) if old_id else None
                async with allocate_session(who, body) as (model, agent_session, _effort):
                    async with db.tx():
                        if old_id and await service_busy(old_id):
                            raise ApiError("service_channel_busy", 409)
                        if not binding:
                            await db.run("""
                                INSERT INTO service_connections (connection_id, owner_id, service_id, token_hash)
                                VALUES (?,?,?,?)
                            """, (connection_id, owner, service_id, token_hash))
                        new_id = await new_session(
                            owner, body, model, agent_session=agent_session, connection_id=connection_id,
                        )
                        if old_id:
                            await db.run("UPDATE sessions SET status='closed', updated_at=? WHERE session_id=?",
                                         (time.time(), old_id))
                        if service_id == "marui" and body.legacy_session_id:
                            await detach_legacy_marui(owner, body.legacy_session_id)
                        await db.run("UPDATE service_connections SET session_id=? WHERE connection_id=?",
                                     (new_id, connection_id))
                        workspace_row = await service_workspace.registration(db, owner, connection_id)
                        service_workspace.ensure(db, owner, connection_id, workspace_row["name"],
                                                 workspace_row["instructions"], creating=not binding)
                        result = {**view_session(await session_row(owner, new_id)), "service_id": service_id}
            if old:
                await dispose_replaced_session(old, who, delete=False)
            return result

    async def detach_legacy_marui(owner, session_id):
        if not await db.one("""
            SELECT 1 FROM sessions WHERE owner_id=? AND session_id=? AND service_connection_id IS NULL
        """, (owner, session_id)):
            return
        await expire_marui_requests(session_id, time.time())
        if not await db.one("""
            SELECT 1 FROM marui_requests WHERE session_id=? AND status IN ('queued','running')
        """, (session_id,)):
            await db.run("""
                UPDATE sessions SET marui_seen_at=NULL WHERE session_id=? AND owner_id=? AND service_connection_id IS NULL
            """, (session_id, owner))

    def marui_session_fields(session, who, now):
        seen = session["marui_seen_at"]
        enabled = bool(who["marui_execution"] and seen is not None and not session["service_connection_id"] and not session.get("managed_service_id"))
        if session.get("managed_service_id"):
            ready, _, _ = service_readiness(
                {
                    "enabled": session.get("managed_enabled"),
                    "service_id": session.get("service_id"),
                    "session_id": session["session_id"],
                    "mcp_connection_ref": session.get("managed_mcp_ref"),
                    "ledger_ref": session.get("managed_ledger_ref"),
                    "mcp_bindings": session.get("managed_mcp_bindings"),
                },
                codex_access=service_access(who, session),
                session_status=session["status"],
            )
            service_online = ready
        else:
            service_online = bool(
                session["service_connection_id"] and seen is not None
                and session["status"] != "closed" and seen > now - MARUI_ONLINE_SECONDS
            )
        return {
            "marui_execution": enabled, "marui_online": enabled and seen > now - MARUI_ONLINE_SECONDS,
            "service_online": service_online,
        }

    @app.get("/v1/improvements")
    async def improvements(before: int | None = Query(None, ge=1, le=2**63-1), who=Owner):
        # Only the text, public number and timestamp are shared across keys.
        async with db.lock:
            items = await db.all("""
                SELECT id, content, created_at FROM improvements
                WHERE id < ? ORDER BY id DESC LIMIT 31
            """, (before or 2**63-1,))
        return {"items": items[:30], "next_before": items[29]["id"] if len(items) > 30 else None}

    @app.post("/v1/improvements")
    async def create_improvement(body: Improvement, who=Owner):
        key = (who["owner_id"], body.request_id)
        async with db.tx():
            item = await db.one("""
                SELECT id, content, created_at FROM improvements WHERE owner_id=? AND request_id=?
            """, key)
            if item is None:
                item = await db.one("""
                    INSERT INTO improvements(owner_id, request_id, content, created_at)
                    VALUES (?, ?, ?, ?) RETURNING id, content, created_at
                """, (*key, body.content, time.time()))
            elif item["content"] != body.content:
                raise ApiError("idempotency_conflict", 409)
        return item

    @app.get("/v1/sessions/latest-general")
    async def latest_general(who=Owner):
        # A pin, opening an empty chat, and background delivery are not user messages.
        async with db.lock:
            row = await db.one("""
                SELECT t.session_id FROM turns t JOIN sessions s USING(session_id)
                WHERE s.owner_id=? AND s.instant=0 AND s.ephemeral=0
                  AND NOT EXISTS (SELECT 1 FROM mobile_sessions ms WHERE ms.session_id=s.session_id AND ms.device<>?)
                  AND s.managed_service_id IS NULL AND s.service_connection_id IS NULL
                  AND s.status IN ('active','idle') AND t.superseded_by_turn_id IS NULL
                  AND t.service_task_id IS NULL AND t.marui_request_id IS NULL
                  AND t.input IS NOT NULL AND t.ordinal>=s.context_start
                  AND NOT EXISTS (SELECT 1 FROM automation_spaces z WHERE z.session_id=s.session_id)
                  AND NOT EXISTS (SELECT 1 FROM friendships f WHERE f.shared_session_id=s.session_id)
                  AND NOT EXISTS (SELECT 1 FROM automation_messages a WHERE a.turn_id=t.turn_id)
                  AND NOT EXISTS (SELECT 1 FROM service_batch_parts p WHERE p.part_turn_id=t.turn_id)
                ORDER BY t.ordinal DESC LIMIT 1""",(who["owner_id"],who.get("mobile_device","")))
        return {"session_id": row["session_id"] if row else None}

    @app.get("/v1/sessions")
    async def sessions(status: SessionStatus | None = None, backend: Literal["codex", "antigravity", "claude"] | None = None,
                       limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                       marui_only: bool = False, who=Owner):
        if marui_only and not who["marui_execution"]:
            return {"data": [], "next_offset": None}
        async with db.lock:
            rows = await db.all(f"""
                SELECT s.*, {LAST_MESSAGE_AT_SQL} AS last_message_at, COALESCE(c.service_id, m.service_id) AS service_id,
                       m.enabled AS managed_enabled, m.mcp_connection_ref AS managed_mcp_ref,
                       m.ledger_ref AS managed_ledger_ref, p.mcp_bindings AS managed_mcp_bindings
                FROM sessions s
                LEFT JOIN service_connections c ON c.connection_id=s.service_connection_id
                LEFT JOIN managed_services m ON m.registration_id=s.managed_service_id
                LEFT JOIN managed_service_profiles p ON p.registration_id=m.registration_id
                WHERE s.owner_id=? AND s.ephemeral=0 AND (? IS NULL OR s.status=?)
                    AND NOT EXISTS (SELECT 1 FROM mobile_sessions ms WHERE ms.session_id=s.session_id AND ms.device<>?)
                    AND NOT EXISTS (SELECT 1 FROM automation_spaces z WHERE z.session_id=s.session_id)
                    AND NOT EXISTS (SELECT 1 FROM friendships f WHERE f.shared_session_id=s.session_id)
                    AND (? IS NULL OR s.backend=?)
                    AND (s.service_connection_id IS NULL OR s.session_id=c.session_id)
                    AND (s.managed_service_id IS NULL OR s.session_id=m.session_id)
                    AND (NOT ? OR (s.marui_seen_at IS NOT NULL AND s.service_connection_id IS NULL AND s.managed_service_id IS NULL))
                ORDER BY (CASE WHEN ? THEN s.marui_seen_at ELSE s.pinned_at END) DESC,
                    s.created_at DESC, s.session_id
                LIMIT ? OFFSET ?""",
                (who["owner_id"], status, status, who.get("mobile_device",""), backend, backend, marui_only, marui_only, limit + 1, offset),
            )
        now = time.time()
        data = [{**view_session(row), **marui_session_fields(row, who, now),
                 **({"title_pending": True} if row["session_id"] in service.title_tasks else {}),
                 "last_message_at": utc(row["last_message_at"])} for row in rows[:limit]]
        return {"data": data, "next_offset": offset + limit if len(rows) > limit else None}

    def turn_input_payload(session_id, row):
        if row.get("automated") or row.get("resumed"):
            return None
        raw = row.get("display_input") or row["input"]
        value = json.loads(raw) if raw else None
        if isinstance(value, dict):
            return {"role": "user", "content": value["message"], "attachments": [
                image_reference(session_id, row["turn_id"], "user", position, file["name"])
                if file["kind"] == "image" else {
                    "name": file["name"],
                    "kind": file["kind"],
                    "url": f"/v1/sessions/{session_id}/turns/{row['turn_id']}/uploads/{position}",
                }
                for position, file in enumerate(value["attachments"])
            ]}
        return {"role": "user", "content": value} if value is not None else None

    async def forward_schedule(request, owner, sid, text):
        async with db.tx():
            source = await session_row(owner, sid)
            if (source["status"] not in ("active", "idle") or source["service_connection_id"]
                    or source["managed_service_id"] or source["marui_seen_at"] is not None or await busy(sid)):
                return {"message": "현재 대화에서 마루이 앱에 예약을 전달할 수 없습니다."}
            tid = await queue(request, sid, text, service_route_config=schedules.APP_ROUTE)
        service.wake.set()
        _, result = await wait_turn(sid, tid)
        return {"message": result["message"]["content"], "turn_id": tid}

    async def create_master_shared_session(master_who, title):
        master_owner = master_who["owner_id"]
        settings = await get_cache_settings(db, master_owner)
        pref_backend = settings.get("default_backend")
        pref_model = settings.get("default_model")
        pref_effort = settings.get("default_reasoning_effort")
        can_backend = {
            "codex": bool(master_who["codex_access"]),
            "antigravity": bool(antigravity.allowed(master_owner, master_who["antigravity_access"])),
            "claude": bool(master_who["claude_access"]),
        }
        if pref_backend in can_backend and can_backend[pref_backend]:
            spec = Create(
                name=title,
                backend=pref_backend,
                model=pref_model or pref_backend,
                reasoning_effort=pref_effort,
            )
        elif can_backend["codex"]:
            spec = Create(name=title, backend="codex")
        elif can_backend["antigravity"]:
            spec = Create(name=title, backend="antigravity")
        elif can_backend["claude"]:
            spec = Create(name=title, backend="claude")
        else:
            raise ApiError("codex_access_required", 403)
        async with allocate_session(master_who, spec, default_medium=True) as (model, agent_session, effort):
            async with db.tx():
                return await new_session(
                    master_owner,
                    spec.model_copy(update={"reasoning_effort": effort}),
                    model,
                    agent_session=agent_session,
                )

    async def update_master_shared_model(session_id, master_who, body):
        spec = Create(backend=body.backend, model=body.model, reasoning_effort=body.reasoning_effort)
        require_backend(master_who, spec.backend)
        old_session = None
        async with allocate_session(master_who, spec, default_medium=True) as (model, agent_session, effort):
            async with db.tx():
                old_session = await db.one("SELECT * FROM sessions WHERE session_id=?", (session_id,))
                if not old_session:
                    raise ApiError("session_not_found", 404)
                await db.run(
                    """UPDATE sessions
                       SET backend=?, model=?, reasoning_effort=?, codex_thread_id=NULL,
                           antigravity_session_id=?, updated_at=?
                       WHERE session_id=?""",
                    (spec.backend, model, effort, agent_session, time.time(), session_id),
                )
                updated = await db.one("SELECT * FROM sessions WHERE session_id=?", (session_id,))
        if old_session:
            await dispose_replaced_session(old_session, master_who, delete=True)
        return view_session(updated)

    from . import calendar_events, friends
    friends_broker = friends.SharedBroker()
    calendar_events.routes(app,db,Owner)
    from . import mobile_chat, mobile_data
    mobile_data.routes(app, service, Owner, ApiError)
    schedules.routes(app, service, Owner, session_row, current_turn, ApiError, forward_schedule)
    friends.routes(
        app, db, service, Owner, ApiError,
        create_master_shared_session,
        update_master_shared_model,
        dispose_replaced_session,
        service_busy,
        friends_broker,
    )

    @app.get("/v1/sessions/{session_id}")
    async def get_session(session_id: str, who=Owner):
        async with db.lock:
            session, shared = await session_row_for_member(who["owner_id"], session_id)
            result = view_session(session)
            if shared:
                has_ai = await db.one(
                    "SELECT 1 FROM turns WHERE session_id=? AND human_only=0 LIMIT 1",
                    (session_id,),
                )
                if not result.get("name"):
                    result["name"] = shared["peer_name"]
                result["shared"] = {**shared, "can_change_model": not bool(has_ai)}
            if not shared and not session["managed_service_id"] and not session["service_connection_id"]:
                setup = await first_setup.view(db, who["owner_id"], session_id)
                if setup:
                    result["first_setup"] = setup
            if session_id in service.title_tasks:
                result["title_pending"] = True
            activity = await db.one(f"SELECT {LAST_MESSAGE_AT_SQL} AS at FROM sessions s WHERE s.session_id=?",
                                    (session_id,))
            result["last_message_at"] = utc(activity["at"])
            pending_rows = await db.all("""
                SELECT turn_id, status, input, created_at, EXISTS(SELECT 1 FROM vault_resumes WHERE turn_id=turns.turn_id) AS resumed FROM turns WHERE session_id=? AND NOT EXISTS (SELECT 1 FROM automation_messages WHERE turn_id=turns.turn_id) AND status IN ('running','queued')
                    AND marui_request_id IS NULL AND superseded_by_turn_id IS NULL
                    AND NOT EXISTS (SELECT 1 FROM schedule_outbox WHERE turn_id=turns.turn_id)
                    AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                ORDER BY (status='running') DESC, urgent DESC, ordinal
            """, (session_id,))
            pending = {"turn_id": pending_rows[0]["turn_id"], "status": pending_rows[0]["status"]} if pending_rows else None
            pending_turns = [{
                "turn_id": row["turn_id"],
                "status": row["status"],
                "created_at": utc(row["created_at"]),
                "input": turn_input_payload(session_id, row),
            } for row in pending_rows]
            marui = marui_session_fields(session, who, time.time())
            active = None
            if marui["marui_execution"]:
                active = await db.one("""
                    SELECT * FROM marui_requests WHERE session_id=? AND status IN ('queued','running')
                """, (session_id,))
            return {**result, **marui, "current_turn": pending, "pending_turns": pending_turns,
                    "marui_active_request": marui_view(active) if active else None}

    async def marui_enabled(owner_id):
        return await db.one(
            "SELECT 1 FROM clients WHERE owner_id=? AND enabled=1 AND marui_execution=1", (owner_id,),
        )

    async def marui_session(who, session_id):
        session = await session_row(who["owner_id"], session_id)
        protect_instant(session)
        if not await marui_enabled(who["owner_id"]):
            raise ApiError("marui_execution_disabled", 403)
        require_backend(who, session["backend"])
        return session

    def marui_view(row):
        return result_view(row, time.time())

    async def expire_marui_requests(session_id, now):
        await db.run("""
            UPDATE marui_requests SET status='failed',
                completed_at=CASE WHEN status='queued' THEN created_at+? ELSE claimed_at+? END,
                reply=CASE WHEN status='queued' THEN ? ELSE ? END
            WHERE session_id=? AND ((status='queued' AND created_at<=?)
                                 OR (status='running' AND claimed_at<=?))
        """, (MARUI_QUEUE_SECONDS, MARUI_RUN_SECONDS, EXPIRED_QUEUE_REPLY, EXPIRED_RUN_REPLY,
              session_id, now - MARUI_QUEUE_SECONDS, now - MARUI_RUN_SECONDS))

    @app.post("/v1/sessions/{session_id}/marui/requests", status_code=202)
    async def enqueue_marui(session_id: str, body: MaruiRequest, who=Owner):
        now = time.time()
        async with db.tx():
            session = await marui_session(who, session_id)
            if session["service_connection_id"]:
                raise ApiError("service_channel_execution_only", 403)
            await expire_marui_requests(session_id, now)
            old = await db.one("SELECT * FROM marui_requests WHERE request_id=? AND session_id=?",
                               (body.request_id, session_id))
            if old:
                if old["message"] != body.message:
                    raise ApiError("marui_request_conflict", 409)
                return marui_view(old)
            active = await db.one("""
                SELECT 1 FROM marui_requests WHERE session_id=? AND status IN ('queued','running')
            """, (session_id,))
            if active:
                raise ApiError("marui_request_active", 409)
            if session["marui_seen_at"] is None or session["marui_seen_at"] <= now - MARUI_ONLINE_SECONDS:
                raise ApiError("marui_app_offline", 409)
            await db.run("""
                INSERT INTO marui_requests (request_id, session_id, message, status, created_at)
                VALUES (?,?,?,'queued',?) ON CONFLICT(request_id) DO NOTHING
            """, (body.request_id, session_id, body.message, now))
            row = await db.one("SELECT * FROM marui_requests WHERE request_id=? AND session_id=?",
                               (body.request_id, session_id))
            if row is None:
                raise ApiError("marui_request_conflict", 409)
            return marui_view(row)

    @app.get("/v1/sessions/{session_id}/marui/requests/{request_id}")
    async def get_marui_request(session_id: str, request_id: str, who=Owner):
        async with db.tx():
            await marui_session(who, session_id)
            await expire_marui_requests(session_id, time.time())
            row = await db.one("SELECT * FROM marui_requests WHERE request_id=? AND session_id=?",
                               (request_id, session_id))
            if row is None:
                raise ApiError("marui_request_not_found", 404)
            return marui_view(row)

    async def claim_session(session, now):
        session_id = session["session_id"]
        await db.run("""
            UPDATE sessions SET marui_seen_at=? WHERE session_id=? AND (marui_seen_at IS NULL OR marui_seen_at<=?)
        """, (now, session_id, now - 12))
        await expire_marui_requests(session_id, now)
        row = await db.one("SELECT * FROM marui_requests WHERE session_id=? AND status='queued'", (session_id,))
        if row is None or await busy(session_id):
            return {"request": None}
        if row["source_turn_id"] and (session["status"] != "active" or session["last_used_at"] + session["ttl_seconds"] <= now):
            await db.run("""
                UPDATE marui_requests SET status='failed', reply=?, completed_at=? WHERE request_id=?
            """, ("서비스 채널이 활성 상태를 벗어나 요청을 실행하지 않았습니다.", now, row["request_id"]))
            return {"request": None}
        claim_id = uid("claim")
        await db.run("""
            UPDATE marui_requests SET status='running', claim_id=?, claimed_at=? WHERE request_id=?
        """, (claim_id, now, row["request_id"]))
        return {"request": {"request_id": row["request_id"], "message": row["message"], "claim_id": claim_id}}

    @app.post("/v1/sessions/{session_id}/marui/claim")
    async def claim_marui(request: Request, session_id: str, who=Owner):
        if "authorization" not in request.headers:
            raise ApiError("marui_device_key_required", 403)
        async with db.tx():
            session = await marui_session(who, session_id)
            if session["service_connection_id"]:
                raise ApiError("service_channel_execution_only", 403)
            return await claim_session(session, time.time())

    async def finish_delivery(session_id, request_id, body, now):
        await expire_marui_requests(session_id, now)
        row = await db.one("""
            SELECT * FROM marui_requests WHERE session_id=? AND request_id=? AND claim_id=?
        """, (session_id, request_id, body.claim_id))
        if row is None:
            raise ApiError("marui_request_not_found", 404)
        if row["status"] == "running":
            await db.run("""
                UPDATE marui_requests SET status=?, reply=?, completed_at=? WHERE request_id=?
            """, ("completed" if body.ok else "failed", body.reply, now, request_id))
            if row["source_turn_id"]:
                await db.run("UPDATE turns SET output=? WHERE turn_id=?", (body.reply, row["source_turn_id"]))
                if body.ok and (body.reply or "").strip():
                    target_meta = await db.one(
                        """
                        SELECT s.owner_id, COALESCE(c.service_id, 'marui') AS service_id
                        FROM sessions s
                        LEFT JOIN service_connections c ON c.connection_id=s.service_connection_id
                        WHERE s.session_id=?
                        """,
                        (session_id,),
                    )
                    if target_meta:
                        sid = target_meta["service_id"]
                        await record_service_cache(
                            db,
                            target_meta["owner_id"],
                            service_id=sid,
                            display_name="마루이 서비스" if sid == "marui" else sid,
                            source_type="connected",
                            source_turn_id=row["source_turn_id"],
                            query=row["message"],
                            reply=body.reply,
                            now=now,
                        )
        return {"received": True}

    @app.post("/v1/sessions/{session_id}/marui/requests/{request_id}/result")
    async def finish_marui(request: Request, session_id: str, request_id: str, body: MaruiResult, who=Owner):
        if "authorization" not in request.headers:
            raise ApiError("marui_device_key_required", 403)
        async with db.tx():
            session = await session_row(who["owner_id"], session_id)
            if session["service_connection_id"]:
                raise ApiError("service_channel_execution_only", 403)
            return await finish_delivery(session_id, request_id, body, time.time())

    @app.post("/v1/service-connections/{connection_id}/claim")
    async def claim_service(request: Request, connection_id: str, who=Owner):
        async with db.tx():
            connection = await service_binding(who["owner_id"], connection_id, request)
            session = await session_row(who["owner_id"], connection["session_id"])
            require_backend(who, session["backend"])
            return {"session_id": session["session_id"], **await claim_session(session, time.time())}

    @app.post("/v1/service-connections/{connection_id}/requests/{request_id}/result")
    async def finish_service(request: Request, connection_id: str, request_id: str, body: MaruiResult, who=Owner):
        async with db.tx():
            connection = await service_binding(who["owner_id"], connection_id, request)
            return await finish_delivery(connection["session_id"], request_id, body, time.time())

    @app.patch("/v1/sessions/{session_id}")
    async def edit_session(session_id: str, body: Edit, who=Owner):
        shared_meta = None
        async with db.tx():
            row, shared_meta = await session_row_for_member(who["owner_id"], session_id)
            protect_instant(row)
            if row["service_connection_id"] or row["managed_service_id"]:
                raise ApiError("service_channel_execution_only", 403)
            name = body.name if "name" in body.model_fields_set else row["name"]
            now = time.time()
            pinned_at = row["pinned_at"]
            if "pinned" in body.model_fields_set:
                pinned_at = (pinned_at or now) if body.pinned else None
            await db.run("UPDATE sessions SET name=?, pinned_at=?, updated_at=? WHERE session_id=?",
                         (name, pinned_at, now, session_id))
            updated, _ = await session_row_for_member(who["owner_id"], session_id)
            result = view_session(updated)
            if shared_meta and not result.get("name"):
                result["name"] = shared_meta["peer_name"]
        if shared_meta:
            friends_broker.publish(session_id, "sync", {"session_id": session_id})
        return result

    @app.post("/v1/sessions/{session_id}/chat")
    async def chat(request: Request, session_id: str, body: Chat, who=Owner):
        if body.stream and body.asynchronous:
            raise ApiError("incompatible_stream_and_async", 400)
        owner, idem = who["owner_id"], idempotent(request, body)
        title_fallback = None
        message = body.message
        payloads = []
        binary = getattr(request.state, "binary_upload", None)
        if body.attachments or binary:
            async with db.lock:
                target, _ = await session_row_for_member(owner, session_id)
                limit = (await chat_uploads.limit_mib(db, target["owner_id"])) << 20
            service_input = bool(target["managed_service_id"] or target["service_connection_id"] or request.headers.get("x-marui-claim"))
            try:
                files, payloads = await asyncio.to_thread(chat_uploads.prepare, body.attachments, binary, service_input,
                                                          chat_uploads.TOTAL_LIMIT if service_input else limit,
                                                          keep_original=body.keep_original)
            except chat_uploads.UploadError as exc:
                raise ApiError(str(exc), 422) from exc
            message = {"message": message, "attachments": files}
        human_only_turn = None
        shared_meta = None
        async with service.session_lock(session_id):
            async with db.tx():
                session, shared_meta = await session_row_for_member(owner, session_id)
                effective_who = who
                effective_owner = owner
                if shared_meta:
                    effective_who = await friends.load_client(db, shared_meta["master_owner_id"])
                    if not effective_who:
                        raise ApiError("master_unavailable", 409, "마스터의 게이트웨이 키가 비활성화되었습니다.")
                    effective_owner = effective_who["owner_id"]
                require_backend(effective_who, session["backend"])
                claim = request.headers.get("x-marui-claim")
                connection_id = session["service_connection_id"]
                if session["managed_service_id"]:
                    raise ApiError("service_channel_execution_only", 403)
                if connection_id:
                    if not claim:
                        raise ApiError("service_channel_execution_only", 403)
                    connection = await service_binding(owner, connection_id, request)
                    if connection["session_id"] != session_id:
                        raise ApiError("service_channel_inactive", 409)
                tid = await previous(owner, idem)
                reused_turn = bool(tid)
                is_silent = body.silent or (body.invoke_ai is False)
                if not tid and shared_meta and is_silent:
                    now = time.time()
                    tid = uid("turn")
                    encoded_msg = encoded(message)
                    await db.run(
                        """INSERT INTO turns (turn_id, session_id, status, request_id, input, display_input, output,
                                              created_at, completed_at, sender_owner_id, sender_name, human_only)
                           VALUES (?, ?, 'completed', ?, ?, ?, NULL, ?, ?, ?, ?, 1)""",
                        (tid, session_id, request.state.request_id, encoded_msg, encoded_msg,
                         now, now, owner, shared_meta["my_name"]),
                    )
                    for upload_id, kind, data in payloads:
                        await chat_uploads.save_payload(db, tid, upload_id, kind, data, binary)
                    payloads.clear()
                    await db.run("UPDATE sessions SET updated_at=?, last_used_at=? WHERE session_id=?", (now, now, session_id))
                    await remember(owner, idem, tid)
                    row = await turn_row(session_id, tid)
                    human_only_turn = dict(await current_turn(row, viewer_owner=owner), input=turn_input_payload(session_id, row))
                elif not tid:
                    if body.reply_to_clarification is not None:
                        latest = await db.one("""SELECT turn_id, status, output FROM turns
                            WHERE session_id=? AND superseded_by_turn_id IS NULL AND marui_request_id IS NULL
                              AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                            ORDER BY ordinal DESC LIMIT 1""", (session_id,))
                        if (not latest or latest["turn_id"] != body.reply_to_clarification
                                or latest["status"] != "completed" or not chat_plan.clarification(latest["output"])):
                            raise ApiError("clarification_outdated", 409, "이미 이어진 대화입니다. 최신 메시지를 확인해 주세요.")
                    relay = None
                    if claim or session["marui_seen_at"] is not None:
                        await expire_marui_requests(session_id, time.time())
                        relay = await db.one("""
                            SELECT request_id, claim_id, source_turn_id FROM marui_requests
                            WHERE session_id=? AND status='running'
                        """, (session_id,))
                    if claim and ("authorization" not in request.headers or relay is None
                                  or claim != relay["claim_id"] or (not connection_id and not await marui_enabled(effective_owner))):
                        raise ApiError("marui_claim_invalid", 403)
                    if relay and not claim:
                        raise ApiError("session_busy", 409)
                    if relay and relay["source_turn_id"] and (
                        session["status"] != "active" or session["last_used_at"] + session["ttl_seconds"] <= time.time()
                    ):
                        raise ApiError("marui_target_inactive", 409, "마루이 대화가 활성 상태를 벗어나 실행을 중단했습니다.")
                    if session["status"] not in {"active", "idle"}:
                        if shared_meta:
                            await db.run("UPDATE sessions SET status='active', updated_at=? WHERE session_id=?", (time.time(), session_id))
                        else:
                            raise ApiError("session_requires_resume", 409)
                    policy_snapshot = None
                    if (effective_who["marui_execution"] and not relay and session["marui_seen_at"] is None
                            and not body.attachments and len(body.message) <= MARUI_TEXT_LIMIT
                            and body.marui_auto_route is not False and
                            (body.marui_auto_route or "authorization" not in request.headers)):
                        policy_snapshot = INSTALL_POLICY.model_dump_json()
                    service_route_snapshot = None
                    if not relay and session["marui_seen_at"] is None:
                        svc_rows = await db.all("""
                            SELECT m.*, s.status AS session_status, p.display_name, p.mcp_bindings, p.skill_ids
                            FROM managed_services m LEFT JOIN sessions s ON s.session_id=m.session_id
                            LEFT JOIN managed_service_profiles p USING (registration_id)
                            WHERE m.owner_id=? AND m.enabled=1
                        """, (effective_owner,))
                        stored = await packages.load(db, effective_owner) if svc_rows else None
                        pending = {
                            item["service_id"]: item["task_id"] for item in await db.all("""
                                SELECT t.service_id, t.task_id FROM service_tasks t
                                WHERE t.source_session_id=? AND t.status='awaiting_confirmation'
                                  AND NOT EXISTS (
                                    SELECT 1 FROM service_tasks newer
                                    WHERE newer.source_session_id=t.source_session_id AND newer.registration_id=t.registration_id
                                      AND newer.rowid>t.rowid
                                  )
                            """, (session_id,))
                        }
                        route_entries = []
                        for svc_row in svc_rows:
                            ready, _, _ = service_readiness(
                                svc_row, codex_access=service_access(effective_who, svc_row),
                                session_status=svc_row.get("session_status"),
                            )
                            defn = get_service_definition(svc_row["service_id"])
                            if not ready:
                                continue
                            skills = selected_service_skills(encoded(stored["skills"]) if stored else None, svc_row)
                            if svc_row["service_id"] == "web-search" and not has_web_tools(skills):
                                continue
                            profile = (await packages.ledger_profile(db, effective_owner)
                                       if svc_row["service_id"] == HOUSEHOLD_LEDGER_SERVICE_ID
                                       and any(s["id"] == BANK_SKILL_ID for s in skills) else {})
                            label = svc_row["display_name"] or (defn.display_name if defn else svc_row["service_id"])
                            # Share public capability labels only. Service prompts and memory stay isolated.
                            route_entries.append({
                                "service_id": svc_row["service_id"], "display_name": label,
                                "description": profile.get("description", defn.description if defn else label),
                                "skills": [skill["name"] for skill in skills],
                                "intents": {"dispatch": "현재 요청에 이 서비스의 기능이 필요할 때"},
                                "ignore": "인용, 가정, 단순한 기능 설명, 실행 의도가 불분명한 요청",
                                "pending_task_id": pending.get(svc_row["service_id"]),
                                "read_lookup": plan_lookup.eligible_service(svc_row,skills),
                            })
                            if defn and defn.intents and effective_who["ledger_execution"]:
                                route_entries.append({
                                    "service_id": defn.service_id,
                                    "intents": profile.get("intents", defn.intents),
                                    "ignore": defn.ignore_rule,
                                })
                        if not body.attachments and len(body.message) <= MARUI_TEXT_LIMIT and body.marui_auto_route is not False:
                            relays = await db.all("""
                                SELECT DISTINCT c.service_id FROM service_connections c
                                JOIN sessions s ON s.session_id=c.session_id
                                WHERE c.owner_id=? AND s.status<>'closed'
                            """, (effective_owner,))
                            registered_ids = {entry["service_id"] for entry in route_entries}
                            for target in relays:
                                service_id = target["service_id"]
                                if service_id not in registered_ids:
                                    is_marui = service_id == "marui"
                                    relay_intent = (
                                        INSTALL_POLICY.intents["relay"] if is_marui
                                        else "사용자가 이 외부 서비스의 기능을 요청할 때"
                                    )
                                    route_entries.append({
                                        **target,
                                        "display_name": "마루이 서비스" if is_marui else service_id,
                                        "intents": {"relay": relay_intent},
                                        "ignore": "인용, 기능 설명, 가정 또는 불명확한 요청",
                                    })
                        if route_entries:
                            service_route_snapshot = encoded(route_entries)
                    if (body.auto_title and session["name"] is None and not session["instant"]
                            and not shared_meta and not connection_id and not relay and session["marui_seen_at"] is None
                            and not session["parent_session_id"] and not await db.one(
                                "SELECT 1 FROM turns WHERE session_id=? LIMIT 1", (session_id,)
                            )):
                        title_fallback = " ".join(body.message.split())[:60]
                        await db.run("UPDATE sessions SET name=? WHERE session_id=?", (title_fallback, session_id))
                    intent_enabled = body.show_intent and not (shared_meta or connection_id or relay or session["marui_seen_at"])
                    if body.intent_parent and (not intent_enabled or not await db.one("""
                        SELECT 1 FROM turns WHERE session_id=? AND turn_id=? AND status='completed'
                        AND input IS NOT NULL AND intent_parent IS NULL AND superseded_by_turn_id IS NULL
                        AND marui_request_id IS NULL AND sender_owner_id IS NULL
                        AND NOT EXISTS (SELECT 1 FROM automation_messages WHERE turn_id=turns.turn_id)
                        AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                        """, (session_id, body.intent_parent))):
                        raise ApiError("invalid_intent_parent", 422)
                    queue_message = message
                    display_input_encoded = None
                    if shared_meta:
                        lab = await friends.get_lab_settings(db, effective_owner)
                        ai_prompt = await friends.build_prompt_from_turns(
                            db, session_id, shared_meta["my_name"], body.message, lab["shared_ai_include_context"]
                        )
                        display_input_encoded = encoded(message)
                        queue_message = {"message": ai_prompt, "attachments": message["attachments"]} if isinstance(message, dict) else ai_prompt
                    tid = await queue(
                        request, session_id, queue_message, relay["request_id"] if relay else None,
                        policy_snapshot, service_route_snapshot,
                    )
                    if shared_meta:
                        await db.run(
                            "UPDATE turns SET sender_owner_id=?, sender_name=?, display_input=? WHERE turn_id=?",
                            (owner, shared_meta["my_name"], display_input_encoded, tid),
                        )
                    if intent_enabled:
                        retry_source = getattr(request.state, "retry_source", None)
                        if retry_source and retry_source.get("topic_no"):
                            attempts = json.loads(retry_source.get("intent_attempts") or "[]")
                            attempts.append({key: retry_source[key] for key in ("turn_id", "status", "created_at")})
                            await db.run("""UPDATE turns SET topic_no=?,intent_parent=?,intent_chip=?,intent_attempts=?
                                            WHERE session_id=? AND turn_id=?""",
                                         (retry_source["topic_no"], body.intent_parent, retry_source.get("intent_chip") or "{}",
                                          encoded(attempts[-100:]), session_id, tid))
                        else:
                            await intent_chips.assign_topic(db, session_id, tid, body.intent_parent)
                    for upload_id, kind, data in payloads:
                        await chat_uploads.save_payload(db, tid, upload_id, kind, data, binary)
                    payloads.clear()
                    if not relay and session["marui_seen_at"] is None:
                        await db.run("UPDATE turns SET plan_mode=? WHERE turn_id=?", (int(body.plan_mode),tid))
                    await remember(owner, idem, tid)
                    if (not shared_meta and not relay and not session["instant"] and not body.plan_mode
                            and not session["managed_service_id"] and not session["service_connection_id"]
                            and body.asynchronous and who.get("mobile_device") and getattr(request.state,"mobile_tools",False)):
                        service.mobile_channels[tid] = mobile_chat.Channel(
                            owner, session_id, who["mobile_device"],
                            scheduling=getattr(request.state, "mobile_schedule", False))
                        db.rollback_actions.callback(service.mobile_channels.pop,tid,None)
                    service.received[tid] = request.state.received
                    service.wake.set()
            if title_fallback:
                service.title_tasks[session_id] = asyncio.create_task(
                    service.generate_title(session, body.message, title_fallback)
                )
        if shared_meta:
            friends_broker.publish(session_id, "sync", {"turn_id": tid})
            if not reused_turn:
                from . import android_push as _android_push, schedule_push as _schedule_push
                peer_owner = shared_meta["peer_owner_id"]
                sender_name = shared_meta["my_name"]
                async with db.tx():
                    await _android_push.enqueue_shared_alert(db, session_id, tid, peer_owner, sender_name, body.message)
                service.wake.set()
                asyncio.create_task(
                    _schedule_push.send_shared_web_push(db, peer_owner, session_id, sender_name, body.message)
                )
        if human_only_turn is not None:
            if body.stream:
                async def human_stream():
                    yield f"event: done\ndata: {encoded(human_only_turn)}\n\n"
                return streaming(human_stream(), tid)
            return JSONResponse(human_only_turn, headers={"X-Turn-ID": tid})
        if body.stream:
            return streaming(session_stream(session_id, tid), tid)
        if body.asynchronous:
            async with db.lock:
                row = await turn_row(session_id, tid)
                result = dict(await current_turn(row, viewer_owner=owner), input=turn_input_payload(session_id, row))
            return JSONResponse(result, 202, headers={"X-Turn-ID": tid})
        _row, result = await wait_turn(session_id, tid)
        return JSONResponse(result, headers={"X-Turn-ID": tid})

    async def transition(who, session_id, operation):
        owner = who["owner_id"]
        async with service.session_lock(session_id):
            async with db.lock:
                session = await session_row(owner, session_id)
                protect_instant(session)
                if session["service_connection_id"] or session["managed_service_id"]:
                    raise ApiError("service_channel_execution_only", 403)
                if await busy(session_id):
                    raise ApiError("session_busy", 409)
            thread = session["codex_thread_id"]
            is_antigravity = session["backend"] == "antigravity"
            upstream_deleted = session["backend"] == "claude"  # No separate CLI transcript.
            if operation == "resume":
                require_backend(who, session["backend"])
                try:
                    await service.resume_backend_session(session, who)
                except BackendError as exc:
                    if not is_antigravity and exc.code == "backend_rejected":
                        async with db.tx():
                            await db.run("UPDATE sessions SET status='unavailable', updated_at=? WHERE session_id=?",
                                         (time.time(), session_id))
                        raise ApiError("codex_thread_unavailable", 503) from exc
                    raise
            elif is_antigravity and operation == "close":
                await antigravity.close(session["antigravity_session_id"])
            elif is_antigravity and antigravity.allowed(owner, who["antigravity_access"]):
                upstream_deleted = await antigravity.delete(session["antigravity_session_id"])
            elif thread:
                await codex.unload(thread)
            async with db.tx():
                if operation in ("close","delete"):
                    if await result_inbox.has_pending(db,session_id):
                        raise ApiError("session_busy",409)
                    await result_inbox.detach(db,session)
                    service.classifiers.discard_session(owner, session_id)
                if operation == "delete":
                    await session_skills.clear(db,owner,session_id)
                    await db.run("""
                        DELETE FROM idempotency WHERE result_reference=? OR result_reference IN
                        (SELECT turn_id FROM turns WHERE session_id=?)""", (session_id, session_id))
                    await db.run("DELETE FROM sessions WHERE session_id=?", (session_id,))
                    field = session["backend"] + "_history_deleted"
                    return {"session_id": session_id, "status": "deleted", field: upstream_deleted}
                status = "active" if operation == "resume" else "closed"
                now = time.time()
                await db.run("UPDATE sessions SET status=?, updated_at=?, last_used_at=? WHERE session_id=?",
                             (status, now, now, session_id))
                if operation=="close" and not session["managed_service_id"] and not session["service_connection_id"]:
                    await session_skills.clear(db,owner,session_id)
                    # Explicit close only. Keep user messages, remove inline media/text and stored originals.
                    await db.run("""UPDATE turns SET input=json_set(input,'$.attachments',json('[]'))
                        WHERE session_id=? AND json_type(input,'$.attachments')='array'""",(session_id,))
                    for table in ("chat_uploads","reply_images","reply_artifacts"):
                        await db.run(f"DELETE FROM {table} WHERE turn_id IN (SELECT turn_id FROM turns WHERE session_id=?)",(session_id,))
                    await db.run("UPDATE tool_jobs SET result=NULL WHERE session_id=?",(session_id,))
                return view_session(await session_row(owner, session_id))

    @app.post("/v1/sessions/{session_id}/resume")
    async def resume(session_id: str, who=Owner):
        return await transition(who, session_id, "resume")

    @app.post("/v1/sessions/{session_id}/close")
    async def close(session_id: str, who=Owner):
        return await transition(who, session_id, "close")

    @app.delete("/v1/sessions/{session_id}")
    async def delete(session_id: str, who=Owner):
        return await transition(who, session_id, "delete")

    @app.post("/v1/sessions/{session_id}/fork", status_code=201)
    async def fork(request: Request, session_id: str, body: Fork | None = None, who=Owner):
        body = body or Fork()
        owner, idem = who["owner_id"], idempotent(request, body)
        async with service.session_lock(session_id):
            async with db.lock:
                original = await session_row(owner, session_id)
                protect_instant(original)
                if original["service_connection_id"] or original["managed_service_id"]:
                    raise ApiError("service_channel_execution_only", 403)
                require_backend(who, original["backend"])
                ref = await previous(owner, idem)
                if ref:
                    return view_session(await session_row(owner, ref))
                if await busy(session_id):
                    raise ApiError("session_busy", 409)
            thread = original["codex_thread_id"]
            agent_session = None
            if original["backend"] == "antigravity":
                agent_session, _ = await antigravity.open(old=original["antigravity_session_id"], fork=True,
                                                         tools=True)
            if thread:
                _, thread = await codex.thread(original["model"], original["instructions"], old=thread, fork=True,
                                                tools=True)
            spec = Create(name=body.name, backend=original["backend"], model=original["model"],
                          reasoning_effort=original["reasoning_effort"] if original["backend"] in ("codex", "claude") else None,
                          instructions=original["instructions"], ttl_seconds=original["ttl_seconds"])
            async with db.tx():
                ref = await new_session(owner, spec, spec.model, parent=session_id, thread=thread,
                                        agent_session=agent_session,
                                        general_memory_tools=original["general_memory_tools"])
                for row in await db.all("""
                    SELECT * FROM turns WHERE session_id=? AND status='completed' AND superseded_by_turn_id IS NULL
                        AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                        AND NOT EXISTS (SELECT 1 FROM schedule_outbox WHERE turn_id=turns.turn_id)
                    ORDER BY ordinal
                """, (session_id,)):
                    turn_id = uid("turn")
                    batch = await batch_view(db, row["turn_id"], time.time())
                    output = batch["content"] if batch else row["output"]
                    await db.run("""
                        INSERT INTO turns(turn_id,session_id,request_id,status,input,output,usage,created_at,started_at,completed_at)
                        VALUES (?,?,?,?,?,?,?,?,?,?)""",
                        (turn_id, ref, uid("req"), row["status"], row["input"], output, row["usage"],
                         row["created_at"], row["started_at"], row["completed_at"]),
                    )
                    await db.run("""INSERT INTO reply_images (turn_id, position, mime, data)
                                    SELECT ?, position, mime, data FROM reply_images WHERE turn_id=?""",
                                 (turn_id, row["turn_id"]))
                    if not batch:
                        await db.run("""INSERT INTO reply_boundaries SELECT ?,answer_start
                            FROM reply_boundaries WHERE turn_id=?""", (turn_id, row["turn_id"]))
                    await chat_uploads.copy_uploads(db, row["turn_id"], turn_id)
                    await copy_artifacts(db, row["turn_id"], turn_id)
                    if batch:
                        for part in batch["parts"]:
                            await copy_artifacts(db, part["part_turn_id"], turn_id, append=True)
                await remember(owner, idem, ref)
                return view_session(await session_row(owner, ref))

    async def antigravity_options(session_id, who, settings):
        owner = who["owner_id"]
        async with service.session_lock(session_id):
            async with db.lock:
                row = await session_row(owner, session_id)
                protect_instant(row)
                if row["service_connection_id"] and settings is not None:
                    raise ApiError("service_channel_execution_only", 403)
                if row["backend"] != "antigravity":
                    raise ApiError("antigravity_session_required", 409)
                if row["status"] not in {"active", "idle"}:
                    raise ApiError("session_requires_resume", 409)
                if await busy(session_id):
                    raise ApiError("session_busy", 409)
            antigravity.require_owner(owner, who["antigravity_access"])
            sid, options = await antigravity.open(old=row["antigravity_session_id"], tools=True)
            if settings is not None:
                try:
                    options = await antigravity.configure(sid, model=settings.model, reasoning=settings.reasoning)
                finally:
                    model = next((item["current_value"] for item in antigravity.loaded.get(sid, [])
                                  if item["category"] == "model"), None)
                    reasoning = next((item["current_value"] for item in antigravity.loaded.get(sid, [])
                                      if item["category"] == "reasoning"), None)
                    async with db.tx():
                        await db.run(
                            "UPDATE sessions SET model=?, reasoning_effort=?, updated_at=? WHERE session_id=?",
                            (model or row["model"], reasoning, time.time(), session_id),
                        )
            return {"data": options}

    @app.get("/v1/sessions/{session_id}/options")
    async def get_agent_options(session_id: str, who=Owner):
        return await antigravity_options(session_id, who, None)

    @app.patch("/v1/sessions/{session_id}/options")
    async def set_agent_options(session_id: str, body: AgentOptions, who=Owner):
        return await antigravity_options(session_id, who, body)

    @app.delete("/v1/sessions/instant/history")
    async def clear_instant_history(who=Owner):
        async with db.tx():
            session = await db.one("SELECT session_id FROM sessions WHERE instant=1 AND owner_id=?", (who["owner_id"],))
            if not session:
                raise ApiError("session_not_found", 404)
            sid = session["session_id"]
            if await result_inbox.has_pending(db,sid) or await service_busy(sid) or await db.one("""
                SELECT 1 FROM service_tasks WHERE source_session_id=? AND status IN ('queued','running')
                UNION ALL SELECT 1 FROM marui_requests r JOIN turns t ON t.turn_id=r.source_turn_id
                WHERE t.session_id=? AND r.status IN ('queued','running')""", (sid, sid)):
                raise ApiError("session_busy", 409)
            await db.run("""DELETE FROM idempotency WHERE owner_id=? AND result_reference IN
                           (SELECT turn_id FROM turns WHERE session_id=?)""", (who["owner_id"], sid))
            await session_skills.clear(db,who["owner_id"],sid)
            for pending in await db.all("""SELECT * FROM scheduled_tool_runs WHERE session_id=?
                    AND state IN ('waiting','checking','ready','queued')""",(sid,)):
                await scheduled_tools.transition(db,pending,"cancelled","Instant 기록을 삭제해 취소했습니다.")
            await db.run("DELETE FROM tool_jobs WHERE session_id=?", (sid,))
            await db.run("DELETE FROM turns WHERE session_id=?", (sid,))
            await db.run("UPDATE automation_settings SET checked=0,sent=0 WHERE owner_id=?", (who["owner_id"],))
            await db.run("DELETE FROM terminal_projects WHERE session_id=?", (sid,))
            await db.run("UPDATE sessions SET context_start=0,context_summary=NULL WHERE session_id=?", (sid,))
            return {"cleared": True}

    async def list_turns(owner, session_id, limit, offset, history=False, include_incomplete=False, before=None):
        async with db.lock:
            session, _shared = await session_row_for_member(owner, session_id)
            if history and before is not None and session.get("instant"):
                rows = await db.all("""SELECT *, EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=turns.turn_id) AS automated, EXISTS(SELECT 1 FROM vault_resumes WHERE turn_id=turns.turn_id) AS resumed FROM turns WHERE session_id=? AND ordinal<?
                    AND marui_request_id IS NULL AND superseded_by_turn_id IS NULL
                    AND (status='completed' OR (? AND status IN ('failed','cancelled','timed_out','unknown')))
                    AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                    ORDER BY ordinal DESC LIMIT ?""", (session_id, before, include_incomplete, limit + 1))
                page = list(reversed(rows[:limit]))
                items = [dict(await current_turn(row, viewer_owner=owner), input=turn_input_payload(session_id, row)) for row in page]
                return {"data": items, "before": page[0]["ordinal"] if len(rows)>limit else None, "next_offset": None}
            if history:
                rows = await db.all("""
                    WITH timeline AS (
                        SELECT turn_id AS ref, 0 AS external, created_at FROM turns
                        WHERE session_id=? AND marui_request_id IS NULL AND superseded_by_turn_id IS NULL AND (
                            status='completed' OR (? AND status IN ('failed','cancelled','timed_out','unknown')))
                          AND NOT EXISTS (SELECT 1 FROM schedule_outbox WHERE turn_id=turns.turn_id)
                          AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                        UNION ALL
                        SELECT request_id, 1, created_at FROM marui_requests
                        WHERE session_id=? AND (status='completed' OR (? AND status='failed'))
                    )
                    SELECT t.*, EXISTS(SELECT 1 FROM automation_messages WHERE turn_id=t.turn_id) AS automated, EXISTS(SELECT 1 FROM vault_resumes WHERE turn_id=t.turn_id) AS resumed, m.request_id AS external_id, m.message AS external_message, m.reply AS external_reply,
                        m.created_at AS external_created_at, m.completed_at AS external_completed_at
                    FROM timeline x LEFT JOIN turns t ON x.external=0 AND t.turn_id=x.ref
                    LEFT JOIN marui_requests m ON x.external=1 AND m.request_id=x.ref
                    ORDER BY x.created_at, x.ref LIMIT ? OFFSET ?
                """, (session_id, include_incomplete, session_id, include_incomplete, limit + 1, offset))
            else:
                rows = await db.all("""
                    SELECT * FROM turns WHERE session_id=?
                        AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                        AND NOT EXISTS (SELECT 1 FROM schedule_outbox WHERE turn_id=turns.turn_id)
                    ORDER BY ordinal LIMIT ? OFFSET ?
                """, (session_id, limit + 1, offset))
            items = []
            for row in rows[:limit]:
                if row.get("external_id"):
                    items.append({
                        "external_request_id": row["external_id"], "status": "completed",
                        "created_at": utc(row["external_created_at"]), "completed_at": utc(row["external_completed_at"]),
                        "input": {"role": "user", "content": row["external_message"]},
                        "message": {"role": "assistant", "content": row["external_reply"]},
                    })
                    continue
                item = await current_turn(row, viewer_owner=owner)
                if history:
                    item["input"] = turn_input_payload(session_id, row)
                items.append(item)
        return {"data": items, "next_offset": offset + limit if len(rows) > limit else None}

    @app.get("/v1/sessions/{session_id}/history")
    async def history(session_id: str, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0),
                      include_incomplete: bool = False, before: int | None = Query(None, ge=1, le=2**63-1), who=Owner):
        return await list_turns(who["owner_id"], session_id, limit, offset, history=True, include_incomplete=include_incomplete, before=before)

    @app.get("/v1/sessions/{session_id}/turns")
    async def turns(session_id: str, limit: int = Query(50, ge=1, le=100), offset: int = Query(0, ge=0), who=Owner):
        return await list_turns(who["owner_id"], session_id, limit, offset)

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}")
    async def turn(session_id: str, turn_id: str, who=Owner):
        async with db.lock:
            _session, shared = await session_row_for_member(who["owner_id"], session_id)
            result = await current_turn(await turn_row(session_id, turn_id), viewer_owner=who["owner_id"])
            if result["status"] == "running":
                if shared and not shared["is_master"]:
                    pending = service.approvals.pending_for(turn_id, scopes=["general", "general_other", "operator", "service_terminal"])
                    if pending:
                        result["awaiting_master_approval"] = True
                else:
                    privileged = who.get("login") or await db.one(
                        "SELECT 1 FROM vault_resumes WHERE turn_id=?", (turn_id,))
                    scopes = []
                    if privileged:
                        if can_approve_general_tools(who):
                            scopes.extend(("general", "general_other"))
                        if who["role"] == "operator":
                            scopes.append("operator")
                        if can_approve_service_terminal(who):
                            scopes.append("service_terminal")
                    # Time decisions belong to the session owner even without tool permissions.
                    pending = service.approvals.pending_for(turn_id, scopes=scopes)
                    if privileged or pending:
                        result["approvals"] = pending
                        result["approval_sequence"] = (await db.one(
                            "SELECT COALESCE(MAX(sequence),0) AS seq FROM events WHERE turn_id=?", (turn_id,)
                        ))["seq"]
            return result

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/plan")
    async def decide_plan(session_id: str, turn_id: str, body: PlanDecision, who=Owner):
        async with db.tx():
            session = await session_row(who["owner_id"],session_id)
            require_backend(who,session["backend"])
            if session["status"] not in {"idle","active"}:
                raise ApiError("session_requires_resume",409)
            row = await turn_row(session_id,turn_id)
            plan = await db.one("SELECT * FROM chat_plans WHERE turn_id=?",(turn_id,))
            amendment = await db.one("SELECT 1 FROM plan_recovery WHERE turn_id=? AND reviewed>0",(turn_id,))
            if (not plan or not (row["plan_mode"] or amendment) or plan["phase"] != "approval"
                    or plan["revision"] != body.revision or (amendment and body.action=="revise")):
                raise ApiError("plan_decision_stale",409)
            if body.action == "approve":
                await db.run("UPDATE chat_plans SET phase='executing' WHERE turn_id=?",(turn_id,))
            elif body.action == "cancel":
                await db.run("UPDATE chat_plans SET phase='cancelled' WHERE turn_id=?",(turn_id,))
                if amendment:
                    for part in await chat_plan.results(db,turn_id,time.time()):
                        await chat_plan.copy_artifacts(db,part["part_turn_id"],turn_id,append=True,
                            general_plan_step=part["service_id"]=="general" and part["status"]=="completed")
                    await chat_plan.finalize_plan(db,turn_id)
                await db.run("UPDATE turns SET output=? WHERE turn_id=?",
                             ("남은 계획을 취소했습니다. 이미 실행한 작업은 유지됩니다." if amendment else "계획을 취소했습니다.",turn_id))
            else:
                if not body.note.strip():
                    raise ApiError("plan_revision_required",422)
                await db.run("""UPDATE chat_plans SET phase='planning',revision=revision+1,note=? WHERE turn_id=?""",
                             (plan["note"]+"\n"+body.note.strip(),turn_id))
                await db.run("UPDATE turns SET status='queued',output=NULL,completed_at=NULL WHERE turn_id=?",(turn_id,))
            service.wake.set()
            return await current_turn(await turn_row(session_id,turn_id))

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/retry", status_code=202)
    async def retry_turn(request: Request, session_id: str, turn_id: str, who=Owner):
        async with db.lock:
            await session_row(who["owner_id"], session_id)
            row = await turn_row(session_id, turn_id)
            if await db.one("SELECT 1 FROM vault_resumes WHERE turn_id=?", (turn_id,)):
                raise ApiError("turn_retry_unavailable",409)
            item = await current_turn(row)
        if item["status"] not in {"failed", "cancelled", "timed_out", "unknown"} or not row["input"]:
            raise ApiError("turn_retry_unavailable", 409)
        value = json.loads(row["input"])
        fields = value if isinstance(value, dict) else {"message": value}
        request.state.retry_source = row
        return await chat(request, session_id, Chat.model_validate({
            **fields, "show_intent": bool(row.get("topic_no") or row.get("intent_parent") or row.get("intent_chip")),
            "intent_parent": row.get("intent_parent"), "async": True, "plan_mode": bool(row["plan_mode"]), "marui_auto_route": bool(row["marui_auto_route"]),
        }), who)

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/images/{source}/{position}")
    async def turn_image(session_id: str, turn_id: str, source: Literal["user", "assistant"], position: int, request: Request, thumb: bool = False, who=Owner):
        async with db.lock:
            await session_row_for_member(who["owner_id"], session_id)
            row = await turn_row(session_id, turn_id)
            if source == "assistant":
                image = await db.one("SELECT mime, data FROM reply_images WHERE turn_id=? AND position=?", (turn_id, position))
            else:
                value = json.loads(row["input"]) if row["input"] else None
                files = value["attachments"] if isinstance(value, dict) else []
                image = None
                if 0 <= position < len(files) and files[position]["kind"] == "image":
                    image = {"mime": "image/jpeg", "data": base64.b64decode(files[position]["frames"][0])}
        if image is None:
            raise ApiError("image_not_found", 404)
        body_data, body_mime = image["data"], image["mime"]
        if thumb:
            body_data, body_mime = await image_thumbs.get_or_create_thumbnail(
                db, f"img:{turn_id}:{source}:{position}", turn_id, body_data, body_mime,
            )
        cache_hdrs, etag = image_thumbs.cache_headers(request, body_data)
        headers = {
            **cache_hdrs,
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        }
        if etag and image_thumbs.etag_matches(request, etag):
            return Response(status_code=304, headers=headers)
        return Response(body_data, media_type=body_mime, headers=headers)

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/uploads/{position}")
    async def turn_upload(session_id: str, turn_id: str, position: int, request: Request, thumb: bool = False, who=Owner):
        async with db.lock:
            await session_row_for_member(who["owner_id"], session_id)
            row = await turn_row(session_id, turn_id)
            raw = row.get("display_input") or row["input"]
            value = json.loads(raw) if raw else None
            files = value["attachments"] if isinstance(value, dict) else []
            item = files[position] if 0 <= position < len(files) else None
            data = None
            if item:
                upload_id = item.get("upload_id")
                if upload_id:
                    stored = await db.one(
                        "SELECT data FROM chat_uploads WHERE turn_id=? AND upload_id=?",
                        (turn_id, upload_id),
                    )
                    if stored is not None:
                        data = stored["data"]
                elif item.get("text") is not None:
                    data = item["text"].encode("utf-8")
                elif item.get("kind") == "image" and item.get("frames"):
                    data = base64.b64decode(item["frames"][0])
        if item is None or data is None:
            raise ApiError("attachment_not_found", 404)
        import mimetypes
        import urllib.parse
        name = item.get("name") or f"attachment-{position}"
        mime = item.get("mime") or mimetypes.guess_type(name)[0] or "application/octet-stream"
        is_image = mime.startswith("image/")
        if thumb and is_image:
            data, mime = await image_thumbs.get_or_create_thumbnail(
                db, f"upl:{turn_id}:{position}", turn_id, data, mime,
            )
        encoded_name = urllib.parse.quote(name)
        headers = {
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        }
        if not thumb:
            headers["Content-Disposition"] = f"attachment; filename*=UTF-8''{encoded_name}"
        if is_image:
            cache_hdrs, etag = image_thumbs.cache_headers(request, data)
            headers.update(cache_hdrs)
            if etag and image_thumbs.etag_matches(request, etag):
                return Response(status_code=304, headers=headers)
        else:
            headers["Cache-Control"] = "private, no-store"
        return Response(data, media_type=mime, headers=headers)

    preview_base = "/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}"
    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/live-frame")
    async def live_frame(session_id:str,turn_id:str,job_id:str|None=None,who=Owner):
        if job_id:
            return await tool_access.player_frame(db.tool_runtime,who["owner_id"],session_id,turn_id,job_id)
        return await tool_access.frame(db.tool_runtime,who["owner_id"],session_id,turn_id)

    active_preview_actions = set()
    active_preview_streams = set()
    conversion_slot = asyncio.Semaphore(1)

    async def interactive_context(owner, session_id, turn_id, position):
        async with db.lock:
            session = await session_row(owner, session_id)
            turn = await turn_row(session_id, turn_id)
            if (session["status"] not in {"active", "idle", "expired"} or session["service_id"]
                    or turn["status"] != "completed" or turn["superseded_by_turn_id"]):
                raise ApiError("preview_unavailable", 409)
            row = await db.one(
                "SELECT data FROM reply_artifacts JOIN reply_views USING(turn_id,position) "
                "WHERE turn_id=? AND position=? AND mime=?", (turn_id, position, interactive_view.MIME))
            if not row:
                old = await db.one("SELECT name,data FROM reply_artifacts WHERE turn_id=? AND position=? AND name GLOB '*.marui.json'",
                                   (turn_id, position))
                if old and interactive_view.expense_template(old["name"], old["data"]):
                    return interactive_view.View(template="shared_expense"), "instant" if session["instant"] else "general"
        if not row or not (view := interactive_view.parse(row["data"])):
            raise ApiError("preview_unavailable", 404)
        # Expiry unloads the model thread. Only the fixed, separately authorized ledger UI
        # works from history. Generated code and live streams still require an active session.
        if session["status"] == "expired" and not view.template:
            raise ApiError("session_requires_resume", 409)
        return view, "instant" if session["instant"] else "general"

    @app.get(preview_base + "/controls")
    async def preview_controls(session_id: str, turn_id: str, position: int, who=Owner):
        view, _ = await interactive_context(who["owner_id"], session_id, turn_id, position)
        data=view.controls()
        async with db.lock:
            source=await db.one("""SELECT s.session_id FROM schedule_results r JOIN sessions s ON s.session_id=r.source_session_id
                WHERE r.turn_id=? AND s.owner_id=? AND s.status IN ('active','idle')""",(turn_id,who["owner_id"]))
        data["source_session"]=source["session_id"] if source else session_id
        if view.actions and view.actions[0].connection:
            async with db.lock:
                action=view.actions[0]
                try:
                    card,_,tool=await secure_actions.active(db,who["owner_id"],session_id,turn_id,action)
                except SheetsMcpError as exc:
                    raise ApiError(exc.code,409) from None
                data["secure"]={"name":tool["name"],"target":card["target"],"stored":bool(card["used"])}
                if meta:=card.get("temporary"):
                    data["secure"]["temporary"]=secure_actions.temporary.public(meta)
                if card["used"]:
                    resume = await db.one("SELECT turn_id FROM vault_resumes WHERE card_id=?", (card["id"],))
                    if resume:
                        data["secure"]["resume_turn"] = resume["turn_id"]
        for action in data.get("actions",[]):
            if action.get("tool_id"):
                prefix="card:"+digest(encoded([turn_id,position,action["id"]]))+":"
                async with db.lock:
                    job=await db.one("""SELECT * FROM tool_jobs WHERE owner_id=? AND session_id=? AND turn_id=?
                        AND tool_id=? AND version=? AND request_id LIKE ? ORDER BY created DESC LIMIT 1""",
                        (who["owner_id"],session_id,turn_id,action["tool_id"],action["version"],prefix+"%"))
                    if job:
                        try:
                            await db.tool_runtime.check(job,for_result=True)
                        except SheetsMcpError:
                            continue
                        action["last"]=tool_runtime.receipt(job)
                        if job["result"] and not job["background"]:
                            result=json.loads(db.key_cipher.decrypt(job["result"]))
                            if "_attachments" not in result:
                                action["last"]["result"]=result
        return JSONResponse(data,headers={"Cache-Control":"no-store"})

    async def secure_context(request,who,sid,tid,pos):
        if not secure or (request.url.scheme!="https" and request.headers.get("x-forwarded-proto")!="https"):
            raise ApiError("secure_transport_required",403)
        view,_=await interactive_context(who["owner_id"],sid,tid,pos)
        if not view.actions or not view.actions[0].connection:
            raise ApiError("secure_target_unavailable",409)
        return view.actions[0]

    @app.post(preview_base+"/secure/challenge")
    async def secure_challenge(session_id:str,turn_id:str,position:int,request:Request,who=Owner):
        action=await secure_context(request,who,session_id,turn_id,position)
        try:
            result=await secure_actions.challenge(db,who["owner_id"],session_id,turn_id,position,action)
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None

    @app.post(preview_base+"/secure/deliver")
    async def secure_deliver(session_id:str,turn_id:str,position:int,request:Request,body:dict,who=Owner):
        action=await secure_context(request,who,session_id,turn_id,position)
        try:
            require_browser_origin(request)
            if not who.get("login"):
                raise ApiError("settings_login_required",403)
            async def enqueue(message):
                session = await session_row(who["owner_id"],session_id)
                require_backend(who,session["backend"])
                return await queue(request,session_id,message)
            result=await secure_actions.deliver(db,who["owner_id"],session_id,turn_id,position,action,body,enqueue)
            if result.get("resume_turn"):
                service.wake.set()
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None

    from . import cards

    @app.get(preview_base + "/state")
    async def card_state(session_id: str, turn_id: str, position: int, who=Owner):
        view, _ = await interactive_context(who["owner_id"], session_id, turn_id, position)
        if not (view.inline or view.template):
            raise ApiError("preview_unavailable", 404)
        async with db.lock:
            return await cards.read(db, turn_id, position)

    @app.put(preview_base + "/state")
    async def save_card_state(session_id: str, turn_id: str, position: int, body: interactive_view.StateUpdate, who=Owner):
        view, _ = await interactive_context(who["owner_id"], session_id, turn_id, position)
        if not view.inline or len(encoded(body.state).encode()) > 16384:
            raise ApiError("invalid_card_state", 422)
        async with db.tx():
            if not await cards.save(db, turn_id, position, body.revision, body.state):
                raise ApiError("card_state_conflict", 409)
        return {"revision": body.revision + 1}

    @app.post(preview_base + "/expense/{operation}")
    async def expense_card(session_id: str, turn_id: str, position: int, operation: Literal["refresh","prepare","confirm","cancel"],
                           body: interactive_view.Invocation, who=Owner):
        owner = who["owner_id"]
        view, channel = await interactive_context(owner, session_id, turn_id, position)
        if view.template != "shared_expense" or not can_approve_general_tools(who):
            raise ApiError("skill_operation_denied", 403)
        if not await key_runner.channel_enabled(db, owner, channel):
            raise ApiError("runner_disconnected", 403)
        lock = service.session_lock("expense:" + turn_id + ":" + str(position))
        if lock.locked():
            raise ApiError("preview_busy", 409)
        try:
            async with lock, asyncio.timeout(45):
                return await cards.expense(service, owner, session_id, turn_id, position, operation, body)
        except TimeoutError:
            raise ApiError("preview_result_unknown", 504) from None
        except SheetsMcpError as exc:
            raise ApiError(exc.code, 409) from None

    @app.post(preview_base + "/actions/{action_id}")
    async def preview_action(session_id: str, turn_id: str, position: int, action_id: str,
                             body: interactive_view.Invocation, request: Request, who=Owner):
        owner = who["owner_id"]
        view, channel = await interactive_context(owner, session_id, turn_id, position)
        action = next((item for item in view.actions if item.id == action_id), None)
        if not action or action.connection or set(body.inputs) != {field.id for field in action.inputs}:
            raise ApiError("invalid_preview_action", 422)
        if action.python and not await key_runner.channel_enabled(db, owner, channel):
            raise ApiError("runner_disconnected", 403)
        if owner in active_preview_actions:
            raise ApiError("preview_busy", 409)
        active_preview_actions.add(owner)
        try:
            if action.service_id:
                async with db.tx():
                    session=await session_row(owner,session_id)
                    target=await db.one("SELECT 1 FROM managed_services WHERE owner_id=? AND enabled AND service_id=?",
                                        (owner,action.service_id))
                    relay=not target and any(s["service_id"]==action.service_id for s in await schedules.connected_services(db,owner))
                    if not target and not relay:
                        raise ApiError("service_unavailable",409)
                    identity=(request.url.path,body.request_id,digest(encoded(body.inputs)))
                    task_id=await previous(owner,identity)
                    if not task_id:
                        text=action.message+("\n"+encoded(body.inputs) if body.inputs else "")
                        task_id=await schedules.insert_turn(service,session,"service",text,manual=True,
                                                            target=action.service_id,relay=relay)
                        await remember(owner,identity,task_id)
                    return {"session_id":session_id,"turn_id":task_id,"service":action.service_id,
                            "status":"requested"}
            if action.tool_id:
                try:
                    arguments={}
                    for field in action.inputs:
                        raw=body.inputs[field.id]
                        value=raw if field.kind=="string" else json.loads(raw)
                        if type(value) not in {"string":(str,), "number":(float,int), "boolean":(bool,), "integer":(int,)}[field.kind]:
                            raise ValueError
                        arguments[field.id]=value
                    async with db.lock:
                        session=await session_row(owner,session_id)
                    async with db.tx():
                        cb,proof=await manual_context(owner,session_id,action.tool_id,action.version,arguments,session,request,card=True)
                    marker="card:"+digest(encoded([turn_id,position,action_id]))+":"+body.request_id
                    job=await db.tool_runtime.enqueue(owner,session_id,action.tool_id,action.version,arguments,
                        marker,backend=session["backend"],turn=turn_id,background=False,bound_version=True,operations=cb,secret_proof=proof)
                    result=await db.tool_runtime.wait(job["job_id"],owner,asyncio.Event(),detach=True)
                    if "_attachments" in result:
                        async with db.tx():
                            await db.run("UPDATE tool_jobs SET background=1 WHERE job_id=?",(job["job_id"],))
                        result={"background":True,"job_id":job["job_id"],"status":"completed"}
                    return JSONResponse(result,headers={"Cache-Control":"no-store"})
                except (ValueError,RecursionError):
                    raise ApiError("invalid_preview_action",422) from None
            idem = (request.url.path, body.request_id, digest(encoded(body.inputs)))
            async with db.tx():
                prior = await previous(owner, idem)
                if prior:
                    if view.inline and prior.startswith("result:"):
                        return JSONResponse(json.loads(prior[7:]), headers={"Cache-Control": "no-store"})
                    raise ApiError("preview_already_requested", 409)
                await remember(owner, idem, "dispatched")
            async with asyncio.timeout(30):
                runner = key_runner.SkillRunner(db, owner, channel, asyncio.Event(), timeout_seconds=30)
                result = await runner.run(action.python, body.inputs)
            if len(encoded(result).encode()) > 65536:
                raise ApiError("preview_result_too_large", 413)
            if view.inline:
                async with db.tx():
                    await remember(owner, idem, "result:" + encoded(result))
            return JSONResponse(result, headers={"Cache-Control": "no-store"})
        except TimeoutError:
            raise ApiError("preview_result_unknown", 504) from None
        except SheetsMcpError as exc:
            raise ApiError(exc.code, 409) from None
        finally:
            active_preview_actions.discard(owner)

    @app.post(preview_base + "/player/review")
    async def review_player(session_id:str, turn_id:str, position:int, request:Request, who=Owner):
        vault_transport(request)
        if not who.get("login"):
            raise ApiError("settings_login_required",403)
        owner=who["owner_id"]
        view,channel=await interactive_context(owner,session_id,turn_id,position)
        stream=view.stream
        if not isinstance(stream,interactive_view.ToolStream):
            raise ApiError("invalid_preview_action",422)
        try:
            async with db.lock:
                session=await session_row(owner,session_id)
                turn=await turn_row(session_id,turn_id)
                if turn["ordinal"] < (session["context_start"] or 0):
                    raise ApiError("player_context_expired",409)
                item,temporary=await skill_versions.bound(db,owner,session_id,stream.tool_id,stream.version,channel)
                info=await tool_access.review(db,owner,channel,item,stream.arguments,temporary=temporary)
                nonce=secrets.token_urlsafe(24)
                key=(owner,who["login"],session_id,turn_id,position)
                reviews=db.tool_runtime.stream_reviews
                for k in list(reviews):
                    if reviews[k][0]<=time.monotonic():
                        reviews.pop(k)
                reviews[key]=(time.monotonic()+execution_approval.CONSENT_SECONDS,nonce,info.pop("stamp"),info.pop("proof"),stream)
                return JSONResponse({**info,"nonce":nonce},headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None

    @app.post(preview_base + "/player/start",status_code=202)
    async def start_player(session_id:str,turn_id:str,position:int,request:Request,body:dict,who=Owner):
        vault_transport(request)
        owner=who["owner_id"]
        view,channel=await interactive_context(owner,session_id,turn_id,position)
        key=(owner,who.get("login"),session_id,turn_id,position)
        async with db.lock:
            reviews=db.tool_runtime.stream_reviews
            review=reviews.get(key)
            if (not review or review[0]<=time.monotonic() or review[4]!=view.stream
                    or set(body)-{"nonce","approve","remember"} or body.get("nonce")!=review[1] or body.get("approve") is not True):
                raise ApiError("approval_expired",409)
            _,nonce,stamp,proof,stream=reviews.pop(key)
            session=await session_row(owner,session_id)
        try:
            receipt=await db.tool_runtime.enqueue(owner,session_id,stream.tool_id,stream.version,
                stream.arguments,"live:"+digest(nonce),backend=session["backend"],turn=turn_id,
                background=False,bound_version=True,operations={},secret_proof=proof,stream_stamp=stamp)
            if body.get("remember") is True:
                async with db.tx():
                    target,temporary=await skill_versions.bound(db,owner,session_id,stream.tool_id,stream.version,channel)
                    if target and target.version==stream.version:
                        spec=execution_approval.descriptor(target.tool_id,target.version,target.name,target.entry["operations"],not temporary)
                        current=await execution_approval.state(db,owner,spec,"ask")
                        await execution_approval.remember(db,owner,spec,current)
            return receipt
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None

    @app.post(preview_base + "/live")
    async def preview_live(session_id: str, turn_id: str, position: int, who=Owner):
        owner = who["owner_id"]
        view, channel = await interactive_context(owner, session_id, turn_id, position)

        async def permitted():
            if not await key_runner.channel_enabled(db, owner, channel):
                return False
            async with db.lock:
                return await db.one(
                    "SELECT 1 FROM clients c JOIN sessions s USING(owner_id) JOIN turns t USING(session_id) "
                    "WHERE c.owner_id=? AND c.runner_external_network=1 AND t.turn_id=? "
                    "AND s.status IN ('active','idle') AND t.superseded_by_turn_id IS NULL "
                    "AND (? IS NULL OR c.token_hash=?) "
                    "AND (? IS NULL OR EXISTS(SELECT 1 FROM chat_logins l WHERE l.session_hash=? "
                    "AND l.owner_id=c.owner_id AND l.key_hash=c.token_hash AND l.expires_at>?))",
                    (owner, turn_id, who.get("token_hash"), who.get("token_hash"), who.get("login"), who.get("login"), time.time()))

        if not isinstance(view.stream,interactive_view.Stream) or not await permitted():
            raise ApiError("preview_stream_unavailable", 403)
        if owner in active_preview_streams:
            raise ApiError("preview_busy", 409)
        active_preview_streams.add(owner)
        process = None
        try:
            process = await interactive_view.start_stream(owner, view.stream.source)
            first = await asyncio.wait_for(interactive_view.read_frame(process.stdout), 12)
        except BaseException as exc:
            active_preview_streams.discard(owner)
            if process:
                await interactive_view.close_stream(process)
            if isinstance(exc, (OSError, EOFError, TimeoutError, ValueError, SheetsMcpError, asyncio.LimitOverrunError)):
                raise ApiError("preview_stream_unavailable", 503) from None
            raise

        async def frames():
            try:
                frame = first
                checked = 0
                while True:
                    if time.monotonic() - checked >= 1:
                        if not await permitted():
                            break
                        checked = time.monotonic()
                    yield frame
                    frame = await asyncio.wait_for(interactive_view.read_frame(process.stdout), 8)
            except (EOFError, TimeoutError, ValueError, asyncio.LimitOverrunError):
                return
            finally:
                active_preview_streams.discard(owner)
                await interactive_view.close_stream(process)

        return StreamingResponse(frames(), media_type="text/plain",
                                 headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/artifacts/{position}")
    async def download_artifact(session_id: str, turn_id: str, position: int, request: Request, preview: bool = False, original_image: bool = False, thumb: bool = False, who=Owner):
        async with db.lock:
            await session_row_for_member(who["owner_id"], session_id)
            if re.fullmatch("turn_[0-9a-f]{32}",turn_id):
                job = await db.one("""SELECT * FROM tool_jobs WHERE owner_id=? AND job_id=? AND session_id=?
                    AND request_id NOT LIKE 'scheduled:%' AND background AND status='completed' AND result IS NOT NULL""",
                    (who["owner_id"],turn_id[5:],session_id))
                if job:
                    try:
                        await db.tool_runtime.check(job,for_result=True)
                        files = tool_runtime.attachments(json.loads(db.key_cipher.decrypt(job["result"])),chat=job["channel"] in tool_policy.CHAT_CHANNELS)
                        if preview or thumb or not 0<=position<len(files):
                            raise ApiError("artifact_not_found",404)
                        name,data = files[position]
                        return Response(data,media_type="application/octet-stream",headers={
                            "Content-Disposition":artifact_disposition(name),"Cache-Control":"no-store"})
                    except SheetsMcpError:
                        raise ApiError("artifact_not_found",404)
            await turn_row(session_id, turn_id)
            if not preview and not original_image and not thumb:
                info = await db.one("SELECT name,length(data) AS size FROM reply_artifacts WHERE turn_id=? AND position=?",
                                    (turn_id,position))
                if info and info["size"] > 1024**2:
                    async def chunks():
                        for offset in range(0,info["size"],1024**2):
                            async with db.lock:
                                part = await db.one("""SELECT substr(a.data,?,1048576) AS data FROM reply_artifacts a
                                    JOIN turns t USING(turn_id) JOIN sessions s USING(session_id) JOIN clients c USING(owner_id)
                                    WHERE a.turn_id=? AND a.position=? AND t.session_id=? AND c.owner_id=? AND c.enabled=1
                                      AND a.name=? AND length(a.data)=?""",
                                    (offset+1,turn_id,position,session_id,who["owner_id"],info["name"],info["size"]))
                            if not part:
                                return
                            yield part["data"]
                    return StreamingResponse(chunks(),media_type="application/octet-stream",headers={
                        "Content-Length":str(info["size"]),"Content-Disposition":artifact_disposition(info["name"]),
                        "Cache-Control":"private, no-store","X-Content-Type-Options":"nosniff",
                        "Cross-Origin-Resource-Policy":"same-origin"})
            artifact = await db.one(
                "SELECT name, data, mime FROM reply_artifacts LEFT JOIN reply_views USING(turn_id,position) WHERE turn_id=? AND position=?", (turn_id, position),
            )
        if artifact is None:
            raise ApiError("artifact_not_found", 404)
        if thumb:
            art_mime = artifact["mime"]
            if not art_mime or not art_mime.startswith("image/"):
                raise ApiError("preview_unavailable", 404)
            src_data, src_mime = artifact["data"], art_mime
            if art_mime == "image/heic":
                async with conversion_slot:
                    async with db.lock:
                        row = await db.one("SELECT converted FROM reply_views WHERE turn_id=? AND position=?", (turn_id, position))
                    if not row:
                        raise ApiError("preview_unavailable", 404)
                    converted = row["converted"]
                    if converted is None:
                        try:
                            converted = await asyncio.to_thread(media_preview.convert, artifact["data"], art_mime)
                        except (OSError, ValueError) as exc:
                            raise ApiError("preview_unavailable", 422) from exc
                        async with db.tx():
                            await db.run("UPDATE reply_views SET converted=? WHERE turn_id=? AND position=?", (converted, turn_id, position))
                src_data, src_mime = converted, "image/jpeg"
            thumb_data, thumb_mime = await image_thumbs.get_or_create_thumbnail(
                db, f"art:{turn_id}:{position}", turn_id, src_data, src_mime,
            )
            return reply_views.preview_response(thumb_data, thumb_mime, request)
        if preview:
            if not artifact["mime"]:
                raise ApiError("preview_unavailable", 404)
            if artifact["mime"] == interactive_view.MIME:
                view = interactive_view.parse(artifact["data"])
                if not view:
                    raise ApiError("preview_unavailable", 404)
                return reply_views.preview_response(reply_views.card_html(view), "text/html", request)
            if mime := media_preview.OUTPUT_TYPES.get(artifact["mime"]):
                async with conversion_slot:
                    async with db.lock:
                        row = await db.one("SELECT converted FROM reply_views WHERE turn_id=? AND position=?", (turn_id, position))
                    if not row:
                        raise ApiError("preview_unavailable", 404)
                    data = row["converted"]
                    if data is None:
                        try:
                            data = await asyncio.to_thread(media_preview.convert, artifact["data"], artifact["mime"])
                        except (OSError, ValueError) as exc:
                            raise ApiError("preview_unavailable", 422) from exc
                        async with db.tx():
                            await db.run("UPDATE reply_views SET converted=? WHERE turn_id=? AND position=?", (data, turn_id, position))
                return reply_views.preview_response(data, mime, request)
            return reply_views.preview_response(artifact["data"], artifact["mime"], request)
        mime = "application/octet-stream"
        headers = {
            "Content-Disposition": artifact_disposition(artifact["name"]),
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
        }
        if original_image:
            mime = artifact["mime"]
            if not mime or not mime.startswith("image/"):
                raise ApiError("preview_unavailable", 404)
            cache_hdrs, etag = image_thumbs.cache_headers(request, artifact["data"])
            headers.update(cache_hdrs)
            if etag and image_thumbs.etag_matches(request, etag):
                return Response(status_code=304, headers=headers)
        else:
            headers["Cache-Control"] = "private, no-store"
        return Response(artifact["data"], media_type=mime, headers=headers)

    def merge_turn_inputs(running_row, queued_row):
        def unpack(raw):
            value = json.loads(raw) if raw else ""
            if isinstance(value, dict):
                return value.get("message") or "", list(value.get("attachments") or [])
            return (value or "") if isinstance(value, str) else "", []

        queued_text, queued_files = unpack(queued_row["input"])
        if not running_row:
            return {"message": queued_text, "attachments": queued_files} if queued_files else queued_text
        running_text, running_files = unpack(running_row["input"])
        combined_text = "\n\n".join(part for part in (running_text.strip(), queued_text.strip()) if part)
        all_files = running_files + queued_files
        return {"message": combined_text, "attachments": all_files} if all_files else combined_text

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/send-now", status_code=202)
    async def send_queued_now(request: Request, session_id: str, turn_id: str, who=Owner):
        owner = who["owner_id"]
        async with service.session_lock(session_id):
            async with db.tx():
                session = await session_row(owner, session_id)
                require_backend(who, session["backend"])
                queued_row = await turn_row(session_id, turn_id)
                if await db.one("""SELECT 1 FROM vault_resumes r JOIN turns t USING(turn_id)
                        WHERE t.session_id=? AND (t.turn_id=? OR t.status='running')""",(session_id,turn_id)):
                    raise ApiError("session_busy",409)
                if queued_row["status"] != "queued":
                    raise ApiError("turn_not_queued", 409)
                running_row = await db.one("""
                    SELECT * FROM turns WHERE session_id=? AND status='running' AND marui_request_id IS NULL
                        AND superseded_by_turn_id IS NULL
                        AND NOT EXISTS (SELECT 1 FROM service_batch_parts WHERE part_turn_id=turns.turn_id)
                    ORDER BY ordinal LIMIT 1
                """, (session_id,))
                merged = merge_turn_inputs(running_row, queued_row)
                if isinstance(merged, dict):
                    limit = (await chat_uploads.limit_mib(db, owner)) << 20
                    if sum(map(chat_uploads.stored_bytes, merged["attachments"])) > limit:
                        raise ApiError("chat_attachment_total", 422)
                await service.finish(queued_row, "cancelled", error="cancelled", http_status=409)
                new_tid = await queue(
                    request, session_id, merged,
                    marui_policy=queued_row["marui_policy"],
                    service_route_config=queued_row["service_route_config"],
                    urgent=True,
                )
                await chat_uploads.copy_uploads(db, turn_id, new_tid)
                if running_row:
                    await chat_uploads.copy_uploads(db, running_row["turn_id"], new_tid)
                if queued_row["plan_mode"] is not None or (running_row and running_row["plan_mode"]):
                    await db.run("UPDATE turns SET plan_mode=? WHERE turn_id=?",
                                 (int(bool(queued_row["plan_mode"] or (running_row and running_row["plan_mode"]))),new_tid))
                await db.run("UPDATE turns SET superseded_by_turn_id=? WHERE turn_id=?", (new_tid, turn_id))
                superseded = [turn_id]
                if running_row:
                    running_id = running_row["turn_id"]
                    await db.run("UPDATE turns SET cancel_requested=1, superseded_by_turn_id=? WHERE turn_id=?",
                                 (new_tid, running_id))
                    superseded.insert(0, running_id)
                new_row = await turn_row(session_id, new_tid)
                payload = await current_turn(new_row)
                input_view = turn_input_payload(session_id, new_row)
            service.received.pop(turn_id, None)
            service.received[new_tid] = time.monotonic()
            if running_row and (signal := service.cancel_signals.get(running_id)):
                signal.set()
            service.wake.set()
            return {"turn": payload, "input": input_view, "superseded_turn_ids": superseded}

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/cancel")
    async def cancel(session_id: str, turn_id: str, who=Owner):
        async with db.tx():
            await session_row(who["owner_id"], session_id)
            row = await turn_row(session_id, turn_id)
            if row["status"] == "queued":
                await service.finish(row, "cancelled", error="cancelled", http_status=409)
                service.received.pop(turn_id, None)
                service.mobile_channels.pop(turn_id,None)
            elif row["status"] == "running":
                await db.run("UPDATE turns SET cancel_requested=1 WHERE turn_id=?", (turn_id,))
                signal = service.cancel_signals.get(turn_id)
                if signal:
                    signal.set()
            return await current_turn(await turn_row(session_id, turn_id))

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/vault-reviews/{approval_id}")
    async def review_expired_link(session_id: str, turn_id: str, approval_id: str, body: LinkReview,
                                  request: Request, who=Owner):
        vault_transport(request)
        require_browser_origin(request)
        if not who.get("login") or not can_approve_general_tools(who):
            raise ApiError("settings_login_required",403)
        try:
            async with db.tx():
                session = await session_row(who["owner_id"],session_id)
                require_backend(who,session["backend"])
                turn = await turn_row(session_id,turn_id)
                result = await vault.link_decision(db,session,turn,who["login"],approval_id,body.action,body.nonce)
            return JSONResponse(result,headers={"Cache-Control":"no-store"})
        except SheetsMcpError as exc:
            raise ApiError(exc.code,409) from None

    @app.post("/v1/sessions/{session_id}/turns/{turn_id}/approvals/{approval_id}")
    async def decide_tool(session_id: str, turn_id: str, approval_id: str, body: ToolDecision, request: Request, who=Owner):
        runner_future = renewal = None
        async with db.tx():
            grants = await db.one("SELECT role, shell_access, service_development_access FROM clients WHERE owner_id=? AND enabled=1",
                                  (who["owner_id"],))
            if grants is None:
                raise ApiError("shell_approval_required", 403)
            session = await session_row(who["owner_id"], session_id)
            require_backend(who, session["backend"])
            row = await turn_row(session_id, turn_id)
            if row["status"] != "running" or row["cancel_requested"]:
                raise ApiError("approval_closed", 409)
            if body.decision in ("extend_time", "deny") and service.approvals.decide_time(
                    turn_id, approval_id, body.decision):
                return {"decision": body.decision}
            if body.decision == "extend_time":
                raise ApiError("approval_closed", 409)
            if body.decision=="vault_auto":
                vault_transport(request)
                require_browser_origin(request)
                if not who.get("login") or not can_approve_general_tools(grants):
                    raise ApiError("settings_login_required",403)
                if row["superseded_by_turn_id"] or row["ordinal"] < session["context_start"]:
                    raise ApiError("approval_closed",409)
                try:
                    if not await service.approvals.decide_specific(who["owner_id"],turn_id,approval_id,body.decision):
                        raise ApiError("approval_closed",409)
                except SheetsMcpError as exc:
                    raise ApiError(exc.code,409) from None
            elif body.decision=="vault_renew":
                vault_transport(request)
                require_browser_origin(request)
                if not who.get("login") or not can_approve_general_tools(grants):
                    raise ApiError("settings_login_required",403)
                pending = service.approvals.vault_request(turn_id,approval_id)
                if not pending or row["superseded_by_turn_id"] or row["ordinal"] < session["context_start"]:
                    raise ApiError("approval_closed",409)
                renewal,review = pending
                try:
                    await vault.renew_link(db,session,review)
                except SheetsMcpError as exc:
                    if not renewal.done():
                        renewal.set_result("deny")
                    raise ApiError(exc.code,409) from None
            elif body.decision=="skill_choices":
                if not can_approve_general_tools(grants) or not service.approvals.choose_skills(turn_id,approval_id,body.skills):
                    raise ApiError("approval_closed",409)
            elif body.decision in ("rename","replace"):
                if not service.approvals.resolve_name(turn_id,approval_id,body.decision,body.name):
                    raise ApiError("approval_closed",409)
            elif body.decision in {*execution_approval.MODES,"tool_turn","read_turn"}:
                if not can_approve_general_tools(grants):
                    raise ApiError("service_development_access_required",403)
                if not await service.approvals.decide_specific(who["owner_id"],turn_id,approval_id,body.decision):
                    raise ApiError("approval_closed",409)
            elif body.decision == "allow_service":
                if not can_approve_service_terminal(grants):
                    raise ApiError("shell_approval_required", 403)
                pending = service.approvals.runner_settings_request(turn_id, approval_id)
                if pending is None:
                    raise ApiError("approval_closed", 409)
                runner_future, target = pending
                registration = session["managed_service_id"]
                if registration != target["registration_id"]:
                    raise ApiError("approval_closed", 409)
                current = await managed_service_row(who["owner_id"], registration)
                if not current["enabled"] or not current["ubuntu_runner"] or current["session_id"] != session_id:
                    raise ApiError("approval_closed", 409)
                if (current["revision"] or 0) != target["revision"]:
                    raise ApiError("service_config_changed", 412)
                await db.run("""UPDATE managed_services SET runner_file_mode='auto',runner_shell_mode='auto',
                    updated_at=? WHERE registration_id=? AND owner_id=?""", (time.time(), registration, who["owner_id"]))
                await db.run("""INSERT INTO managed_service_profiles(registration_id,revision) VALUES(?,1)
                    ON CONFLICT(registration_id) DO UPDATE SET revision=revision+1""", (registration,))
                await invalidate_service_cache(db, who["owner_id"], current["service_id"])
            elif not service.approvals.decide(turn_id, approval_id, body.decision,
                                              operator=grants["role"] == "operator",
                                              general_tools=can_approve_general_tools(grants),
                                              service_terminal=can_approve_service_terminal(grants)):
                raise ApiError("approval_closed", 409)
        if renewal is not None and not renewal.done():
            renewal.set_result("vault_renew")
        if runner_future is not None:
            runner_future.set_result("allow_service")
        return {"decision": body.decision}

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/progress")
    async def follow_work(session_id: str, turn_id: str, who=Owner):
        # The original turn's event stream ends at handoff. Watch its children separately.
        async with db.lock:
            session, _shared = await session_row_for_member(who["owner_id"], session_id)
            await turn_row(session_id, turn_id)
            session_owner = session["owner_id"]

        async def follow():
            previous = None
            history_revision = 0
            heartbeat = time.monotonic() + SSE_HEARTBEAT
            while True:
                async with db.lock:
                    state = await db.one("""
                        SELECT t.status IN ('queued','running') OR EXISTS (
                          SELECT 1 FROM chat_plans WHERE turn_id=t.turn_id AND phase IN ('executing','summarizing','planning')
                        ) OR EXISTS (
                          SELECT 1 FROM service_tasks WHERE source_turn_id IN (
                            SELECT t.turn_id UNION ALL SELECT part_turn_id FROM service_batch_parts WHERE batch_turn_id=t.turn_id
                          ) AND status IN ('running','queued')
                        ) AS active FROM turns t JOIN sessions s USING(session_id) JOIN clients c USING(owner_id)
                        WHERE t.turn_id=? AND t.session_id=? AND s.owner_id=? AND c.enabled=1
                    """, (turn_id, session_id, session_owner))
                    if not state:
                        return
                    reports = await task_progress.snapshot(db, turn_id)
                    history = await work_history.snapshot(db, turn_id, history_revision)
                if history:
                    history_revision = history["revision"]
                    yield f"event: work.history\ndata: {encoded(history)}\n\n"
                if reports != previous:
                    yield f"event: work.reports\ndata: {encoded(reports)}\n\n"
                    previous = reports
                if not state["active"]:
                    return
                if time.monotonic() >= heartbeat:
                    yield ": heartbeat\n\n"
                    heartbeat = time.monotonic() + SSE_HEARTBEAT
                await asyncio.sleep(.4)

        return streaming(follow(), turn_id)

    @app.get("/v1/sessions/{session_id}/turns/{turn_id}/events")
    async def replay_events(session_id: str, turn_id: str, work: bool = False,
                            last_event_id: Annotated[int, Header(ge=0, alias="Last-Event-ID")] = 0, who=Owner):
        async with db.lock:
            session, _shared = await session_row_for_member(who["owner_id"], session_id)
            row = await turn_row(session_id, turn_id)
            if row.get("human_only"):
                payload = dict(await current_turn(row, viewer_owner=who["owner_id"]), input=turn_input_payload(session_id, row))
                async def human_done():
                    yield f"event: done\ndata: {encoded(payload)}\n\n"
                return streaming(human_done(), turn_id)
            cursor = await db.one("SELECT MAX(sequence) AS seq FROM events WHERE turn_id=?", (turn_id,))
            if cursor["seq"] is None and row["status"] in TERMINAL:
                raise ApiError("events_expired", 410, "Events unavailable. Retrieve the turn status endpoint.")
            if last_event_id > (cursor["seq"] or 0):
                raise ApiError("invalid_event_cursor", 400)
        return streaming(session_stream(session_id, turn_id, last_event_id,
                          task_progress.LiveJobs(session["owner_id"]) if work else None, who.get("mobile_device","")), turn_id)

    @app.post("/v1/chat/completions")
    async def completion(request: Request, body: Completion, who=Owner):
        provider = "claude" if body.model in {"claude-"+alias for alias in claude_models} else "codex"
        require_backend(who, provider)
        roles = [message.role for message in body.messages]
        if roles not in (["user"], ["system", "user"], ["developer", "user"]):
            raise ApiError("unsupported_message_roles", 501, param="messages")
        if body.stream_options is not None and not body.stream:
            raise ApiError("stream_options_requires_stream", 400)
        owner, idem = who["owner_id"], idempotent(request, body)
        async with db.lock:
            tid = await previous(owner, idem)
        if not tid:
            model = body.model.removeprefix("claude-") if provider == "claude" else await codex.model(body.model)
            spec = Create(backend=provider, model=model, instructions=body.messages[0].content if len(roles) == 2 else None)
            async with db.tx():
                tid = await previous(owner, idem)
                if not tid:
                    sid = await new_session(owner, spec, model, ephemeral=True)
                    tid = await queue(request, sid, body.messages[-1].content)
                    await remember(owner, idem, tid)
                    service.received[tid] = request.state.received
                    service.wake.set()
        async with db.lock:
            row = await db.one("SELECT * FROM turns WHERE turn_id=?", (tid,))
        if not row:
            raise ApiError("turn_not_found", 404)
        sid = row["session_id"]
        base = {"id": "chatcmpl-" + tid.removeprefix("turn_"), "created": int(row["created_at"]), "model": body.model}
        if not body.stream:
            _row, result = await wait_turn(sid, tid)
            return JSONResponse({
                **base, "object": "chat.completion",
                "choices": [{"index": 0, "message": result["message"], "finish_reason": "stop"}],
                "usage": openai_usage(result["usage"]),
            }, headers={"X-Turn-ID": tid})

        def chunk(delta=None, finish=None, *, usage=None):
            message = {**base, "object": "chat.completion.chunk", "choices": [
                {"index": 0, "delta": delta or {}, "finish_reason": finish},
            ] if usage is None else []}
            if body.stream_options and body.stream_options.include_usage:
                message["usage"] = usage
            return "data: " + encoded(message) + "\n\n"

        async def generate():
            yield chunk({"role": "assistant"})
            usage, emitted = None, ""
            async for event in events(sid, tid):
                if event is None:
                    yield ": heartbeat\n\n"
                    continue
                kind = event["event_type"]
                data = json.loads(event["payload"])
                if kind == "message.delta":
                    emitted += data["delta"]
                    yield chunk({"content": data["delta"]})
                elif kind == "message.completed":
                    final = data["message"]["content"]
                    if final.startswith(emitted) and len(final) > len(emitted):
                        yield chunk({"content": final[len(emitted):]})
                    elif not final.startswith(emitted):
                        yield "data: " + encoded(error_data(ApiError("inconsistent_backend_stream", 502))) + "\n\n"
                        return
                elif kind == "usage":
                    usage = openai_usage(data["usage"])
                elif kind == "turn.completed":
                    yield chunk(finish="stop")
                    if body.stream_options and body.stream_options.include_usage and usage is not None:
                        yield chunk(usage=usage)
                    yield "data: [DONE]\n\n"
                    return
                elif kind in {"turn.failed", "turn.cancelled", "turn.timed_out"}:
                    yield "data: " + encoded(error_data(ApiError(data["error"] or "backend_error", 502))) + "\n\n"
                    return

        return streaming(generate(), tid)

    @app.get("/v1/metrics")
    async def metrics(format: Literal["json", "csv"] = "json", who=Owner):
        async with db.lock:
            rows = await db.all("""
                SELECT m.*, s.model FROM metrics m JOIN sessions s USING(session_id) WHERE owner_id=?
                ORDER BY m.rowid DESC LIMIT 10000""", (who["owner_id"],),
            )
        if format == "csv":
            output = io.StringIO()
            writer = csv.writer(output)
            writer.writerow(("request_id", "session_id", "turn_id", "model", "status", "timings", "usage"))
            for row in rows:
                writer.writerow(tuple(row[key] for key in (
                    "request_id", "session_id", "turn_id", "model", "status", "timings", "usage"
                )))
            return PlainTextResponse(output.getvalue(), media_type="text/csv")
        latencies = sorted(value for row in rows if (value := json.loads(row["timings"]).get("e2e_ms")) is not None)
        percentiles = {f"p{q}": latencies[round((len(latencies) - 1) * q / 100)] if latencies else None for q in (50, 95, 99)}
        return {"counts": dict(Counter(row["status"] for row in rows)), "e2e_ms": percentiles,
                "models": dict(Counter(row["model"] for row in rows)),
                "sessions": dict(Counter(row["session_id"] for row in rows)),
                "turns": [{**row, "timings": json.loads(row["timings"]), "usage": json.loads(row["usage"])
                           if row["usage"] else None} for row in rows]}

    @app.get("/metrics")
    async def prometheus(who=Owner):
        if who["role"] != "operator":
            raise ApiError("operator_required", 403)
        async with db.lock:
            rows = await db.all("SELECT status, COUNT(*) AS n FROM turns GROUP BY status")
            active = await db.one("SELECT COUNT(*) AS n FROM sessions WHERE status IN ('active','idle') AND ephemeral=0")
        values = [f'llm_gateway_turns{{status="{row["status"]}"}} {row["n"]}' for row in rows]
        values += [f"llm_gateway_active_sessions {active['n']}", f"llm_gateway_backend_restarts {codex.restarts}"]
        return PlainTextResponse("\n".join(values) + "\n", media_type="text/plain; version=0.0.4")

    return app


app = create_app()
