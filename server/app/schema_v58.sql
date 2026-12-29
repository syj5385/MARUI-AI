-- Baseline for new databases. Upgrades use the same version in migrate_v58.py.
CREATE TABLE auxiliary_cleanup (sid TEXT PRIMARY KEY, created REAL NOT NULL);
CREATE TABLE clients (
    owner_id TEXT PRIMARY KEY, token_hash TEXT UNIQUE NOT NULL, role TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1, created_at REAL NOT NULL
, purpose TEXT, antigravity_access INTEGER NOT NULL DEFAULT 0, codex_access INTEGER NOT NULL DEFAULT 1, default_instructions TEXT, token_ciphertext BLOB, general_tool_approval_mode TEXT NOT NULL DEFAULT 'ask', runner_enabled INTEGER NOT NULL DEFAULT 0 CHECK (runner_enabled IN (0, 1)), runner_disk_gib INTEGER NOT NULL DEFAULT 8 CHECK (runner_disk_gib >= 1), runner_external_network INTEGER NOT NULL DEFAULT 0 CHECK (runner_external_network IN (0, 1)), runner_restart_generation INTEGER NOT NULL DEFAULT 0, runner_ram_gib INTEGER NOT NULL
                    DEFAULT 1 CHECK (runner_ram_gib IN (1,2,4,8,16)), tool_runner_root INTEGER NOT NULL DEFAULT 0 CHECK(tool_runner_root IN (0,1)), runner_file_access INTEGER NOT NULL DEFAULT 0, claude_access INTEGER NOT NULL DEFAULT 0 CHECK(claude_access IN (0,1)), display_name TEXT);
