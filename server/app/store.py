"""SQLite transactions for turns, events, client keys, and recovery."""
import asyncio
import hashlib
import json
import os
import time
from contextlib import ExitStack, asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import aiosqlite
from cryptography.fernet import Fernet

from . import memory_language
from .general_context import AGENTS, GeneralContextStore, SHARED_REVISIONS, merge_shared_rules
from .routing_skill import INSTALL_POLICY

DATA = Path(os.getenv("DATA_DIR", "data"))
TERMINAL = {"completed", "failed", "cancelled", "timed_out", "unknown"}
LEGACY_SKILLS_SCHEMA = """
CREATE TABLE IF NOT EXISTS client_skills (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    skills TEXT NOT NULL, revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS client_service_skill_overrides (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    skill_id TEXT NOT NULL,
    skill_json TEXT NOT NULL,
    PRIMARY KEY (owner_id, skill_id)
);
CREATE TABLE IF NOT EXISTS marui_routing_skills (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    policy TEXT NOT NULL
);
"""
CATALOG_SCHEMA = """CREATE TABLE IF NOT EXISTS skill_catalogs (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    skills TEXT NOT NULL CHECK(json_valid(skills) AND json_type(skills)='array'),
    revision INTEGER NOT NULL,
    ledger_profile TEXT CHECK(ledger_profile IS NULL OR json_valid(ledger_profile))
);"""
SCHEMA = """
CREATE TABLE IF NOT EXISTS auxiliary_cleanup (sid TEXT PRIMARY KEY, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS clients (
    owner_id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, role TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL
);
""" + CATALOG_SCHEMA + """
CREATE TABLE IF NOT EXISTS workspace_permissions (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    rules TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS workspace_setup (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'new', session_id TEXT, revision INTEGER NOT NULL DEFAULT 0,
    last_turn TEXT, pending TEXT
);
CREATE TABLE IF NOT EXISTS key_instruction_updates (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    revision TEXT NOT NULL,
    PRIMARY KEY (owner_id, revision)
);
CREATE TABLE IF NOT EXISTS skill_state (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    registration_id TEXT NOT NULL REFERENCES managed_services ON DELETE CASCADE,
    skill_id TEXT NOT NULL,
    source_session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    item_key TEXT NOT NULL,
    revision INTEGER NOT NULL,
    value_json TEXT NOT NULL,
    updated_at REAL NOT NULL,
    PRIMARY KEY (owner_id, registration_id, skill_id, source_session_id, item_key)
);
CREATE TABLE IF NOT EXISTS web_admin (
    id INTEGER PRIMARY KEY CHECK (id=1), salt BLOB NOT NULL, password_hash BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS chat_logins (
    session_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    key_hash TEXT NOT NULL, expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS chat_logins_expiry ON chat_logins(expires_at);
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients,
    codex_thread_id TEXT UNIQUE, parent_session_id TEXT REFERENCES sessions ON DELETE SET NULL,
    model TEXT NOT NULL, reasoning_effort TEXT, name TEXT, instructions TEXT,
    status TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    last_used_at REAL NOT NULL, ttl_seconds INTEGER NOT NULL,
    ephemeral INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS claude_summaries (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    through_ordinal INTEGER NOT NULL, summary TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS improvements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(owner_id, request_id)
);
CREATE TABLE IF NOT EXISTS calendar_events (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT REFERENCES sessions ON DELETE SET NULL, spec TEXT NOT NULL,
    skip TEXT NOT NULL DEFAULT '[]', revision INTEGER NOT NULL DEFAULT 1, alert_at REAL
);
CREATE INDEX IF NOT EXISTS calendar_owner ON calendar_events(owner_id);
CREATE INDEX IF NOT EXISTS calendar_alerts ON calendar_events(alert_at) WHERE alert_at IS NOT NULL;
CREATE TABLE IF NOT EXISTS calendar_filters (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    personal INTEGER NOT NULL, tools INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS schedules (
    schedule_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    content TEXT NOT NULL,
    repeat_label TEXT, spec TEXT NOT NULL DEFAULT '{}',
    remaining INTEGER, pause_until REAL, retry_at REAL, attempts INTEGER DEFAULT 0,
    next_run_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','paused','completed','cancelled')),
    CHECK(status != 'active' OR next_run_at IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS schedule_due ON schedules(status, next_run_at);
CREATE INDEX IF NOT EXISTS schedules_by_session ON schedules(session_id, status, next_run_at);
CREATE TABLE IF NOT EXISTS service_connections (
    connection_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    service_id TEXT NOT NULL, token_hash TEXT NOT NULL,
    session_id TEXT UNIQUE REFERENCES sessions ON DELETE SET NULL,
    UNIQUE(owner_id, service_id, token_hash)
);
CREATE TABLE IF NOT EXISTS connected_service_settings (
    connection_id TEXT PRIMARY KEY REFERENCES service_connections ON DELETE CASCADE,
    instructions TEXT,
    revision INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS turns (
    ordinal INTEGER PRIMARY KEY AUTOINCREMENT, turn_id TEXT UNIQUE NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    codex_turn_id TEXT, status TEXT NOT NULL, request_id TEXT NOT NULL,
    input TEXT, output TEXT, usage TEXT, error TEXT, error_status INTEGER,
    created_at REAL NOT NULL, started_at REAL, completed_at REAL,
    cancel_requested INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS turn_session_status ON turns(session_id, status, ordinal);
CREATE TABLE IF NOT EXISTS cleanup_policy(id INTEGER PRIMARY KEY,days INTEGER NOT NULL,categories TEXT NOT NULL,last_run REAL NOT NULL);
CREATE TABLE IF NOT EXISTS cleanup_history(created REAL NOT NULL,days INTEGER NOT NULL,automatic INTEGER NOT NULL,removed TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS work_history (
    id INTEGER PRIMARY KEY,
    root_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    source TEXT NOT NULL, action TEXT NOT NULL, tool TEXT NOT NULL, status TEXT NOT NULL,
    job_id TEXT, revision INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS history_by_root ON work_history(root_id, id);
CREATE INDEX IF NOT EXISTS history_by_turn ON work_history(turn_id);
CREATE INDEX IF NOT EXISTS history_by_job ON work_history(job_id) WHERE job_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS work_reports (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    root_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    task_id TEXT, label TEXT NOT NULL, payload TEXT NOT NULL, updated_at REAL NOT NULL, revision INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_by_root ON work_reports(root_id, updated_at);
CREATE TABLE IF NOT EXISTS session_notifications (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    enabled INTEGER NOT NULL, push INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS automation_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    config TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS automation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, detail TEXT, created REAL NOT NULL,
    model TEXT, tokens INTEGER
);
CREATE INDEX IF NOT EXISTS automation_history ON automation_runs(session_id, created);
CREATE TABLE IF NOT EXISTS automation_messages (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    kind TEXT NOT NULL, schedule_id TEXT REFERENCES schedules ON DELETE SET NULL,
    ready REAL, seen INTEGER DEFAULT 0, pushed INTEGER DEFAULT 0, manual INTEGER DEFAULT 0, model TEXT
);
CREATE INDEX IF NOT EXISTS automation_delivery ON automation_messages(ready, seen);
CREATE TABLE IF NOT EXISTS migration_markers(name TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS automation_spaces (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK(purpose IN ('execution','results'))
);
CREATE TABLE IF NOT EXISTS schedule_outbox (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    delivered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS schedule_unsent ON schedule_outbox(delivered) WHERE delivered=0;
CREATE TABLE IF NOT EXISTS schedule_results (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    source_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    source_turn_id TEXT REFERENCES turns(turn_id) ON DELETE SET NULL
);
CREATE TABLE IF NOT EXISTS automation_cards (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    schedule_id TEXT NOT NULL REFERENCES schedules ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS automation_extra_cards (
    turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, position INTEGER NOT NULL,
    schedule_id TEXT NOT NULL REFERENCES schedules ON DELETE CASCADE, PRIMARY KEY(turn_id,position)
);
CREATE TABLE IF NOT EXISTS notification_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id TEXT NOT NULL UNIQUE REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    created REAL NOT NULL, failed INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS push_devices (
    endpoint TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    subscription TEXT NOT NULL, login TEXT REFERENCES chat_logins(session_hash) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS web_push_key (id INTEGER PRIMARY KEY, pem BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS web_sources (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, url TEXT NOT NULL,
    title TEXT NOT NULL, published TEXT, retrieved_at TEXT NOT NULL, excerpt TEXT NOT NULL,
    PRIMARY KEY(turn_id, url)
);
CREATE TABLE IF NOT EXISTS document_resets (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS document_continuations (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    original_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS document_history (
    id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    registration_id TEXT NOT NULL, revision INTEGER NOT NULL, changed REAL NOT NULL,
    before_hash TEXT NOT NULL, after_hash TEXT NOT NULL, summary TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS document_versions ON document_history(owner_id,registration_id,id);
CREATE TABLE IF NOT EXISTS chat_plans (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE, phase TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1, tasks TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS plan_read_proofs (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE, proof TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS plan_direct_answers (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS plan_recovery (
    turn_id TEXT PRIMARY KEY REFERENCES chat_plans(turn_id) ON DELETE CASCADE,
    provider TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0, history TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS plan_phase ON chat_plans(phase);
CREATE TABLE IF NOT EXISTS service_batches (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    general_reply TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS service_batch_parts (
    batch_turn_id TEXT NOT NULL REFERENCES service_batches(turn_id) ON DELETE CASCADE,
    part_turn_id TEXT NOT NULL UNIQUE REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    service_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    PRIMARY KEY (batch_turn_id, position)
);
CREATE TABLE IF NOT EXISTS plan_steps (
    plan_id TEXT NOT NULL REFERENCES chat_plans(turn_id) ON DELETE CASCADE,
    turn_id TEXT NOT NULL UNIQUE REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    target TEXT NOT NULL,
    display_name TEXT NOT NULL,
    PRIMARY KEY (plan_id, position)
);
-- Both kinds of nested turns must remain hidden from user history and attached
-- to the correct parent for permissions, replay, work history and accounting.
CREATE VIEW IF NOT EXISTS turn_parts AS
    SELECT plan_id AS batch_turn_id, turn_id AS part_turn_id, position,
           target AS service_id, display_name FROM plan_steps
    UNION ALL
    SELECT batch_turn_id, part_turn_id, position, service_id, display_name FROM service_batch_parts;
CREATE TABLE IF NOT EXISTS general_model_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    default_backend TEXT, default_model TEXT, default_reasoning_effort TEXT,
    auxiliary_backend TEXT, auxiliary_model TEXT, auxiliary_reasoning_effort TEXT
);
CREATE TABLE IF NOT EXISTS chat_attachment_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients(owner_id) ON DELETE CASCADE,
    limit_mib INTEGER NOT NULL CHECK(limit_mib BETWEEN 1 AND 500)
);
CREATE TABLE IF NOT EXISTS chat_uploads (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    upload_id TEXT NOT NULL, kind TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY(turn_id, upload_id)
);
CREATE INDEX IF NOT EXISTS chat_upload_lookup ON chat_uploads(upload_id);
CREATE TABLE IF NOT EXISTS reply_boundaries (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    answer_start INTEGER NOT NULL CHECK(answer_start>0)
);
CREATE TABLE IF NOT EXISTS reply_images (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY(turn_id, position)
);
CREATE TABLE IF NOT EXISTS image_thumbs (
    cache_key TEXT PRIMARY KEY,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS reply_artifacts (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, name TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY (turn_id, position)
);
CREATE TABLE IF NOT EXISTS reply_views (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, mime TEXT NOT NULL,
    PRIMARY KEY(turn_id, position),
    FOREIGN KEY(turn_id, position) REFERENCES reply_artifacts(turn_id, position) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS card_state (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(turn_id,position),
    FOREIGN KEY(turn_id,position) REFERENCES reply_artifacts(turn_id,position) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS turn_notices (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    code TEXT NOT NULL, PRIMARY KEY(turn_id, code)
);
CREATE TABLE IF NOT EXISTS events (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, event_type TEXT NOT NULL, payload TEXT NOT NULL,
    timestamp REAL NOT NULL, PRIMARY KEY(turn_id, sequence)
);
CREATE TABLE IF NOT EXISTS idempotency (
    owner_id TEXT NOT NULL REFERENCES clients, route TEXT NOT NULL, key TEXT NOT NULL,
    body_hash TEXT NOT NULL, result_reference TEXT NOT NULL, expiry REAL NOT NULL,
    PRIMARY KEY(owner_id, route, key)
);
CREATE TABLE IF NOT EXISTS marui_requests (
    request_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    message TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    claim_id TEXT,
    claimed_at REAL,
    reply TEXT,
    completed_at REAL
);
CREATE INDEX IF NOT EXISTS marui_requests_session ON marui_requests(session_id, status, created_at);
CREATE TABLE IF NOT EXISTS managed_services (
    registration_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    service_id TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    backend TEXT NOT NULL DEFAULT 'codex',
    model TEXT NOT NULL,
    instructions TEXT,
    mcp_connection_ref TEXT,
    ledger_ref TEXT,
    session_id TEXT UNIQUE REFERENCES sessions ON DELETE SET NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    UNIQUE(owner_id, service_id)
);
CREATE TABLE IF NOT EXISTS service_tasks (
    task_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    registration_id TEXT NOT NULL REFERENCES managed_services(registration_id) ON DELETE CASCADE,
    service_id TEXT NOT NULL,
    source_session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    source_turn_id TEXT UNIQUE NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    service_session_id TEXT REFERENCES sessions ON DELETE SET NULL,
    message TEXT NOT NULL,
    status TEXT NOT NULL,
    reply TEXT,
    result_json TEXT,
    created_at REAL NOT NULL,
    started_at REAL,
    completed_at REAL
);
CREATE TABLE IF NOT EXISTS terminal_storage_scopes (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, scope TEXT NOT NULL UNIQUE
);
CREATE TABLE IF NOT EXISTS terminal_storage_cleanup (scope TEXT PRIMARY KEY);
CREATE TRIGGER IF NOT EXISTS terminal_storage_revoked AFTER DELETE ON terminal_storage_scopes
BEGIN INSERT OR IGNORE INTO terminal_storage_cleanup VALUES (OLD.scope); END;
CREATE TABLE IF NOT EXISTS terminal_projects (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE, project TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS terminal_project_catalog (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    project TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, updated_at REAL NOT NULL,
    PRIMARY KEY(owner_id, project)
);
CREATE TABLE IF NOT EXISTS terminal_activity (
    id INTEGER PRIMARY KEY, task_id TEXT NOT NULL REFERENCES service_tasks ON DELETE CASCADE,
    at REAL NOT NULL, text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS terminal_activity_by_task ON terminal_activity(task_id, id);
CREATE TABLE IF NOT EXISTS managed_service_profiles (
    registration_id TEXT PRIMARY KEY REFERENCES managed_services ON DELETE CASCADE,
    display_name TEXT,
    skill_ids TEXT NOT NULL DEFAULT '[]',
    mcp_bindings TEXT NOT NULL DEFAULT '[]',
    revision INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS service_tasks_status ON service_tasks(status, created_at);
CREATE TABLE IF NOT EXISTS ledger_drafts (
    draft_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    registration_id TEXT NOT NULL REFERENCES managed_services(registration_id) ON DELETE CASCADE,
    source_session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    source_turn_id TEXT REFERENCES turns(turn_id) ON DELETE SET NULL,
    version INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL,
    transaction_id TEXT UNIQUE NOT NULL,
    payload_json TEXT NOT NULL,
    sheet_result_json TEXT,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS ledger_drafts_owner ON ledger_drafts(owner_id, registration_id, status);
CREATE TABLE IF NOT EXISTS metrics (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    request_id TEXT NOT NULL, session_id TEXT NOT NULL, status TEXT NOT NULL,
    timings TEXT NOT NULL, usage TEXT
);
CREATE TABLE IF NOT EXISTS memory_language_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    language TEXT NOT NULL CHECK(language IN ('english','conversation'))
);
CREATE TABLE IF NOT EXISTS general_cache_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    enabled INTEGER NOT NULL DEFAULT 1,
    service_session_cache_enabled INTEGER NOT NULL DEFAULT 1,
    disabled_service_ids TEXT NOT NULL DEFAULT '[]',
    default_backend TEXT,
    default_model TEXT,
    auxiliary_backend TEXT,
    auxiliary_model TEXT,
    auxiliary_reasoning_effort TEXT,
    default_reasoning_effort TEXT,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS service_response_cache (
    cache_id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    service_id TEXT NOT NULL,
    display_name TEXT NOT NULL,
    source_type TEXT NOT NULL,
    query TEXT NOT NULL,
    reply TEXT NOT NULL,
    ttl_tier TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS service_response_cache_owner ON service_response_cache(owner_id, service_id, expires_at);
"""
# Additive metadata only. Legacy v48 binaries can still read and update skill_catalogs.
# The index is never a source of code, secrets or execution authority.
SCHEMA += """
CREATE TABLE IF NOT EXISTS tool_remote (
    registration_id TEXT PRIMARY KEY REFERENCES managed_services ON DELETE CASCADE,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, stamp TEXT NOT NULL, items TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS secure_targets (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, connection TEXT NOT NULL,
    url TEXT NOT NULL, scheme TEXT NOT NULL, revision TEXT NOT NULL, PRIMARY KEY(owner_id,connection)
);
CREATE TABLE IF NOT EXISTS tool_records (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, scope TEXT NOT NULL, item TEXT NOT NULL, revision INTEGER NOT NULL,
    current INTEGER NOT NULL, body BLOB, updated REAL NOT NULL, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
    PRIMARY KEY(owner_id,tool_id,scope,item,revision)
);
CREATE TABLE IF NOT EXISTS tool_media (
    owner_id TEXT NOT NULL, connection TEXT NOT NULL, mime TEXT NOT NULL, PRIMARY KEY(owner_id,connection),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tool_endpoints (
    owner_id TEXT NOT NULL, connection TEXT NOT NULL, method TEXT NOT NULL, url TEXT NOT NULL,
    fields TEXT NOT NULL, auth INTEGER NOT NULL, PRIMARY KEY(owner_id,connection),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tool_grants (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, connection TEXT NOT NULL, revision TEXT NOT NULL,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
    context_start INTEGER, cipher BLOB NOT NULL, created REAL NOT NULL,
    UNIQUE(owner_id,connection,tool_id),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS secure_challenges (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, revision TEXT NOT NULL, token TEXT NOT NULL, expires REAL NOT NULL, created REAL NOT NULL,
    PRIMARY KEY(owner_id,turn_id,position)
);
CREATE TABLE IF NOT EXISTS secure_outcomes (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, revision TEXT NOT NULL, token TEXT NOT NULL, outcome TEXT NOT NULL,
    PRIMARY KEY(owner_id,turn_id,position)
);
CREATE TABLE IF NOT EXISTS tool_diagnostics (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
    version TEXT NOT NULL, run_id TEXT NOT NULL, status TEXT NOT NULL, reason TEXT, checked REAL,
    PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE IF NOT EXISTS tool_install_receipts (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, channel TEXT NOT NULL,
    name TEXT NOT NULL, status TEXT NOT NULL, error TEXT, tool_id TEXT, version TEXT, created REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS receipt_owner ON tool_install_receipts(owner_id,created);
CREATE TABLE IF NOT EXISTS sdk_request_archive (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_name TEXT, capability TEXT, created REAL, status TEXT
);
CREATE TABLE IF NOT EXISTS first_use_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, operations TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS temporary_scripts (
    session_id TEXT REFERENCES sessions ON DELETE CASCADE, tool_id TEXT, version TEXT,
    skill TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS tool_development_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    retries INTEGER NOT NULL, service_register INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_check_leases (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    token TEXT NOT NULL, expires REAL NOT NULL, PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS session_tools (
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, channel TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE, skill TEXT NOT NULL, PRIMARY KEY(session_id,name)
);
CREATE TABLE IF NOT EXISTS session_tool_settings (
    session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, mode TEXT NOT NULL DEFAULT 'on_demand',
    revision INTEGER NOT NULL DEFAULT 0, diagnosis TEXT, PRIMARY KEY(session_id,name),
    FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS session_tool_history (
    sequence INTEGER PRIMARY KEY, session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE,
    version TEXT NOT NULL, skill TEXT NOT NULL, changed_at REAL NOT NULL, reason TEXT NOT NULL,
    FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS session_tool_versions ON session_tool_history(session_id,name,sequence);
CREATE TABLE IF NOT EXISTS tool_shares (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, name TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
    UNIQUE(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS runner_downloads (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    expires REAL NOT NULL, request TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_verification (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    environment INTEGER NOT NULL, used INTEGER NOT NULL, PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS tool_checks (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    origin TEXT NOT NULL, status TEXT NOT NULL, error TEXT, updated REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS tool_jobs (
    job_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, request_id TEXT NOT NULL, tool_id TEXT NOT NULL,
    version TEXT NOT NULL, name TEXT NOT NULL, channel TEXT NOT NULL, backend TEXT NOT NULL, priority INTEGER NOT NULL,
    created REAL NOT NULL, expires REAL NOT NULL, started REAL, finished REAL, timeout INTEGER NOT NULL,
    status TEXT NOT NULL, cancel INTEGER NOT NULL DEFAULT 0, binding TEXT, approval TEXT NOT NULL,
    payload BLOB, result BLOB, error TEXT, background INTEGER NOT NULL, bridge INTEGER NOT NULL,
    UNIQUE(owner_id,session_id,request_id)
);
CREATE TABLE IF NOT EXISTS skill_trial_coverage (
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    report TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS skill_negative_results (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tool_network_jobs (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS scheduled_tool_runs (
    id TEXT PRIMARY KEY, schedule_id TEXT REFERENCES schedules ON DELETE SET NULL, marker TEXT NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, title TEXT NOT NULL,
    spec TEXT NOT NULL, created REAL NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL,
    version TEXT NOT NULL, channel TEXT NOT NULL, target TEXT NOT NULL,
    history_id INTEGER UNIQUE REFERENCES automation_runs ON DELETE SET NULL,
    expires REAL, finished REAL, upgraded INTEGER NOT NULL DEFAULT 0,
    approval_turn TEXT UNIQUE REFERENCES turns(turn_id) ON DELETE SET NULL,
    job_id TEXT UNIQUE, delivery TEXT NOT NULL DEFAULT 'none',
    delivery_turn TEXT UNIQUE REFERENCES turns(turn_id) ON DELETE SET NULL,
    attempts INTEGER NOT NULL DEFAULT 0, retry_at REAL NOT NULL DEFAULT 0,
    UNIQUE(schedule_id,marker)
);
CREATE TABLE IF NOT EXISTS schedule_reviews (
    id TEXT PRIMARY KEY REFERENCES scheduled_tool_runs ON DELETE CASCADE,
    parent TEXT REFERENCES scheduled_tool_runs(id) ON DELETE SET NULL, depth INTEGER NOT NULL DEFAULT 0,
    binding TEXT, summary TEXT
);
CREATE VIEW IF NOT EXISTS unfinished_tool_runs AS
 WITH RECURSIVE needed(id) AS (
    SELECT id FROM scheduled_tool_runs WHERE finished IS NULL OR delivery IN ('review','pending')
    UNION
    SELECT r.parent FROM schedule_reviews r JOIN needed n ON n.id=r.id WHERE r.parent IS NOT NULL
 )
 SELECT id,history_id,job_id FROM scheduled_tool_runs JOIN needed USING(id);
CREATE INDEX IF NOT EXISTS schedule_tool_wait ON scheduled_tool_runs(state,expires);
CREATE INDEX IF NOT EXISTS schedule_tool_outbox ON scheduled_tool_runs(delivery);
CREATE TABLE IF NOT EXISTS tool_file_inputs (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS tool_jobs_queue ON tool_jobs(status,created);
CREATE INDEX IF NOT EXISTS tool_jobs_session ON tool_jobs(owner_id,session_id,created);
CREATE TABLE IF NOT EXISTS service_tool_switch (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, enabled INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS execution_preferences (
    owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    tool_id TEXT NOT NULL, stamp TEXT NOT NULL, activation INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('auto','ask','conditional','inherit')),
    revision TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE IF NOT EXISTS tool_rules (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, revision INTEGER NOT NULL, rules TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_attachment_purposes (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, purpose TEXT NOT NULL, PRIMARY KEY(turn_id,position),
    FOREIGN KEY(turn_id,position) REFERENCES reply_artifacts(turn_id,position) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS tool_daily (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    day INTEGER NOT NULL, calls INTEGER NOT NULL, successes INTEGER NOT NULL, elapsed REAL NOT NULL, last_used REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,channel,day)
);
CREATE INDEX IF NOT EXISTS tool_daily_age ON tool_daily(day);
CREATE TABLE IF NOT EXISTS tool_request_days (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    day INTEGER NOT NULL, request_hash TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,channel,request_hash)
);
CREATE INDEX IF NOT EXISTS tool_request_age ON tool_request_days(day);
CREATE TABLE IF NOT EXISTS tool_optimization_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    policy TEXT NOT NULL, next_run REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_auto_load (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    PRIMARY KEY(owner_id,tool_id,channel)
);
CREATE TABLE IF NOT EXISTS tool_optimizations (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    marker TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, state TEXT NOT NULL, report TEXT NOT NULL,
    turn_id TEXT UNIQUE REFERENCES turns(turn_id) ON DELETE SET NULL, UNIQUE(owner_id,marker)
);
CREATE UNIQUE INDEX IF NOT EXISTS one_optimizer_per_key ON tool_optimizations(owner_id) WHERE state IN ('queued','running');
CREATE TABLE IF NOT EXISTS tool_optimization_requests (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, marker TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES tool_optimizations(id) ON DELETE CASCADE,
    PRIMARY KEY(owner_id,marker)
);
CREATE TABLE IF NOT EXISTS tool_disk_alerts (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_notices (
    id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, message TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_trash (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, trash TEXT NOT NULL, channel TEXT NOT NULL,
    path TEXT NOT NULL, token TEXT NOT NULL, tree TEXT NOT NULL, removed REAL NOT NULL, PRIMARY KEY(owner_id,trash)
);
CREATE TABLE IF NOT EXISTS tool_counts (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, calls INTEGER NOT NULL,
    successes INTEGER NOT NULL, elapsed REAL NOT NULL, last_used REAL NOT NULL, PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE IF NOT EXISTS tool_invocations (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    channel TEXT NOT NULL, finished REAL NOT NULL, elapsed REAL NOT NULL, success INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS tool_invocations_finished ON tool_invocations(finished);
CREATE INDEX IF NOT EXISTS tool_invocations_owner ON tool_invocations(owner_id);
CREATE TABLE IF NOT EXISTS tool_library_index (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    source_hash TEXT NOT NULL, report TEXT NOT NULL, indexed_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tool_library_versions (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, first_seen REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS tool_source_files (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    sha TEXT NOT NULL, content TEXT NOT NULL,
    PRIMARY KEY(owner_id,sha)
);
CREATE TABLE IF NOT EXISTS tool_snapshots (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, entry TEXT NOT NULL, hashes TEXT NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE IF NOT EXISTS tool_activations (
    owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, revision INTEGER NOT NULL,
    version TEXT NOT NULL, changed_at REAL NOT NULL, reason TEXT NOT NULL,
    sequence INTEGER NOT NULL, PRIMARY KEY(owner_id,tool_id,sequence),
    FOREIGN KEY(owner_id,tool_id,version) REFERENCES tool_snapshots ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS markdown_commits(id TEXT PRIMARY KEY);
CREATE TABLE IF NOT EXISTS markdown_versions(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 scope TEXT NOT NULL, path TEXT NOT NULL, original TEXT, revision TEXT, actor TEXT NOT NULL,
 reason TEXT NOT NULL, changed REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS markdown_lookup ON markdown_versions(owner_id,scope,path,id);
CREATE TABLE IF NOT EXISTS markdown_receipts(
 root TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, scope TEXT, signature TEXT, receipt TEXT,
 PRIMARY KEY(root,scope,signature)
);
CREATE TABLE IF NOT EXISTS markdown_grants(
 root TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, registration TEXT, path TEXT,
 PRIMARY KEY(root,registration,path)
);
CREATE TABLE IF NOT EXISTS friendships (
    friendship_id TEXT PRIMARY KEY,
    requester_owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    addressee_owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('pending','accepted','rejected')),
    shared_session_id TEXT UNIQUE REFERENCES sessions(session_id) ON DELETE SET NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    accepted_at REAL
);
CREATE INDEX IF NOT EXISTS friendships_requester ON friendships(requester_owner_id, status);
CREATE INDEX IF NOT EXISTS friendships_addressee ON friendships(addressee_owner_id, status);
CREATE TABLE IF NOT EXISTS shared_messages (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    message_id TEXT UNIQUE NOT NULL,
    friendship_id TEXT NOT NULL REFERENCES friendships(friendship_id) ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    sender_type TEXT NOT NULL CHECK(sender_type IN ('user','ai','system')),
    sender_owner_id TEXT REFERENCES clients(owner_id) ON DELETE SET NULL,
    sender_name TEXT NOT NULL,
    content TEXT NOT NULL,
    turn_id TEXT REFERENCES turns(turn_id) ON DELETE SET NULL,
    ai_triggered INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS shared_messages_session ON shared_messages(session_id, seq);
CREATE UNIQUE INDEX IF NOT EXISTS shared_messages_turn_ai ON shared_messages(turn_id) WHERE sender_type='ai' AND turn_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS mobile_sessions(
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    device TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS mobile_installations(
    owner TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    device TEXT NOT NULL, seen INTEGER NOT NULL, days INTEGER NOT NULL DEFAULT 30,
    PRIMARY KEY(owner,device)
);
CREATE TABLE IF NOT EXISTS mobile_executions(
    owner TEXT NOT NULL, device TEXT NOT NULL, origin TEXT NOT NULL, id TEXT NOT NULL,
    sid TEXT NOT NULL UNIQUE REFERENCES sessions(session_id) ON DELETE CASCADE,
    paused INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,device,origin,id),
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE TRIGGER IF NOT EXISTS release_phone_execution AFTER DELETE ON mobile_executions
BEGIN
    DELETE FROM sessions WHERE session_id=OLD.sid AND owner_id=OLD.owner;
END;
CREATE TABLE IF NOT EXISTS mobile_schedules(
    owner TEXT NOT NULL, device TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    id TEXT NOT NULL, binding TEXT NOT NULL, clock TEXT NOT NULL, last_due INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,device,sid,id),
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS mobile_recurrences(
    owner TEXT NOT NULL, device TEXT NOT NULL, sid TEXT NOT NULL, id TEXT NOT NULL,
    rule TEXT NOT NULL, next_due INTEGER NOT NULL, remaining INTEGER, pending INTEGER,
    PRIMARY KEY(owner,device,sid,id),
    FOREIGN KEY(owner,device,sid,id) REFERENCES mobile_schedules(owner,device,sid,id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS mobile_results(
    owner TEXT NOT NULL, device TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    at INTEGER NOT NULL, payload BLOB NOT NULL,
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS mobile_recent ON mobile_results(owner,device,sid,at);
CREATE TABLE IF NOT EXISTS mobile_nonces(id TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS lab_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients(owner_id) ON DELETE CASCADE,
    shared_ai_include_context INTEGER NOT NULL DEFAULT 1 CHECK(shared_ai_include_context IN (0, 1)),
    updated_at REAL NOT NULL
);
"""

