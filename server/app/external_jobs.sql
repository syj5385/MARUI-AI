CREATE TABLE IF NOT EXISTS external_workers(
    owner TEXT NOT NULL REFERENCES clients(owner_id) ON DELETE CASCADE,
    name TEXT NOT NULL, token_hash TEXT NOT NULL UNIQUE, key_hash TEXT NOT NULL,
    kinds TEXT NOT NULL, link_prefix TEXT, last_seen REAL,
    PRIMARY KEY(owner,name)
);
CREATE TABLE IF NOT EXISTS external_jobs(
    id TEXT PRIMARY KEY, owner TEXT NOT NULL, worker TEXT NOT NULL,
    sid TEXT NOT NULL REFERENCES sessions(session_id) ON DELETE CASCADE,
    origin TEXT NOT NULL REFERENCES turns(turn_id) ON DELETE CASCADE,
    kind TEXT NOT NULL, task TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL, stage TEXT,
    lease_hash TEXT, deadline REAL, sequence INTEGER NOT NULL DEFAULT 0,
    result TEXT, receipt TEXT,
    UNIQUE(origin),
    FOREIGN KEY(owner,worker) REFERENCES external_workers(owner,name) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS external_queue ON external_jobs(owner,worker,status,created);
CREATE INDEX IF NOT EXISTS external_deadlines ON external_jobs(deadline) WHERE deadline IS NOT NULL;
CREATE INDEX IF NOT EXISTS external_by_session ON external_jobs(sid,created);
CREATE TABLE IF NOT EXISTS external_events(
    ordinal INTEGER PRIMARY KEY, job TEXT NOT NULL REFERENCES external_jobs(id) ON DELETE CASCADE,
    attempt INTEGER NOT NULL, at REAL NOT NULL, event TEXT NOT NULL, detail TEXT
);
CREATE INDEX IF NOT EXISTS external_event_log ON external_events(job,ordinal);
CREATE TABLE IF NOT EXISTS external_cards(
    job TEXT PRIMARY KEY REFERENCES external_jobs(id) ON DELETE CASCADE,
    title TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS development_models(
    owner TEXT NOT NULL,
    worker TEXT NOT NULL,
    catalog TEXT NOT NULL,
    overrides TEXT NOT NULL DEFAULT '{}',
    revision TEXT NOT NULL,
    PRIMARY KEY(owner,worker),
    FOREIGN KEY(owner,worker) REFERENCES external_workers(owner,name) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS external_reports(
    turn_id TEXT PRIMARY KEY REFERENCES turns(turn_id) ON DELETE CASCADE,
    job TEXT NOT NULL REFERENCES external_cards(job) ON DELETE CASCADE,
    attempt INTEGER NOT NULL,
    UNIQUE(job,attempt)
);