CREATE TABLE skill_catalogs (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    skills TEXT NOT NULL CHECK(json_valid(skills) AND json_type(skills)='array'),
    revision INTEGER NOT NULL,
    ledger_profile TEXT CHECK(ledger_profile IS NULL OR json_valid(ledger_profile))
);
CREATE TABLE workspace_permissions (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    rules TEXT NOT NULL DEFAULT ''
);
CREATE TABLE workspace_setup (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    state TEXT NOT NULL DEFAULT 'new', session_id TEXT, revision INTEGER NOT NULL DEFAULT 0,
    last_turn TEXT, pending TEXT
);
CREATE TABLE key_instruction_updates (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    revision TEXT NOT NULL,
    PRIMARY KEY (owner_id, revision)
);
CREATE TABLE web_admin (
    id INTEGER PRIMARY KEY CHECK (id=1), salt BLOB NOT NULL, password_hash BLOB NOT NULL
);
CREATE TABLE chat_logins (
    session_hash TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    key_hash TEXT NOT NULL, expires_at REAL NOT NULL
);
CREATE INDEX chat_logins_expiry ON chat_logins(expires_at);
CREATE TABLE sessions (
    session_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients,
    codex_thread_id TEXT UNIQUE, parent_session_id TEXT REFERENCES sessions ON DELETE SET NULL,
    model TEXT NOT NULL, reasoning_effort TEXT, name TEXT, instructions TEXT,
    status TEXT NOT NULL, created_at REAL NOT NULL, updated_at REAL NOT NULL,
    last_used_at REAL NOT NULL, ttl_seconds INTEGER NOT NULL,
    ephemeral INTEGER NOT NULL DEFAULT 0
, backend TEXT NOT NULL DEFAULT 'codex', antigravity_session_id TEXT, tool_signature TEXT, pinned_at REAL, general_memory_tools INTEGER NOT NULL DEFAULT 0, context_start INTEGER DEFAULT 0, archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)));
CREATE TABLE claude_summaries (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    through_ordinal INTEGER NOT NULL, summary TEXT NOT NULL
);
CREATE TABLE improvements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    content TEXT NOT NULL,
    created_at REAL NOT NULL,
    UNIQUE(owner_id, request_id)
);
CREATE TABLE calendar_events (
    event_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT REFERENCES sessions ON DELETE SET NULL, spec TEXT NOT NULL,
    skip TEXT NOT NULL DEFAULT '[]', revision INTEGER NOT NULL DEFAULT 1, alert_at REAL
);
CREATE INDEX calendar_owner ON calendar_events(owner_id);
CREATE INDEX calendar_alerts ON calendar_events(alert_at) WHERE alert_at IS NOT NULL;
CREATE TABLE calendar_filters (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    personal INTEGER NOT NULL, tools INTEGER NOT NULL
);
CREATE TABLE schedules (
    schedule_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    content TEXT NOT NULL,
    repeat_label TEXT, spec TEXT NOT NULL DEFAULT '{}',
    remaining INTEGER, pause_until REAL, retry_at REAL, attempts INTEGER DEFAULT 0,
    next_run_at REAL,
    status TEXT NOT NULL CHECK(status IN ('active','paused','completed','cancelled')),
    CHECK(status != 'active' OR next_run_at IS NOT NULL)
);
CREATE INDEX schedule_due ON schedules(status, next_run_at);
CREATE INDEX schedules_by_session ON schedules(session_id, status, next_run_at);
CREATE TABLE turns (
    ordinal INTEGER PRIMARY KEY AUTOINCREMENT, turn_id TEXT UNIQUE NOT NULL,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    codex_turn_id TEXT, status TEXT NOT NULL, request_id TEXT NOT NULL,
    input TEXT, output TEXT, usage TEXT, error TEXT, error_status INTEGER,
    created_at REAL NOT NULL, started_at REAL, completed_at REAL,
    cancel_requested INTEGER NOT NULL DEFAULT 0
, urgent INTEGER NOT NULL DEFAULT 0, superseded_by_turn_id TEXT, plan_mode INTEGER, context_event TEXT, context_tokens INTEGER, backend_message TEXT, sender_owner_id TEXT, sender_name TEXT, human_only INTEGER NOT NULL DEFAULT 0, topic_no INTEGER, intent_chip TEXT, intent_parent TEXT, intent_attempts TEXT, display_input TEXT, archived INTEGER NOT NULL DEFAULT 0 CHECK(archived IN (0,1)));
CREATE INDEX turn_session_status ON turns(session_id, status, ordinal);
CREATE TABLE cleanup_policy(id INTEGER PRIMARY KEY,days INTEGER NOT NULL,categories TEXT NOT NULL,last_run REAL NOT NULL);
CREATE TABLE cleanup_history(created REAL NOT NULL,days INTEGER NOT NULL,automatic INTEGER NOT NULL,removed TEXT NOT NULL);
CREATE TABLE work_history (
    id INTEGER PRIMARY KEY,
    root_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    source TEXT NOT NULL, action TEXT NOT NULL, tool TEXT NOT NULL, status TEXT NOT NULL,
    job_id TEXT, revision INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX history_by_root ON work_history(root_id, id);
CREATE INDEX history_by_turn ON work_history(turn_id);
CREATE INDEX history_by_job ON work_history(job_id) WHERE job_id IS NOT NULL;
CREATE TABLE work_reports (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    root_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    label TEXT NOT NULL, payload TEXT NOT NULL, updated_at REAL NOT NULL, revision INTEGER NOT NULL
);
CREATE INDEX reports_by_root ON work_reports(root_id, updated_at);
CREATE TABLE session_notifications (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    enabled INTEGER NOT NULL, push INTEGER NOT NULL
);
CREATE TABLE automation_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    config TEXT NOT NULL
);
CREATE TABLE automation_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT, session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    kind TEXT NOT NULL, title TEXT NOT NULL, status TEXT NOT NULL, detail TEXT, created REAL NOT NULL,
    model TEXT, tokens INTEGER
);
CREATE INDEX automation_history ON automation_runs(session_id, created);
CREATE TABLE automation_messages (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    kind TEXT NOT NULL, schedule_id TEXT REFERENCES schedules ON DELETE SET NULL,
    ready REAL, seen INTEGER DEFAULT 0, pushed INTEGER DEFAULT 0, manual INTEGER DEFAULT 0, model TEXT
);
CREATE INDEX automation_delivery ON automation_messages(ready, seen);
CREATE TABLE migration_markers(name TEXT PRIMARY KEY);
CREATE TABLE automation_spaces (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    purpose TEXT NOT NULL CHECK(purpose IN ('execution','results'))
);
CREATE TABLE schedule_outbox (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    delivered INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX schedule_unsent ON schedule_outbox(delivered) WHERE delivered=0;
CREATE TABLE schedule_results (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    source_session_id TEXT REFERENCES sessions(session_id) ON DELETE SET NULL,
    source_turn_id TEXT REFERENCES turns(turn_id) ON DELETE SET NULL
);
CREATE TABLE automation_cards (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    schedule_id TEXT NOT NULL REFERENCES schedules ON DELETE CASCADE
);
CREATE TABLE automation_extra_cards (
    turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, position INTEGER NOT NULL,
    schedule_id TEXT NOT NULL REFERENCES schedules ON DELETE CASCADE, PRIMARY KEY(turn_id,position)
);
CREATE TABLE notification_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    turn_id TEXT NOT NULL UNIQUE REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    created REAL NOT NULL, failed INTEGER NOT NULL
);
CREATE TABLE push_devices (
    endpoint TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    subscription TEXT NOT NULL, login TEXT REFERENCES chat_logins(session_hash) ON DELETE CASCADE
);
CREATE TABLE web_push_key (id INTEGER PRIMARY KEY, pem BLOB NOT NULL);
CREATE TABLE web_sources (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, url TEXT NOT NULL,
    title TEXT NOT NULL, published TEXT, retrieved_at TEXT NOT NULL, excerpt TEXT NOT NULL,
    PRIMARY KEY(turn_id, url)
);
CREATE TABLE document_resets (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE document_continuations (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    original_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE chat_plans (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE, phase TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 1, tasks TEXT NOT NULL DEFAULT '[]', note TEXT NOT NULL DEFAULT ''
, preview TEXT, repair_reason TEXT);
CREATE TABLE plan_read_proofs (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE, proof TEXT NOT NULL
);
CREATE TABLE plan_direct_answers (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE TABLE plan_recovery (
    turn_id TEXT PRIMARY KEY REFERENCES chat_plans(turn_id) ON DELETE CASCADE,
    provider TEXT NOT NULL, reviewed INTEGER NOT NULL DEFAULT 0, history TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX plan_phase ON chat_plans(phase);
CREATE TABLE plan_steps (
    plan_id TEXT NOT NULL REFERENCES chat_plans(turn_id) ON DELETE CASCADE,
    turn_id TEXT NOT NULL UNIQUE REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    target TEXT NOT NULL,
    display_name TEXT NOT NULL,
    PRIMARY KEY (plan_id, position)
);
CREATE TABLE general_model_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    default_backend TEXT, default_model TEXT, default_reasoning_effort TEXT,
    auxiliary_backend TEXT, auxiliary_model TEXT, auxiliary_reasoning_effort TEXT
);
CREATE TABLE chat_attachment_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients(owner_id) ON DELETE CASCADE,
    limit_mib INTEGER NOT NULL CHECK(limit_mib BETWEEN 1 AND 500)
);
CREATE TABLE chat_uploads (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    upload_id TEXT NOT NULL, kind TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY(turn_id, upload_id)
);
CREATE INDEX chat_upload_lookup ON chat_uploads(upload_id);
CREATE TABLE reply_boundaries (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    answer_start INTEGER NOT NULL CHECK(answer_start>0)
);
CREATE TABLE reply_images (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, mime TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY(turn_id, position)
);
CREATE TABLE image_thumbs (
    cache_key TEXT PRIMARY KEY,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    mime TEXT NOT NULL,
    data BLOB NOT NULL,
    created_at REAL NOT NULL
);
CREATE TABLE reply_artifacts (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, name TEXT NOT NULL, data BLOB NOT NULL,
    PRIMARY KEY (turn_id, position)
);
CREATE TABLE reply_views (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, mime TEXT NOT NULL, width TEXT NOT NULL DEFAULT 'medium' CHECK (width IN ('small','medium','wide')), converted BLOB,
    PRIMARY KEY(turn_id, position),
    FOREIGN KEY(turn_id, position) REFERENCES reply_artifacts(turn_id, position) ON DELETE CASCADE
);
CREATE TABLE card_state (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, revision INTEGER NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY(turn_id,position),
    FOREIGN KEY(turn_id,position) REFERENCES reply_artifacts(turn_id,position) ON DELETE CASCADE
);
CREATE TABLE turn_notices (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    code TEXT NOT NULL, PRIMARY KEY(turn_id, code)
);
CREATE TABLE events (
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, event_type TEXT NOT NULL, payload TEXT NOT NULL,
    timestamp REAL NOT NULL, PRIMARY KEY(turn_id, sequence)
);
CREATE TABLE idempotency (
    owner_id TEXT NOT NULL REFERENCES clients, route TEXT NOT NULL, key TEXT NOT NULL,
    body_hash TEXT NOT NULL, result_reference TEXT NOT NULL, expiry REAL NOT NULL,
    PRIMARY KEY(owner_id, route, key)
);
CREATE TABLE terminal_projects (
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE, project TEXT NOT NULL
);
CREATE TABLE terminal_project_catalog (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    project TEXT NOT NULL, title TEXT NOT NULL, description TEXT NOT NULL, updated_at REAL NOT NULL,
    PRIMARY KEY(owner_id, project)
);
CREATE TABLE metrics (
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    request_id TEXT NOT NULL, session_id TEXT NOT NULL, status TEXT NOT NULL,
    timings TEXT NOT NULL, usage TEXT
);
CREATE TABLE memory_language_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    language TEXT NOT NULL CHECK(language IN ('english','conversation'))
);
CREATE TABLE secure_targets (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, connection TEXT NOT NULL,
    url TEXT NOT NULL, scheme TEXT NOT NULL, revision TEXT NOT NULL, PRIMARY KEY(owner_id,connection)
);
CREATE TABLE tool_records (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, scope TEXT NOT NULL, item TEXT NOT NULL, revision INTEGER NOT NULL,
    current INTEGER NOT NULL, body BLOB, updated REAL NOT NULL, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
    PRIMARY KEY(owner_id,tool_id,scope,item,revision)
);
CREATE TABLE tool_media (
    owner_id TEXT NOT NULL, connection TEXT NOT NULL, mime TEXT NOT NULL, PRIMARY KEY(owner_id,connection),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE tool_endpoints (
    owner_id TEXT NOT NULL, connection TEXT NOT NULL, method TEXT NOT NULL, url TEXT NOT NULL,
    fields TEXT NOT NULL, auth INTEGER NOT NULL, PRIMARY KEY(owner_id,connection),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE tool_grants (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, connection TEXT NOT NULL, revision TEXT NOT NULL,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, session_id TEXT REFERENCES sessions ON DELETE CASCADE,
    context_start INTEGER, cipher BLOB NOT NULL, created REAL NOT NULL,
    UNIQUE(owner_id,connection,tool_id),
    FOREIGN KEY(owner_id,connection) REFERENCES secure_targets(owner_id,connection) ON DELETE CASCADE
);
CREATE TABLE secure_challenges (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, revision TEXT NOT NULL, token TEXT NOT NULL, expires REAL NOT NULL, created REAL NOT NULL,
    PRIMARY KEY(owner_id,turn_id,position)
);
CREATE TABLE secure_outcomes (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    position INTEGER NOT NULL, revision TEXT NOT NULL, token TEXT NOT NULL, outcome TEXT NOT NULL,
    PRIMARY KEY(owner_id,turn_id,position)
);
CREATE TABLE tool_diagnostics (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
    version TEXT NOT NULL, run_id TEXT NOT NULL, status TEXT NOT NULL, reason TEXT, checked REAL,
    PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE tool_install_receipts (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, channel TEXT NOT NULL,
    name TEXT NOT NULL, status TEXT NOT NULL, error TEXT, tool_id TEXT, version TEXT, created REAL NOT NULL
);
CREATE INDEX receipt_owner ON tool_install_receipts(owner_id,created);
CREATE TABLE sdk_request_archive (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_name TEXT, capability TEXT, created REAL, status TEXT
);
CREATE TABLE first_use_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, operations TEXT NOT NULL
);
CREATE TABLE temporary_scripts (
    session_id TEXT REFERENCES sessions ON DELETE CASCADE, tool_id TEXT, version TEXT,
    skill TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version)
);
CREATE TABLE tool_development_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    retries INTEGER NOT NULL);
CREATE TABLE tool_check_leases (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    token TEXT NOT NULL, expires REAL NOT NULL, PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE session_tools (
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, channel TEXT NOT NULL,
    name TEXT NOT NULL COLLATE NOCASE, skill TEXT NOT NULL, PRIMARY KEY(session_id,name)
);
CREATE TABLE session_tool_settings (
    session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, mode TEXT NOT NULL DEFAULT 'on_demand',
    revision INTEGER NOT NULL DEFAULT 0, diagnosis TEXT, PRIMARY KEY(session_id,name),
    FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE TABLE session_tool_history (
    sequence INTEGER PRIMARY KEY, session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE,
    version TEXT NOT NULL, skill TEXT NOT NULL, changed_at REAL NOT NULL, reason TEXT NOT NULL,
    FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE INDEX session_tool_versions ON session_tool_history(session_id,name,sequence);
CREATE TABLE tool_shares (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, name TEXT NOT NULL, approved INTEGER NOT NULL DEFAULT 0,
    UNIQUE(owner_id,tool_id,version)
);
CREATE TABLE runner_downloads (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    expires REAL NOT NULL, request TEXT NOT NULL
);
CREATE TABLE tool_verification (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    environment INTEGER NOT NULL, used INTEGER NOT NULL, PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE tool_checks (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    origin TEXT NOT NULL, status TEXT NOT NULL, error TEXT, updated REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE tool_jobs (
    job_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, request_id TEXT NOT NULL, tool_id TEXT NOT NULL,
    version TEXT NOT NULL, name TEXT NOT NULL, channel TEXT NOT NULL, backend TEXT NOT NULL, priority INTEGER NOT NULL,
    created REAL NOT NULL, expires REAL NOT NULL, started REAL, finished REAL, timeout INTEGER NOT NULL,
    status TEXT NOT NULL, cancel INTEGER NOT NULL DEFAULT 0, binding TEXT, approval TEXT NOT NULL,
    payload BLOB, result BLOB, error TEXT, background INTEGER NOT NULL, bridge INTEGER NOT NULL,
    UNIQUE(owner_id,session_id,request_id)
);
CREATE TABLE skill_trial_coverage (
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL,
    turn_id TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    report TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version)
);
CREATE TABLE skill_negative_results (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE TABLE tool_network_jobs (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE TABLE scheduled_tool_runs (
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
CREATE TABLE schedule_reviews (
    id TEXT PRIMARY KEY REFERENCES scheduled_tool_runs ON DELETE CASCADE,
    parent TEXT REFERENCES scheduled_tool_runs(id) ON DELETE SET NULL, depth INTEGER NOT NULL DEFAULT 0,
    binding TEXT, summary TEXT
);
CREATE VIEW unfinished_tool_runs AS
 WITH RECURSIVE needed(id) AS (
    SELECT id FROM scheduled_tool_runs WHERE finished IS NULL OR delivery IN ('review','pending')
    UNION
    SELECT r.parent FROM schedule_reviews r JOIN needed n ON n.id=r.id WHERE r.parent IS NOT NULL
 )
 SELECT id,history_id,job_id FROM scheduled_tool_runs JOIN needed USING(id);
CREATE INDEX schedule_tool_wait ON scheduled_tool_runs(state,expires);
CREATE INDEX schedule_tool_outbox ON scheduled_tool_runs(delivery);
CREATE TABLE tool_file_inputs (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE
);
CREATE INDEX tool_jobs_queue ON tool_jobs(status,created);
CREATE INDEX tool_jobs_session ON tool_jobs(owner_id,session_id,created);
CREATE TABLE execution_preferences (
    owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    tool_id TEXT NOT NULL, stamp TEXT NOT NULL, activation INTEGER NOT NULL,
    mode TEXT NOT NULL CHECK(mode IN ('auto','ask','conditional','inherit')),
    revision TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE tool_rules (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, revision INTEGER NOT NULL, rules TEXT NOT NULL
);
CREATE TABLE tool_attachment_purposes (
    turn_id TEXT NOT NULL, position INTEGER NOT NULL, purpose TEXT NOT NULL, PRIMARY KEY(turn_id,position),
    FOREIGN KEY(turn_id,position) REFERENCES reply_artifacts(turn_id,position) ON DELETE CASCADE
);
CREATE TABLE tool_daily (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    day INTEGER NOT NULL, calls INTEGER NOT NULL, successes INTEGER NOT NULL, elapsed REAL NOT NULL, last_used REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,channel,day)
);
CREATE INDEX tool_daily_age ON tool_daily(day);
CREATE TABLE tool_request_days (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    day INTEGER NOT NULL, request_hash TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,channel,request_hash)
);
CREATE INDEX tool_request_age ON tool_request_days(day);
CREATE TABLE tool_optimization_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    policy TEXT NOT NULL, next_run REAL NOT NULL
);
CREATE TABLE tool_auto_load (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, channel TEXT NOT NULL,
    PRIMARY KEY(owner_id,tool_id,channel)
);
CREATE TABLE tool_optimizations (
    id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    marker TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL, state TEXT NOT NULL, report TEXT NOT NULL,
    turn_id TEXT UNIQUE REFERENCES turns(turn_id) ON DELETE SET NULL, UNIQUE(owner_id,marker)
);
CREATE UNIQUE INDEX one_optimizer_per_key ON tool_optimizations(owner_id) WHERE state IN ('queued','running');
CREATE TABLE tool_optimization_requests (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, marker TEXT NOT NULL,
    run_id TEXT NOT NULL REFERENCES tool_optimizations(id) ON DELETE CASCADE,
    PRIMARY KEY(owner_id,marker)
);
CREATE TABLE tool_disk_alerts (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE, created REAL NOT NULL
);
CREATE TABLE tool_notices (
    id INTEGER PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, message TEXT NOT NULL
);
CREATE TABLE tool_trash (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, trash TEXT NOT NULL, channel TEXT NOT NULL,
    path TEXT NOT NULL, token TEXT NOT NULL, tree TEXT NOT NULL, removed REAL NOT NULL, PRIMARY KEY(owner_id,trash)
);
CREATE TABLE tool_counts (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, calls INTEGER NOT NULL,
    successes INTEGER NOT NULL, elapsed REAL NOT NULL, last_used REAL NOT NULL, PRIMARY KEY(owner_id,tool_id)
);
CREATE TABLE tool_invocations (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
    channel TEXT NOT NULL, finished REAL NOT NULL, elapsed REAL NOT NULL, success INTEGER NOT NULL
);
CREATE INDEX tool_invocations_finished ON tool_invocations(finished);
CREATE INDEX tool_invocations_owner ON tool_invocations(owner_id);
CREATE TABLE tool_library_index (
    owner_id TEXT PRIMARY KEY REFERENCES clients ON DELETE CASCADE,
    source_hash TEXT NOT NULL, report TEXT NOT NULL, indexed_at REAL NOT NULL
);
CREATE TABLE tool_library_versions (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, first_seen REAL NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE tool_source_files (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    sha TEXT NOT NULL, content TEXT NOT NULL,
    PRIMARY KEY(owner_id,sha)
);
CREATE TABLE tool_snapshots (
    owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    tool_id TEXT NOT NULL, version TEXT NOT NULL, entry TEXT NOT NULL, hashes TEXT NOT NULL,
    PRIMARY KEY(owner_id,tool_id,version)
);
CREATE TABLE tool_activations (
    owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, revision INTEGER NOT NULL,
    version TEXT NOT NULL, changed_at REAL NOT NULL, reason TEXT NOT NULL,
    sequence INTEGER NOT NULL, PRIMARY KEY(owner_id,tool_id,sequence),
    FOREIGN KEY(owner_id,tool_id,version) REFERENCES tool_snapshots ON DELETE CASCADE
);
CREATE TABLE markdown_commits(id TEXT PRIMARY KEY);
CREATE TABLE markdown_versions(
 id INTEGER PRIMARY KEY AUTOINCREMENT, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 scope TEXT NOT NULL, path TEXT NOT NULL, original TEXT, revision TEXT, actor TEXT NOT NULL,
 reason TEXT NOT NULL, changed REAL NOT NULL
);
CREATE INDEX markdown_lookup ON markdown_versions(owner_id,scope,path,id);
CREATE TABLE markdown_receipts(
 root TEXT REFERENCES turns(turn_id) ON DELETE CASCADE, scope TEXT, signature TEXT, receipt TEXT,
 PRIMARY KEY(root,scope,signature)
);
CREATE TABLE friendships (
    friendship_id TEXT PRIMARY KEY,
    requester_owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    addressee_owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('pending','accepted','rejected')),
    shared_session_id TEXT UNIQUE REFERENCES sessions(session_id) ON DELETE SET NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL,
    accepted_at REAL
);
CREATE INDEX friendships_requester ON friendships(requester_owner_id, status);
CREATE INDEX friendships_addressee ON friendships(addressee_owner_id, status);
CREATE TABLE shared_messages (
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
CREATE INDEX shared_messages_session ON shared_messages(session_id, seq);
CREATE UNIQUE INDEX shared_messages_turn_ai ON shared_messages(turn_id) WHERE sender_type='ai' AND turn_id IS NOT NULL;
CREATE TABLE mobile_sessions(
    session_id TEXT PRIMARY KEY REFERENCES sessions ON DELETE CASCADE,
    device TEXT NOT NULL
);
CREATE TABLE mobile_installations(
    owner TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    device TEXT NOT NULL, seen INTEGER NOT NULL, days INTEGER NOT NULL DEFAULT 30,
    PRIMARY KEY(owner,device)
);
CREATE TABLE mobile_executions(
    owner TEXT NOT NULL, device TEXT NOT NULL, origin TEXT NOT NULL, id TEXT NOT NULL,
    sid TEXT NOT NULL UNIQUE REFERENCES sessions(session_id) ON DELETE CASCADE,
    paused INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,device,origin,id),
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE TRIGGER release_phone_execution AFTER DELETE ON mobile_executions
BEGIN
    DELETE FROM sessions WHERE session_id=OLD.sid AND owner_id=OLD.owner;
END;
CREATE TABLE mobile_schedules(
    owner TEXT NOT NULL, device TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    id TEXT NOT NULL, binding TEXT NOT NULL, clock TEXT NOT NULL, last_due INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(owner,device,sid,id),
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE TABLE mobile_recurrences(
    owner TEXT NOT NULL, device TEXT NOT NULL, sid TEXT NOT NULL, id TEXT NOT NULL,
    rule TEXT NOT NULL, next_due INTEGER NOT NULL, remaining INTEGER, pending INTEGER,
    PRIMARY KEY(owner,device,sid,id),
    FOREIGN KEY(owner,device,sid,id) REFERENCES mobile_schedules(owner,device,sid,id) ON DELETE CASCADE
);
CREATE TABLE mobile_results(
    owner TEXT NOT NULL, device TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    at INTEGER NOT NULL, payload BLOB NOT NULL,
    FOREIGN KEY(owner,device) REFERENCES mobile_installations(owner,device) ON DELETE CASCADE
);
CREATE INDEX mobile_recent ON mobile_results(owner,device,sid,at);
CREATE TABLE mobile_nonces(id TEXT PRIMARY KEY, expires INTEGER NOT NULL);
CREATE TABLE lab_settings (
    owner_id TEXT PRIMARY KEY REFERENCES clients(owner_id) ON DELETE CASCADE,
    shared_ai_include_context INTEGER NOT NULL DEFAULT 1 CHECK(shared_ai_include_context IN (0, 1)),
    updated_at REAL NOT NULL
);
CREATE TABLE android_devices (
    installation TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    key_hash TEXT NOT NULL, token_id TEXT UNIQUE NOT NULL, token BLOB NOT NULL,
    cursor INTEGER NOT NULL, updated REAL NOT NULL, retry REAL DEFAULT 0, attempts INTEGER DEFAULT 0
);
CREATE TRIGGER android_key_change AFTER UPDATE OF token_hash,enabled ON clients
WHEN NEW.token_hash<>OLD.token_hash OR NOT NEW.enabled BEGIN
    DELETE FROM android_devices WHERE owner_id=OLD.owner_id;
END;
CREATE TABLE android_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
    created REAL NOT NULL,
    notice INTEGER UNIQUE REFERENCES notification_events(id) ON DELETE CASCADE,
    job TEXT UNIQUE REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
    approval TEXT UNIQUE, turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE
);
CREATE INDEX android_by_session ON android_events(session_id,id);
CREATE TABLE android_job_alerts (
    job_id TEXT PRIMARY KEY REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
    turn_id TEXT UNIQUE NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    preview TEXT
);
CREATE TABLE schedule_alerts (
    turn_id TEXT PRIMARY KEY REFERENCES automation_messages(turn_id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL, custom INTEGER NOT NULL DEFAULT 0, preview TEXT
);
CREATE TABLE android_chat_alerts (
    event_id INTEGER PRIMARY KEY REFERENCES android_events(id) ON DELETE CASCADE,
    turn_id TEXT UNIQUE NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    preview TEXT
);
CREATE TABLE android_shared_alerts (
    event_id INTEGER PRIMARY KEY REFERENCES android_events(id) ON DELETE CASCADE,
    recipient_owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
    sender_name TEXT NOT NULL,
    preview TEXT
);
CREATE INDEX android_shared_by_recipient ON android_shared_alerts(recipient_owner_id,event_id);
CREATE TRIGGER android_notice AFTER INSERT ON notification_events BEGIN
    INSERT INTO android_events(session_id,created,notice,turn_id)
    SELECT session_id,NEW.created,NEW.id,NEW.turn_id FROM turns WHERE turn_id=NEW.turn_id;
END;
CREATE TRIGGER android_job AFTER UPDATE OF finished ON tool_jobs
WHEN OLD.finished IS NULL AND NEW.finished IS NOT NULL AND NEW.request_id NOT LIKE 'scheduled:%'
    AND NEW.request_id NOT LIKE 'live:%'
    AND NOT EXISTS (SELECT 1 FROM automation_messages WHERE turn_id=NEW.turn_id)
BEGIN
    INSERT INTO android_events(session_id,created,job,turn_id)
    VALUES(NEW.session_id,NEW.finished,NEW.job_id,NEW.turn_id);
END;
CREATE TABLE vault_items(
 owner_id TEXT REFERENCES clients ON DELETE CASCADE, id TEXT PRIMARY KEY,
 label TEXT NOT NULL, category TEXT NOT NULL, fields TEXT NOT NULL, cipher BLOB NOT NULL,
 revision TEXT NOT NULL, last_use REAL, UNIQUE(owner_id,label), UNIQUE(owner_id,id));
CREATE TABLE vault_interactive_items(
 owner_id TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY(owner_id,item),
 FOREIGN KEY(owner_id,item) REFERENCES vault_items(owner_id,id) ON DELETE CASCADE);
CREATE TABLE vault_links(
 owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, scope TEXT NOT NULL, target TEXT NOT NULL,
 item TEXT NOT NULL, stamp TEXT NOT NULL, mode TEXT NOT NULL, conditions TEXT NOT NULL,
 revision TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,scope,target),
 FOREIGN KEY(owner_id,item) REFERENCES vault_items(owner_id,id) ON DELETE CASCADE);
CREATE TABLE vault_field_maps(
 owner_id TEXT NOT NULL, tool_id TEXT NOT NULL, scope TEXT NOT NULL, target TEXT NOT NULL,
 mapping TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id,scope,target),
 FOREIGN KEY(owner_id,tool_id,scope,target) REFERENCES vault_links(owner_id,tool_id,scope,target) ON DELETE CASCADE);
CREATE TABLE vault_cards(
 id TEXT PRIMARY KEY, owner_id TEXT REFERENCES clients ON DELETE CASCADE,
 sid TEXT REFERENCES sessions ON DELETE CASCADE, turn_id TEXT REFERENCES turns(turn_id) ON DELETE CASCADE,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, target TEXT NOT NULL,
 revision TEXT NOT NULL, used INTEGER NOT NULL DEFAULT 0);
CREATE TABLE vault_link_reviews(
 turn_id TEXT NOT NULL, sequence INTEGER NOT NULL, challenge TEXT, expires REAL, renewed REAL,
 PRIMARY KEY(turn_id,sequence), FOREIGN KEY(turn_id,sequence) REFERENCES events ON DELETE CASCADE);
CREATE TABLE vault_resumes(
 card_id TEXT PRIMARY KEY REFERENCES vault_cards(id) ON DELETE CASCADE,
 turn_id TEXT NOT NULL UNIQUE REFERENCES turns(turn_id) ON DELETE CASCADE,
 link_revision TEXT NOT NULL, item_revision TEXT NOT NULL);
CREATE TABLE vault_jobs(
 id TEXT PRIMARY KEY REFERENCES tool_jobs ON DELETE CASCADE, stamp TEXT NOT NULL);
CREATE TABLE vault_schedules(
 id TEXT PRIMARY KEY REFERENCES schedules ON DELETE CASCADE, owner_id TEXT REFERENCES clients ON DELETE CASCADE,
 tool_id TEXT NOT NULL, target TEXT NOT NULL, item TEXT NOT NULL, blocked INTEGER NOT NULL DEFAULT 0);
CREATE TABLE vault_runs(
 id TEXT PRIMARY KEY REFERENCES scheduled_tool_runs ON DELETE CASCADE, stamp TEXT NOT NULL);
CREATE TABLE temporary_secrets(
 card_id TEXT PRIMARY KEY REFERENCES vault_cards(id) ON DELETE CASCADE,
 binding TEXT NOT NULL CHECK(binding IN ('session','attachment')),
 source TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
 upload_id TEXT, ref TEXT, name TEXT, shape TEXT NOT NULL, revision TEXT NOT NULL, cipher BLOB,
 CHECK((binding='attachment')=(upload_id IS NOT NULL)),
 FOREIGN KEY(source,upload_id) REFERENCES chat_uploads(turn_id,upload_id) ON DELETE CASCADE);
CREATE INDEX temporary_upload ON temporary_secrets(source,upload_id);
CREATE TABLE temporary_secret_jobs(
 job_id TEXT PRIMARY KEY REFERENCES tool_jobs(job_id) ON DELETE CASCADE,
 card_id TEXT NOT NULL REFERENCES temporary_secrets(card_id) ON DELETE CASCADE);
CREATE TRIGGER remove_temporary_card AFTER DELETE ON temporary_secrets
 BEGIN DELETE FROM vault_cards WHERE id=OLD.card_id; END;
CREATE TABLE skill_versions(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 skill_id TEXT NOT NULL, revision INTEGER NOT NULL, origin TEXT NOT NULL,
 stamp TEXT NOT NULL, body TEXT NOT NULL, changed REAL NOT NULL, reason TEXT NOT NULL,
 PRIMARY KEY(owner_id,skill_id,revision));
CREATE TABLE skill_denials(
 root TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, skill_id TEXT NOT NULL,
 PRIMARY KEY(root,skill_id));
CREATE TABLE skill_receipts(
 root TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE, request TEXT NOT NULL,
 result TEXT NOT NULL, PRIMARY KEY(root,request));
CREATE TABLE tool_check_failures(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 version TEXT NOT NULL, stage TEXT NOT NULL, code TEXT NOT NULL, retries INTEGER NOT NULL,
 created REAL NOT NULL);
CREATE INDEX check_failure_age ON tool_check_failures(created);
CREATE TABLE tool_check_diagnostics(
 check_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, created REAL NOT NULL,
 first_failure TEXT NOT NULL, latest_failure TEXT NOT NULL, repair TEXT NOT NULL);
CREATE INDEX check_diagnostic_age ON tool_check_diagnostics(created);
CREATE TABLE session_skill_versions (
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
 skill_id TEXT NOT NULL, revision INTEGER NOT NULL, body TEXT NOT NULL,
 changed REAL NOT NULL, reason TEXT NOT NULL, PRIMARY KEY(session_id,skill_id,revision)
);
CREATE TABLE session_entries (
 session_id TEXT NOT NULL, name TEXT NOT NULL COLLATE NOCASE, tool_id TEXT NOT NULL, version TEXT NOT NULL,
 PRIMARY KEY(session_id,tool_id), UNIQUE(session_id,name),
 FOREIGN KEY(session_id,name) REFERENCES session_tools(session_id,name) ON DELETE CASCADE
);
CREATE VIEW session_sources AS
 SELECT t.session_id,t.channel,t.name,coalesce(v.body,t.skill) skill FROM session_tools t
 LEFT JOIN session_skill_versions v ON v.session_id=t.session_id
 AND v.skill_id=json_extract(t.skill,'$.id') AND v.revision=json_extract(t.skill,'$.revision');
CREATE VIEW local_scripts AS
 SELECT session_id,tool_id,version,skill FROM temporary_scripts
 UNION ALL SELECT e.session_id,e.tool_id,e.version,t.skill FROM session_entries e
 JOIN session_sources t USING(session_id,name);
CREATE TABLE skill_session_grants (
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, skill_id TEXT NOT NULL,
 origin TEXT NOT NULL, PRIMARY KEY(session_id,skill_id)
);
CREATE TRIGGER expire_skill_grants AFTER UPDATE OF status ON sessions
 WHEN NEW.status='closed' BEGIN
 DELETE FROM skill_session_grants WHERE session_id=NEW.session_id;
END;
CREATE TABLE retired_skill_entries(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 skill_id TEXT NOT NULL, removed REAL NOT NULL, PRIMARY KEY(owner_id,tool_id));
CREATE INDEX retired_skill_age ON retired_skill_entries(owner_id,removed);
CREATE TABLE tool_parents(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, tool_id TEXT NOT NULL,
 skill_id TEXT NOT NULL, name TEXT NOT NULL, PRIMARY KEY(owner_id,tool_id));
CREATE TABLE session_version_entries(
 session_id TEXT NOT NULL, skill_id TEXT NOT NULL, revision INTEGER NOT NULL, channel TEXT NOT NULL,
 tool_id TEXT NOT NULL, version TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version),
 FOREIGN KEY(session_id,skill_id,revision) REFERENCES session_skill_versions ON DELETE CASCADE);
CREATE TABLE skill_blobs(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE,
 sha TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY(owner_id,sha));
CREATE TABLE session_blobs(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE,
 sha TEXT NOT NULL, content TEXT NOT NULL, PRIMARY KEY(session_id,sha));
CREATE TABLE package_receipts(
 owner_id TEXT NOT NULL REFERENCES clients ON DELETE CASCADE, request TEXT NOT NULL,
 signature TEXT NOT NULL, PRIMARY KEY(owner_id,request));
CREATE TABLE session_documents(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, skill_id TEXT NOT NULL,
 channel TEXT NOT NULL, revision INTEGER NOT NULL, PRIMARY KEY(session_id,skill_id),
 FOREIGN KEY(session_id,skill_id,revision) REFERENCES session_skill_versions ON DELETE CASCADE);
CREATE TABLE published_sessions(
 session_id TEXT NOT NULL REFERENCES sessions ON DELETE CASCADE, tool_id TEXT NOT NULL,
 version TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(session_id,tool_id,version));
CREATE UNIQUE INDEX sessions_antigravity ON sessions(antigravity_session_id);
CREATE INDEX turn_topic ON turns(session_id,topic_no);
CREATE TRIGGER invalidate_execution_permissions
            AFTER UPDATE OF enabled,role ON clients
            WHEN NEW.enabled<OLD.enabled OR (OLD.role='operator' AND NEW.role!='operator')
            BEGIN UPDATE execution_preferences SET stamp='',revision=hex(randomblob(16))
                WHERE owner_id=OLD.owner_id; END;
CREATE TRIGGER invalidate_vault_permissions
            AFTER UPDATE OF enabled,role ON clients
            WHEN NEW.enabled<OLD.enabled OR (OLD.role='operator' AND NEW.role!='operator')
            BEGIN UPDATE vault_links SET stamp='',revision=hex(randomblob(16))
                WHERE owner_id=OLD.owner_id; END;
CREATE TABLE runner_channels (
        owner_id TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
        channel TEXT NOT NULL CHECK(channel='general'),
        connected INTEGER NOT NULL CHECK(connected IN (0,1)), PRIMARY KEY(owner_id,channel));
CREATE TRIGGER plan_child_INSERT BEFORE INSERT ON plan_steps
            WHEN NEW.plan_id=NEW.turn_id OR NEW.target NOT IN ('general','review','summary') OR NOT EXISTS (
                SELECT 1 FROM turns root JOIN turns child USING(session_id)
                WHERE root.turn_id=NEW.plan_id AND child.turn_id=NEW.turn_id
                AND NOT root.archived AND NOT child.archived
            ) BEGIN SELECT RAISE(ABORT,'invalid_plan_step'); END;
CREATE TRIGGER plan_child_UPDATE BEFORE UPDATE ON plan_steps
            WHEN NEW.plan_id=NEW.turn_id OR NEW.target NOT IN ('general','review','summary') OR NOT EXISTS (
                SELECT 1 FROM turns root JOIN turns child USING(session_id)
                WHERE root.turn_id=NEW.plan_id AND child.turn_id=NEW.turn_id
                AND NOT root.archived AND NOT child.archived
            ) BEGIN SELECT RAISE(ABORT,'invalid_plan_step'); END;