SCHEMA_VERSION = 57


def uid(prefix):
    return prefix + "_" + uuid4().hex


def utc(value):
    if value is None:
        return None
    return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")


def encoded(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=False)


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class Store:
    def __init__(self, path=DATA):
        self.path = path
        self.lock = asyncio.Lock()
        self.tool_database_locks = {}
        self.general_context = GeneralContextStore(Path(path))

    async def open(self):
        self.path.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.path.chmod(0o700)
        self.db = await aiosqlite.connect(self.path / "gateway.sqlite3", isolation_level=None)
        self.db.row_factory = aiosqlite.Row
        await self.db.execute("PRAGMA busy_timeout=5000")
        await self.db.execute("PRAGMA foreign_keys=ON")
        await self.db.execute("PRAGMA secure_delete=ON")
        await self.db.execute("PRAGMA journal_mode=WAL")
        try:
            version = (await self.one("PRAGMA user_version"))["user_version"]
            from . import session_skills, skill_storage
            from .skill_history import SCHEMA as history_tables, migrate as migrate_skills
            from .vault import SCHEMA as vault_tables
            from .android_push import SCHEMA as android_tables
            await self.db.executescript("BEGIN IMMEDIATE;\n" + SCHEMA + android_tables + vault_tables + history_tables + session_skills.SCHEMA + skill_storage.SCHEMA + (LEGACY_SKILLS_SCHEMA if version < 37 else ""))
            version = (await self.one("PRAGMA user_version"))["user_version"]
            if version > SCHEMA_VERSION:
                raise RuntimeError("Unsupported database version")
            if version < 47:
                # Earlier migrations also use load/save, so convert the catalog first.
                from .skill_files import migrate_snapshots
                await migrate_snapshots(self)
            if version < 2:
                await self.db.execute("ALTER TABLE clients ADD COLUMN purpose TEXT")
            if version < 3:
                await self.db.execute("ALTER TABLE sessions ADD COLUMN backend TEXT NOT NULL DEFAULT 'codex'")
                await self.db.execute("ALTER TABLE sessions ADD COLUMN antigravity_session_id TEXT")
                await self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS sessions_antigravity ON sessions(antigravity_session_id)")
            if version < 4:
                await self.db.execute("ALTER TABLE clients ADD COLUMN antigravity_access INTEGER NOT NULL DEFAULT 0")
            if version < 5:
                await self.db.execute("ALTER TABLE clients ADD COLUMN codex_access INTEGER NOT NULL DEFAULT 1")
            if version < 6:
                await self.db.execute("ALTER TABLE clients ADD COLUMN shell_access INTEGER NOT NULL DEFAULT 0")
            if version < 7:
                await self.db.execute("ALTER TABLE clients ADD COLUMN default_instructions TEXT")
            if version < 8:
                await self.db.execute("ALTER TABLE clients ADD COLUMN marui_execution INTEGER NOT NULL DEFAULT 0")
                await self.db.execute("ALTER TABLE sessions ADD COLUMN marui_seen_at REAL")
                await self.db.execute("ALTER TABLE turns ADD COLUMN marui_request_id TEXT")
            if version < 9:
                await self.db.execute("ALTER TABLE turns ADD COLUMN marui_auto_route INTEGER NOT NULL DEFAULT 0")
                await self.db.execute(
                    "ALTER TABLE marui_requests ADD COLUMN source_turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE"
                )
                await self.db.execute("CREATE UNIQUE INDEX marui_requests_source_turn ON marui_requests(source_turn_id)")
            if version < 10:
                await self.db.execute("ALTER TABLE clients ADD COLUMN token_ciphertext BLOB")
            if version < 11:
                await self.db.execute("ALTER TABLE turns ADD COLUMN marui_policy TEXT")
                await self.db.execute("""
                    INSERT INTO marui_routing_skills (owner_id, policy)
                    SELECT owner_id, ? FROM clients WHERE enabled=1 AND marui_execution=1
                    ON CONFLICT(owner_id) DO NOTHING
                """, (INSTALL_POLICY.model_dump_json(),))
            if version < 12:
                await self.db.execute("ALTER TABLE sessions ADD COLUMN service_connection_id TEXT REFERENCES service_connections ON DELETE SET NULL")
            if version < 13:
                await self.db.execute("ALTER TABLE sessions ADD COLUMN managed_service_id TEXT REFERENCES managed_services(registration_id) ON DELETE SET NULL")
                await self.db.execute("ALTER TABLE turns ADD COLUMN service_route_config TEXT")
                await self.db.execute("ALTER TABLE turns ADD COLUMN service_task_id TEXT")
            if version < 14:
                await self.db.execute("ALTER TABLE clients ADD COLUMN ledger_execution INTEGER NOT NULL DEFAULT 0")
            if version < 15:
                await self.db.execute("ALTER TABLE sessions ADD COLUMN service_config_revision INTEGER NOT NULL DEFAULT 0")
            if version < 16:
                await self.db.execute("ALTER TABLE sessions ADD COLUMN service_tool_signature TEXT")
                await self.db.execute("ALTER TABLE service_tasks ADD COLUMN route_intent TEXT NOT NULL DEFAULT 'legacy'")
            if version < 17:
                from .managed_services import normalize_mcp_bindings
                # Skill overrides are migrated once, with their owner, at version 37.
                for row in await self.all("""
                    SELECT p.registration_id, p.mcp_bindings, m.mcp_connection_ref
                    FROM managed_service_profiles p
                    JOIN managed_services m USING (registration_id)
                """):
                    normalized = normalize_mcp_bindings(row["mcp_bindings"], row["mcp_connection_ref"])
                    await self.db.execute(
                        "UPDATE managed_service_profiles SET mcp_bindings=? WHERE registration_id=?",
                        (encoded(normalized), row["registration_id"]),
                    )
                await self.db.execute("PRAGMA user_version=17")
            if version < 18:
                from .skill_runtime import TERMINAL_SKILL_ID, terminal_skill

                for row in await self.all("SELECT owner_id, skills FROM client_skills"):
                    skills = json.loads(row["skills"])
                    if any(item.get("id") == TERMINAL_SKILL_ID for item in skills):
                        continue
                    terminal = terminal_skill()
                    names = {item["name"].casefold() for item in skills}
                    suffix = 2
                    while terminal["name"].casefold() in names:
                        terminal["name"] = f"Terminal {suffix}"
                        suffix += 1
                    await self.db.execute(
                        "UPDATE client_skills SET skills=?, revision=revision+1 WHERE owner_id=?",
                        (encoded([*skills, terminal]), row["owner_id"]),
                    )
                await self.db.execute("PRAGMA user_version=18")
            if version < 19:
                from .skill_runtime import TERMINAL_SKILL_ID, terminal_skill

                output_field = terminal_skill()["tools"]["terminal_run_code"]["input_schema"]["properties"]["output_files"]
                for row in await self.all("SELECT owner_id, skills FROM client_skills"):
                    skills = json.loads(row["skills"])
                    updated = False
                    for skill in skills:
                        if skill.get("id") != TERMINAL_SKILL_ID:
                            continue
                        file = next((item for item in skill.get("files", []) if item["path"] == "scripts.json"), None)
                        if not file:
                            continue
                        entries = json.loads(file["content"])
                        entry = entries.get("terminal_run_code", {})
                        properties = entry.get("input_schema", {}).get("properties")
                        if "terminal.run" in entry.get("operations", []) and isinstance(properties, dict) and "output_files" not in properties:
                            properties["output_files"] = output_field
                            file["content"] = json.dumps(entries, ensure_ascii=False, indent=2)
                            updated = True
                    if updated:
                        await self.db.execute("UPDATE client_skills SET skills=?, revision=revision+1 WHERE owner_id=?",
                                              (encoded(skills), row["owner_id"]))
                await self.db.execute("PRAGMA user_version=19")
            if version < 20:
                # Retain historic client text in place. New workspaces never import legacy Markdown.
                await self.db.execute("PRAGMA user_version=20")
            if version < 21:
                columns = await self.all("PRAGMA table_info(sessions)")
                if not any(column["name"] == "pinned_at" for column in columns):
                    await self.db.execute("ALTER TABLE sessions ADD COLUMN pinned_at REAL")
                await self.db.execute("PRAGMA user_version=21")
            if version < 22:
                columns = await self.all("PRAGMA table_info(turns)")
                if not any(column["name"] == "urgent" for column in columns):
                    await self.db.execute("ALTER TABLE turns ADD COLUMN urgent INTEGER NOT NULL DEFAULT 0")
                await self.db.execute("PRAGMA user_version=22")
            if version < 23:
                columns = await self.all("PRAGMA table_info(turns)")
                if not any(column["name"] == "superseded_by_turn_id" for column in columns):
                    await self.db.execute("ALTER TABLE turns ADD COLUMN superseded_by_turn_id TEXT")
                await self.db.execute("PRAGMA user_version=23")
            if version < 24:
                await self.db.execute("PRAGMA user_version=24")
            if version < 25:
                columns = {column["name"] for column in await self.all("PRAGMA table_info(general_cache_settings)")}
                if "default_backend" not in columns:
                    await self.db.execute("ALTER TABLE general_cache_settings ADD COLUMN default_backend TEXT")
                if "default_model" not in columns:
                    await self.db.execute("ALTER TABLE general_cache_settings ADD COLUMN default_model TEXT")
                if "default_reasoning_effort" not in columns:
                    await self.db.execute("ALTER TABLE general_cache_settings ADD COLUMN default_reasoning_effort TEXT")
                await self.db.execute("PRAGMA user_version=25")
            if version < 26:
                columns = {column["name"] for column in await self.all("PRAGMA table_info(general_cache_settings)")}
                if "service_session_cache_enabled" not in columns:
                    await self.db.execute(
                        "ALTER TABLE general_cache_settings ADD COLUMN service_session_cache_enabled INTEGER NOT NULL DEFAULT 1"
                    )
                await self.db.execute("PRAGMA user_version=26")
            if version < 27:
                columns = {column["name"] for column in await self.all("PRAGMA table_info(clients)")}
                if "general_tool_access" not in columns:
                    await self.db.execute("ALTER TABLE clients ADD COLUMN general_tool_access INTEGER NOT NULL DEFAULT 0")
                if "general_tool_approval_mode" not in columns:
                    await self.db.execute("ALTER TABLE clients ADD COLUMN general_tool_approval_mode TEXT NOT NULL DEFAULT 'ask'")
                await self.db.execute("PRAGMA user_version=27")
            if version < 30:
                columns = {column["name"] for column in await self.all("PRAGMA table_info(sessions)")}
                if "general_memory_tools" not in columns:
                    await self.db.execute("ALTER TABLE sessions ADD COLUMN general_memory_tools INTEGER NOT NULL DEFAULT 0")
                await self.db.execute("PRAGMA user_version=30")
            if version < 31:
                columns = {c["name"] for c in await self.all("PRAGMA table_info(turns)")}
                if "plan_mode" not in columns:
                    await self.db.execute("ALTER TABLE turns ADD COLUMN plan_mode INTEGER")
                await self.db.execute("PRAGMA user_version=31")
            if version < 32:
                columns = {c["name"] for c in await self.all("PRAGMA table_info(chat_plans)")}
                for field in ("preview", "repair_reason"):
                    if field not in columns:
                        await self.db.execute(f"ALTER TABLE chat_plans ADD COLUMN {field} TEXT")
                await self.db.execute("PRAGMA user_version=32")
            if version < 33:
                from .skill_runtime import terminal_skill
                # Update only the previously shipped text; retain user-authored skill instructions.
                for row in await self.all("SELECT owner_id, skills FROM client_skills"):
                    skills = json.loads(row["skills"])
                    for skill in skills:
                        if skill.get("id") == "terminal" and digest(skill.get("content", "")) == "28638f12123a0b4c4ae39629aadeff59d0c3b3c66760df69775d0a3bb109b4e1":
                            skill["content"] = terminal_skill()["content"]
                            await self.db.execute("UPDATE client_skills SET skills=?, revision=revision+1 WHERE owner_id=?",
                                                  (encoded(skills), row["owner_id"]))
                            break
                await self.db.execute("PRAGMA user_version=33")
            if version < 34:
                columns = await self.all("PRAGMA table_info(managed_services)")
                if not any(column["name"] == "ubuntu_runner" for column in columns):
                    await self.db.execute("ALTER TABLE managed_services ADD COLUMN ubuntu_runner INTEGER NOT NULL DEFAULT 0")
                await self.db.execute("PRAGMA user_version=34")
            if version < 35:
                for table, definitions in (
                    ("sessions", ("context_start INTEGER DEFAULT 0",)),
                    ("turns", ("context_event TEXT", "context_tokens INTEGER")),
                ):
                    columns = {c["name"] for c in await self.all(f"PRAGMA table_info({table})")}
                    for definition in definitions:
                        if definition.split()[0] not in columns:
                            await self.db.execute(f"ALTER TABLE {table} ADD COLUMN {definition}")
                await self.db.execute("PRAGMA user_version=35")
            if version < 36:
                if not any(c["name"] == "backend_message" for c in await self.all("PRAGMA table_info(turns)")):
                    await self.db.execute("ALTER TABLE turns ADD COLUMN backend_message TEXT")
                await self.db.execute("PRAGMA user_version=36")
            if version < 37:
                from .skill_files import migrate
                await migrate(self)
                await self.run("DROP TABLE marui_routing_skills")
                await self.run("PRAGMA user_version=37")
            if version < 39:
                columns = {row["name"] for row in await self.all("PRAGMA table_info(managed_services)")}
                for column in ("runner_file_mode", "runner_shell_mode"):
                    if column in columns:
                        continue
                    await self.run(f"ALTER TABLE managed_services ADD COLUMN {column} TEXT NOT NULL DEFAULT 'ask' "
                                   f"CHECK ({column} IN ('ask','conditional','auto'))")
                await self.run("PRAGMA user_version=39")
            if version < 40:
                if not any(row["name"] == "width" for row in await self.all("PRAGMA table_info(reply_views)")):
                    await self.run("ALTER TABLE reply_views ADD COLUMN width TEXT NOT NULL DEFAULT 'medium' "
                                   "CHECK (width IN ('small','medium','wide'))")
                await self.run("PRAGMA user_version=40")
            if version < 42:
                columns = {row["name"] for row in await self.all("PRAGMA table_info(clients)")}
                if "runner_enabled" not in columns:
                    await self.run("ALTER TABLE clients ADD COLUMN runner_enabled INTEGER NOT NULL DEFAULT 0 CHECK (runner_enabled IN (0, 1))")
                    await self.run("UPDATE clients SET runner_enabled=shell_access")
                if "runner_disk_gib" not in columns:
                    await self.run("ALTER TABLE clients ADD COLUMN runner_disk_gib INTEGER NOT NULL DEFAULT 8 CHECK (runner_disk_gib >= 1)")
                if "runner_external_network" not in columns:
                    await self.run("ALTER TABLE clients ADD COLUMN runner_external_network INTEGER NOT NULL DEFAULT 0 CHECK (runner_external_network IN (0, 1))")
                await self.run("PRAGMA user_version=42")
            if version < 43:
                await self.run("""CREATE TABLE IF NOT EXISTS runner_channels (
                    owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
                    channel TEXT NOT NULL CHECK(channel='general'),
                    connected INTEGER NOT NULL CHECK(connected IN (0,1)), PRIMARY KEY(owner_id,channel))""")
                await self.run("PRAGMA user_version=43")
            if version < 44:
                columns = {row["name"] for row in await self.all("PRAGMA table_info(clients)")}
                if "runner_restart_generation" not in columns:
                    await self.run("ALTER TABLE clients ADD COLUMN runner_restart_generation INTEGER NOT NULL DEFAULT 0")
                await self.run("PRAGMA user_version=44")
            if version < 45:
                from .reply_views import media_type
                if not any(row["name"] == "converted" for row in await self.all("PRAGMA table_info(reply_views)")):
                    await self.run("ALTER TABLE reply_views ADD COLUMN converted BLOB")
                async with self.db.execute("""
                    SELECT a.turn_id,a.position,a.name,substr(a.data,1,4096) AS header
                    FROM reply_artifacts a LEFT JOIN reply_views v USING(turn_id,position)
                    WHERE v.turn_id IS NULL AND (lower(a.name) GLOB '*.png' OR lower(a.name) GLOB '*.gif'
                    OR lower(a.name) GLOB '*.heic' OR lower(a.name) GLOB '*.heif'
                    OR lower(a.name) GLOB '*.mov' OR lower(a.name) GLOB '*.mkv')
                """) as cursor:
                    async for row in cursor:
                        if mime := media_type(row["name"], row["header"]):
                            await self.run("INSERT OR IGNORE INTO reply_views(turn_id,position,mime,width) VALUES(?,?,?,'medium')",
                                           (row["turn_id"],row["position"],mime))
                await self.run("PRAGMA user_version=45")
            if version < 46:
                from .reply_views import fallback_html
                turns = await self.all("""SELECT DISTINCT turn_id FROM reply_artifacts WHERE name GLOB '*.marui.json'
                    AND NOT EXISTS (SELECT 1 FROM reply_views v WHERE v.turn_id=reply_artifacts.turn_id
                                    AND v.mime IN ('text/html','application/vnd.marui.interactive+json'))""")
                for turn in turns:
                    files = await self.all("""SELECT position,name,data FROM reply_artifacts WHERE turn_id=?
                        AND (name GLOB '*.marui.json' OR lower(name) GLOB '*.html') ORDER BY position""", (turn["turn_id"],))
                    page = fallback_html({row["name"]: row["data"] for row in files})
                    if page:
                        for row in files:
                            if row["name"] == page:
                                await self.run("INSERT OR IGNORE INTO reply_views(turn_id,position,mime,width) VALUES(?,?,'text/html','medium')",
                                               (turn["turn_id"], row["position"]))
                await self.run("PRAGMA user_version=46")
            if version < 47:
                await self.run("PRAGMA user_version=47")
            if version < 48:
                columns = {c["name"] for c in await self.all("PRAGMA table_info(clients)")}
                if "runner_ram_gib" not in columns:
                    await self.run("""ALTER TABLE clients ADD COLUMN runner_ram_gib INTEGER NOT NULL
                        DEFAULT 1 CHECK (runner_ram_gib IN (1,2,4,8,16))""")
                # Preserve custom titles, instructions, registrations, service threads and skill revisions.
                await self.run("""UPDATE sessions SET name='개발 에이전트 서비스'
                    WHERE name IN ('터미널 서비스','Terminal 서비스','terminal 서비스')
                    AND session_id IN (SELECT m.session_id FROM managed_services m
                        LEFT JOIN managed_service_profiles p USING(registration_id)
                        WHERE m.service_id='terminal' AND COALESCE(p.display_name,'terminal')
                            IN ('터미널','Terminal','terminal'))""")
                await self.run("""UPDATE managed_service_profiles SET display_name='개발 에이전트'
                    WHERE display_name IN ('터미널','Terminal','terminal') AND registration_id IN
                        (SELECT registration_id FROM managed_services WHERE service_id='terminal')""")
                await self.run("PRAGMA user_version=48")
            if version < 49:
                columns = {row["name"] for row in await self.all("PRAGMA table_info(clients)")}
                for column in ("general_shell_approval_mode", "codex_tool_approval_mode"):
                    if column in columns:
                        await self.run(f"ALTER TABLE clients DROP COLUMN {column}")
                await self.run("PRAGMA user_version=49")
            if version < 50:
                from .vault import migrate_v49_links
                await migrate_v49_links(self)
                if await self.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tool_extension_requests'"):
                    await self.run("""INSERT OR IGNORE INTO sdk_request_archive
                        SELECT id,owner_id,tool_name,capability,created,
                            CASE WHEN status IN ('pending','reviewed') THEN 'retired' ELSE status END
                        FROM tool_extension_requests""")
                    await self.run("""UPDATE turns SET status='cancelled' WHERE status IN ('queued','running')
                        AND turn_id IN (SELECT resume_turn FROM extension_workflows)""")
                    for legacy in ("tool_extension_installs","extension_failures","extension_events","extension_drafts",
                                   "sdk_access","sdk_execution_defaults","extension_deployments","extension_releases",
                                   "extension_workflows","tool_extension_requests"):
                        await self.run("DROP TABLE IF EXISTS "+legacy)
                await self.run("PRAGMA user_version=50")
            if not any(c["name"]=="tool_runner_root" for c in await self.all("PRAGMA table_info(clients)")):
                await self.run("ALTER TABLE clients ADD COLUMN tool_runner_root INTEGER NOT NULL DEFAULT 0 CHECK(tool_runner_root IN (0,1))")
            if not any(c["name"]=="runner_file_access" for c in await self.all("PRAGMA table_info(clients)")):
                await self.run("ALTER TABLE clients ADD COLUMN runner_file_access INTEGER NOT NULL DEFAULT 0")
            for table, identifier in (("managed_services","registration_id"),("service_connections","connection_id")):
                await self.run(f"""CREATE TRIGGER IF NOT EXISTS clear_{table}_document_history
                    AFTER DELETE ON {table} BEGIN DELETE FROM document_history
                    WHERE owner_id=OLD.owner_id AND registration_id=OLD.{identifier}; END""")
            if version < 51:
                for trigger in ("invalidate_execution_permissions","invalidate_vault_permissions"):
                    await self.run("DROP TRIGGER IF EXISTS "+trigger)
                if await self.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='tool_switch'"):
                    await self.run("INSERT OR REPLACE INTO service_tool_switch SELECT * FROM tool_switch")
                    await self.run("DROP TABLE tool_switch")
                if "general_tool_access" in {c["name"] for c in await self.all("PRAGMA table_info(clients)")}:
                    await self.run("ALTER TABLE clients RENAME COLUMN general_tool_access TO service_development_access")
                if "auto_register" in {c["name"] for c in await self.all("PRAGMA table_info(tool_development_settings)")}:
                    await self.run("ALTER TABLE tool_development_settings RENAME COLUMN auto_register TO service_register")
                await self.run("PRAGMA user_version=51")
            if version < 52:
                for table in ("managed_services","connected_service_settings"):
                    for col in await self.all(f"PRAGMA table_info({table})"):
                        if col["name"] in {"chat_memory","chat_instructions"}:
                            await self.run(f"ALTER TABLE {table} DROP COLUMN {col['name']}")
                await self.run("DROP TABLE IF EXISTS document_questions")
                await self.run("DROP TABLE IF EXISTS tool_library_preferences")
                retired={"gateway.general_memory_"+x for x in ("search","read","write","edit","delete")}
                retired.add("gateway.general_markdown_edit")
                for item in await self.all("SELECT owner_id,rules FROM tool_rules"):
                    rules=json.loads(item["rules"])
                    if retired.intersection(rules):
                        await self.run("UPDATE tool_rules SET rules=?,revision=revision+1 WHERE owner_id=?",
                            (encoded({k:v for k,v in rules.items() if k not in retired}),item["owner_id"]))
                for tid in retired:
                    await self.run("DELETE FROM tool_auto_load WHERE tool_id=?",(tid,))
                await self.run("PRAGMA user_version=52")
            if version < 53:
                await migrate_skills(self)
                await self.run("PRAGMA user_version=53")
            # Preserve links for deliveries that still have a verifiable origin at upgrade.
            await self.run("""INSERT OR IGNORE INTO schedule_results(turn_id,source_session_id)
                SELECT r.delivery_turn,r.session_id FROM scheduled_tool_runs r
                JOIN automation_messages a ON a.turn_id=r.delivery_turn
                JOIN turns t ON t.turn_id=a.turn_id JOIN sessions dst ON dst.session_id=t.session_id
                JOIN sessions src ON src.session_id=r.session_id AND src.owner_id=dst.owner_id
                WHERE a.kind IN ('tool_result','tool_failure')""")
            await self.run("""INSERT OR IGNORE INTO schedule_results(turn_id,source_session_id)
                SELECT a.turn_id,t.session_id FROM automation_messages a JOIN turns t USING(turn_id)
                WHERE a.ready IS NOT NULL AND a.schedule_id IS NOT NULL AND a.kind IN ('ai','message','service')
                AND NOT EXISTS (SELECT 1 FROM service_tasks j WHERE j.source_turn_id=a.turn_id AND j.status='awaiting_confirmation')
                AND NOT EXISTS (SELECT 1 FROM schedule_outbox o WHERE o.turn_id=a.turn_id)""")
            if version < 54:
                await session_skills.migrate(self)
                if await self.one("SELECT 1 FROM sqlite_master WHERE type='table' AND name='skill_decisions'"):
                    await self.run("""INSERT OR IGNORE INTO skill_denials
                        SELECT root,skill_id FROM skill_decisions WHERE NOT allowed""")
                    await self.run("DROP TABLE skill_decisions")
                await self.run("PRAGMA user_version=54")
            if version < 55:
                await skill_storage.migrate(self)
                await self.run("PRAGMA user_version=55")
            # Existing v56 databases can predate auxiliary settings. Check each column
            # inside the startup transaction, including on partially upgraded databases.
            settings_cols = {row["name"] for row in await self.all("PRAGMA table_info(general_cache_settings)")}
            for field in ("auxiliary_backend", "auxiliary_model", "auxiliary_reasoning_effort"):
                if field not in settings_cols:
                    await self.run(f"ALTER TABLE general_cache_settings ADD COLUMN {field} TEXT")
            if not any(row["name"] == "claude_access" for row in await self.all("PRAGMA table_info(clients)")):
                await self.run("ALTER TABLE clients ADD COLUMN claude_access INTEGER NOT NULL DEFAULT 0 CHECK(claude_access IN (0,1))")
            if not any(row["name"] == "display_name" for row in await self.all("PRAGMA table_info(clients)")):
                await self.run("ALTER TABLE clients ADD COLUMN display_name TEXT")
            turn_cols = {row["name"] for row in await self.all("PRAGMA table_info(turns)")}
            if "sender_owner_id" not in turn_cols:
                await self.run("ALTER TABLE turns ADD COLUMN sender_owner_id TEXT")
            if "sender_name" not in turn_cols:
                await self.run("ALTER TABLE turns ADD COLUMN sender_name TEXT")
            if "human_only" not in turn_cols:
                await self.run("ALTER TABLE turns ADD COLUMN human_only INTEGER NOT NULL DEFAULT 0")
            if "topic_no" not in turn_cols:
                await self.run("ALTER TABLE turns ADD COLUMN topic_no INTEGER")
            await self.run("CREATE INDEX IF NOT EXISTS turn_topic ON turns(session_id,topic_no)")
            for field in ("intent_chip", "intent_parent", "intent_attempts"):
                if field not in turn_cols:
                    await self.run(f"ALTER TABLE turns ADD COLUMN {field} TEXT")
            if "display_input" not in turn_cols:
                await self.run("ALTER TABLE turns ADD COLUMN display_input TEXT")
            from .document_files import recover
            await recover(self)
            self.rollback_actions = ExitStack()
            self.document_commits = []
            if not await self.one("SELECT 1 FROM migration_markers WHERE name='result-inbox-v1'"):
                from .service_workspace import upgrade_document_guidance
                await upgrade_document_guidance(self)
                await self.run("INSERT INTO migration_markers VALUES('result-inbox-v1')")
            # Older databases only acquire the referenced columns during migration above.
            await self.run("""CREATE TRIGGER IF NOT EXISTS invalidate_execution_permissions
                AFTER UPDATE OF enabled,role ON clients
                WHEN NEW.enabled<OLD.enabled OR (OLD.role='operator' AND NEW.role!='operator')
                BEGIN UPDATE execution_preferences SET stamp='',revision=hex(randomblob(16))
                    WHERE owner_id=OLD.owner_id; END""")
            await self.run("""CREATE TRIGGER IF NOT EXISTS invalidate_vault_permissions
                AFTER UPDATE OF enabled,role ON clients
                WHEN NEW.enabled<OLD.enabled OR (OLD.role='operator' AND NEW.role!='operator')
                BEGIN UPDATE vault_links SET stamp='',revision=hex(randomblob(16))
                    WHERE owner_id=OLD.owner_id; END""")
            if version < 56:
                from .migrate_v56 import migrate
                await migrate(self)
                await self.run("PRAGMA user_version=56")
            if version < 57:
                from .migrate_v57 import migrate
                await migrate(self)
                await self.run("PRAGMA user_version=57")
            stored = await self.one("SELECT 1 FROM clients WHERE token_ciphertext IS NOT NULL LIMIT 1")
            self.key_cipher = self.load_key_cipher(existing=bool(stored or await self.one("SELECT 1 FROM vault_items LIMIT 1")
                or await self.one("SELECT 1 FROM android_devices LIMIT 1")
                or await self.one("SELECT 1 FROM temporary_secrets WHERE cipher IS NOT NULL LIMIT 1")))
            for row in await self.all("SELECT owner_id FROM clients"):
                await self.apply_shared_instructions(row["owner_id"])
            await self.commit_documents()
        except BaseException:
            await self.db.rollback()
            if getattr(self,"rollback_actions",None):
                self.rollback_actions.close()
            await self.db.close()
            raise
        (self.path / "gateway.sqlite3").chmod(0o600)

    async def workspace_permissions(self, owner_id):
        row = await self.one("SELECT rules FROM workspace_permissions WHERE owner_id=?", (owner_id,))
        return row["rules"] if row else ""

    async def apply_shared_instructions(self, owner_id, *, template_seeded=False):
        from . import document_files, general_context as gc

        self.general_context.ensure_documents(owner_id)
        await self.run("INSERT OR IGNORE INTO workspace_setup(owner_id) VALUES (?)", (owner_id,))
        # Record the revision even when already present, so later personal edits survive restart.
        applied = await self.all("SELECT revision FROM key_instruction_updates WHERE owner_id=?", (owner_id,))
        revisions = {item["revision"] for item in applied}
        if gc.MEMORY_SEARCH_REVISION not in revisions or gc.MEMORY_TOOL_ORDER_REVISION not in revisions:
            context = self.general_context
            for name in gc.LEGACY_LOOKUP_RULES:
                original = context.markdown(owner_id, name)
                if original:
                    updated = gc.upgrade_lookup_rules(name, original)
                    if updated != original:
                        document_files.publish(self, context.scope(owner_id), {name: original}, {name: updated})
        for revision, rule, heading in (
            (memory_language.REVISION, memory_language.RULE, "## Memory save language"),
            ("native-mobile-v2", gc.MOBILE_RULE, "## Smartphone privacy"),
            ("native-mobile-schedule-v3", gc.MOBILE_SCHEDULE_RULE, "## Smartphone privacy"),
            (gc.MEMORY_SEARCH_REVISION, gc.MEMORY_SEARCH_RULE, "## Memory retrieval"),
            (gc.MEMORY_TOOL_ORDER_REVISION, gc.MEMORY_TOOL_ORDER_RULE, "## Memory retrieval"),
            (gc.MEMORY_SECTION_REVISION, gc.MEMORY_SECTION_RULE, "## Memory retrieval"),
            (gc.THREAD_REVISION, gc.THREAD_RULE, "## Scope and authority"),
            ("execution-search-v1", gc.EXECUTION_SEARCH_RULE, "## Tools and schedules"),
            ("combined-search-v1", gc.COMBINED_SEARCH_RULE, "## Tools and schedules"),
        ):
            if revision in revisions:
                continue
            context = self.general_context
            if rule == gc.MOBILE_SCHEDULE_RULE:
                name = gc.SCHEDULE_DOCUMENT
                guide = context.markdown(owner_id,name)
                if guide:
                    changed = "".join(line.replace(line.strip(),gc.PHONE_DOCUMENT_RULE)
                                      if line.strip() in (gc.LEGACY_PHONE_GUIDE, gc.PREVIOUS_PHONE_GUIDE) else line
                                      for line in guide.splitlines(keepends=True))
                    if changed != guide:
                        document_files.publish(self,context.scope(owner_id),{name:guide},{name:changed})
            original = context.markdown(owner_id, AGENTS)
            if original is not None:
                base = original
                if rule == gc.MOBILE_SCHEDULE_RULE:
                    base = "".join(line.replace(line.strip(),rule)
                                   if line.strip() in (gc.LEGACY_SCHEDULE_RULE, gc.PREVIOUS_SCHEDULE_RULE) else line
                                   for line in original.splitlines(keepends=True))
                if rule == gc.MOBILE_RULE:
                    base = "".join(line.replace(gc.LEGACY_MOBILE_RULE, rule)
                                   if line.strip() == gc.LEGACY_MOBILE_RULE else line
                                   for line in original.splitlines(keepends=True))
                updated = merge_shared_rules(base, (rule,), heading=heading)
                if updated != original:
                    document_files.publish(self, context.scope(owner_id), {AGENTS: original}, {AGENTS: updated})
            await self.run("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                           (owner_id, revision))
        for revision, names, replacements in gc.GUIDE_UPDATES:
            if revision in revisions:
                continue
            context = self.general_context
            for name in names:
                raw = context.markdown(owner_id, name)
                if raw and (updated := gc.upgrade_guide_lines(raw, replacements)) != raw:
                    document_files.publish(self, context.scope(owner_id), {name: raw}, {name: updated})
            await self.run("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                           (owner_id, revision))
        pending = dict(SHARED_REVISIONS)
        for item in applied:
            pending.pop(item["revision"], None)
        if not pending:
            return
        # The split template supersedes historical rules. Record them once so
        # startup won't append the old inline text to the new AGENTS.md.
        if not template_seeded:
            context = self.general_context
            # An existing owner's only new rule must not rewrite legacy or personal text.
            if list(pending.values()) != [gc.BATCH_RULE]:
                context.add_instruction_rules(owner_id, pending.values())
            if gc.BATCH_RULE in pending.values():
                before, after = {}, {}
                for name, heading, rule in ((gc.AGENTS, "## 상세 지침을 읽는 기준", gc.BATCH_RULE),
                                            (gc.MEMORY_GUIDE, "## 문서 선택", gc.BATCH_GUIDE)):
                    original = context.markdown(owner_id, name)
                    if original is None:
                        continue  # Never restore a removed document.
                    updated = gc.insert_batch_rule(original, heading, rule)
                    if updated != original:
                        before[name], after[name] = original, updated
                if after:
                    document_files.publish(self, context.scope(owner_id), before, after)
        await self.db.executemany("INSERT INTO key_instruction_updates(owner_id,revision) VALUES (?,?)",
                                  [(owner_id, revision) for revision in pending])

    def load_key_cipher(self, *, existing):
        override = os.getenv("GATEWAY_KEY_COPY_DIR")
        directory = Path(override) if override else self.path / "key-copy"
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        path = directory / "fernet.key"
        if not path.exists():
            if existing:
                raise RuntimeError("Gateway key-copy encryption key is missing")
            descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, "wb") as output:
                output.write(Fernet.generate_key())
                output.flush()
                os.fsync(output.fileno())
        path.chmod(0o600)
        material=path.read_bytes()
        self.vault_root_key=material
        return Fernet(material)

    async def commit_documents(self):
        for key,_ in self.document_commits:
            await self.run("INSERT INTO markdown_commits VALUES(?)",(key,))
        await self.db.commit()
        for key,journal in self.document_commits:
            try:
                journal.unlink(missing_ok=True)
            except OSError:
                continue
            await self.run("DELETE FROM markdown_commits WHERE id=?",(key,))
        self.rollback_actions.pop_all()

    @asynccontextmanager
    async def tx(self):
        async with self.lock:
            await self.db.execute("BEGIN IMMEDIATE")
            # Issuing a key also creates files. Undo these if later validation fails.
            self.rollback_actions = ExitStack()
            self.document_commits = []
            try:
                yield self
                await self.commit_documents()
            except BaseException:
                if self.db.in_transaction:
                    await self.db.rollback()
                    self.rollback_actions.close()
                raise
            finally:
                self.rollback_actions = None

    async def run(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            return cursor.rowcount

    async def all(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            return [dict(row) for row in await cursor.fetchall()]

    async def one(self, sql, params=()):
        async with self.db.execute(sql, params) as cursor:
            row = await cursor.fetchone()
            return dict(row) if row is not None else None

    async def event(self, turn, kind, **body):
        turn_id = turn["turn_id"]
        row = await self.one("SELECT MAX(sequence) AS last FROM events WHERE turn_id=?", (turn_id,))
        seq = (row["last"] or 0) + 1
        at = time.time()
        payload = {
            **body, "turn_id": turn_id, "session_id": turn["session_id"],
            "sequence": seq, "timestamp": utc(at),
        }
        if kind == "approval.requested" and body["approval"].get("scope") != "time_extension":
            await self.run("""INSERT INTO android_events(session_id,created,approval,turn_id)
                VALUES(?,?,?,?)""",(turn["session_id"],at,body["approval"]["id"],turn_id))
        elif kind == "approval.resolved":
            await self.run("DELETE FROM android_events WHERE approval=? AND turn_id=?", (body.get("approval_id"),turn_id))
        await self.run("INSERT INTO events VALUES (?,?,?,?,?)", (turn_id, seq, kind, encoded(payload), at))

    async def notice(self, turn, code):
        if await self.run("INSERT OR IGNORE INTO turn_notices VALUES (?,?)", (turn["turn_id"], code)):
            await self.event(turn, "turn.notice", code=code)

    async def close(self):
        await self.db.close()
