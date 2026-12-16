"""Executable design model only. Run from server with python -m pytest docs/checks/extension_recovery_model.py."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Barrier

import pytest

from app.store import SCHEMA


@contextmanager
def transaction(path):
    db = sqlite3.connect(path, isolation_level=None)
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("BEGIN IMMEDIATE")
        yield db
        db.commit()
    finally:
        db.close()


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "simulation.sqlite"
    with transaction(path) as db:
        db.executescript(SCHEMA)
        db.executescript("""
            INSERT INTO clients(owner_id, token_hash, role, created_at)
                VALUES ('alice','a','user',0), ('admin','b','operator',0), ('bob','c','user',0);
            INSERT INTO sessions(session_id,owner_id,model,status,created_at,updated_at,last_used_at,ttl_seconds)
                VALUES ('src','alice','mock','active',0,0,0,3600);
            INSERT INTO turns(turn_id,session_id,status,request_id,created_at)
                VALUES ('card','src','completed','notice',0);
            INSERT INTO tool_extension_requests VALUES
                ('rid','alice','src','general','demo','gateway.example','mock','pending',0);
            -- Hypothetical additive schema. Never modify operational tables outside this fixture.
            CREATE TABLE workflow(
                request TEXT PRIMARY KEY REFERENCES tool_extension_requests ON DELETE CASCADE,
                state TEXT NOT NULL, revision INTEGER NOT NULL, bundle TEXT NOT NULL,
                card TEXT REFERENCES turns(turn_id) ON DELETE SET NULL);
            INSERT INTO workflow VALUES ('rid','await_deploy',3,'verified-A','card');
            -- The deployment journal must outlive the originating session.
            CREATE TABLE releases(
                id TEXT PRIMARY KEY, request TEXT, bundle TEXT, stage TEXT, reviewer TEXT,
                UNIQUE(request,bundle));
            CREATE UNIQUE INDEX one_release ON releases((1))
                WHERE stage IN ('queued','inflight','unknown','restoring','blocked');
            CREATE TABLE resumes(
                request TEXT PRIMARY KEY REFERENCES workflow ON DELETE CASCADE);
        """)
    return path


def decide(path, actor='admin', rev=3, bundle='verified-A', *, reject=False):
    with transaction(path) as db:
        updated = db.execute("""
            UPDATE workflow SET state=?, revision=revision+1
            WHERE request='rid' AND state='await_deploy' AND revision=? AND bundle=?
              AND EXISTS(SELECT 1 FROM clients WHERE owner_id=? AND enabled AND role='operator')
              AND EXISTS(SELECT 1 FROM tool_extension_requests t JOIN clients c USING(owner_id)
                        JOIN sessions s USING(session_id,owner_id)
                        WHERE t.id=workflow.request AND t.status='pending' AND c.enabled
                        AND s.status IN ('idle','active'))
        """, ('rejected' if reject else 'queued', rev, bundle, actor)).rowcount
        if updated and not reject:
            db.execute("INSERT INTO releases VALUES ('attempt','rid',?,'queued',?)", (bundle, actor))
        return updated


def claim(path):
    with transaction(path) as db:
        claimed = db.execute("""
            UPDATE releases SET stage='inflight' WHERE id='attempt' AND stage='queued'
            AND EXISTS(SELECT 1 FROM clients WHERE owner_id=reviewer AND enabled AND role='operator')
            AND EXISTS(SELECT 1 FROM workflow w JOIN tool_extension_requests t ON w.request=t.id
                JOIN clients c ON c.owner_id=t.owner_id JOIN sessions s USING(session_id,owner_id) WHERE w.request=releases.request
                AND s.status IN ('active','idle') AND w.state='queued' AND w.bundle=releases.bundle AND c.enabled AND t.status='pending')
        """).rowcount
        if not claimed and db.execute("""
            UPDATE releases SET stage='invalidated' WHERE id='attempt' AND stage='queued'
        """).rowcount:
            db.execute("UPDATE workflow SET state='invalidated',revision=revision+1 WHERE request='rid'")
        return claimed


def reconcile(path, observation):
    # Observation models evidence from a separate trusted deployer, never a chat argument.
    with transaction(path) as db:
        result = {'no_receipt':'unknown', 'healthy_and_sdk_ready':'verified',
                  'failed_health':'restoring','restored':'rolled_back','restore_failed':'blocked'}[observation]
        allowed = ('restoring',) if result in ('rolled_back','blocked') else ('inflight','unknown')
        row = db.execute("SELECT stage FROM releases WHERE id='attempt'").fetchone()
        if not row or row[0] not in allowed:
            return
        db.execute("UPDATE releases SET stage=? WHERE id='attempt'", (result,))
        db.execute("UPDATE workflow SET state=?,revision=revision+1 WHERE request='rid'", (result,))
        if result == 'verified':
            db.execute("""INSERT INTO resumes SELECT w.request FROM workflow w
                JOIN tool_extension_requests t ON t.id=w.request JOIN clients c ON t.owner_id=c.owner_id
                JOIN sessions s ON t.session_id=s.session_id AND s.owner_id=c.owner_id
                WHERE w.request='rid' AND c.enabled AND t.status='pending' AND s.status IN ('active','idle')""")


def snapshot(path):
    with transaction(path) as db:
        return (db.execute("SELECT stage FROM releases").fetchall(),
                db.execute("SELECT count(*) FROM resumes").fetchone()[0])


def race(*calls):
    barrier = Barrier(len(calls))
    def run(call):
        barrier.wait(timeout=5)
        return call()
    with ThreadPoolExecutor(len(calls)) as pool:
        return list(pool.map(run, calls))


def test_two_clients_and_restart(path):
    assert sorted(race(lambda: decide(path), lambda: decide(path))) == [0, 1]
    assert sorted(race(lambda: claim(path), lambda: claim(path))) == [0, 1]
    reconcile(path, 'no_receipt')
    assert snapshot(path) == ([('unknown',)], 0)
    assert not claim(path) and not decide(path)
    reconcile(path, 'healthy_and_sdk_ready')
    reconcile(path, 'healthy_and_sdk_ready')
    assert snapshot(path) == ([('verified',)], 1)


def test_reject_vs_accept(path):
    accepted, rejected = race(lambda: decide(path), lambda: decide(path, reject=True))
    assert accepted + rejected == 1
    assert claim(path) == accepted


def test_hidden_card_and_stale_click(path):
    with transaction(path) as db:
        db.execute("DELETE FROM turns WHERE turn_id='card'")
        db.execute("UPDATE workflow SET revision=4,bundle='verified-B'")
    assert not decide(path)
    assert not decide(path, rev=4)
    assert not decide(path, bundle='verified-B')
    assert snapshot(path) == ([], 0)
    assert decide(path, rev=4, bundle='verified-B')


@pytest.mark.parametrize('actor', ['alice','bob','unknown'])
def test_card_is_not_deploy_permission(path, actor):
    assert not decide(path, actor)
    assert snapshot(path) == ([], 0)


@pytest.mark.parametrize('change', [
    "UPDATE clients SET enabled=0 WHERE owner_id='alice'",
    "UPDATE clients SET role='user' WHERE owner_id='admin'",
    "DELETE FROM sessions WHERE session_id='src'",
    "UPDATE tool_extension_requests SET status='rejected'",
])
def test_invalidate_before_claim(path, change):
    assert decide(path)
    with transaction(path) as db:
        db.execute(change)
    assert not claim(path)
    assert snapshot(path) == ([('invalidated',)], 0)
    with transaction(path) as db:
        db.execute("INSERT INTO releases VALUES ('other','rid2','verified-B','queued','admin')")


def test_source_deleted_during_release(path):
    assert decide(path) and claim(path)
    with transaction(path) as db:
        db.execute("DELETE FROM sessions WHERE session_id='src'")
    reconcile(path, 'healthy_and_sdk_ready')
    assert snapshot(path) == ([('verified',)], 0)


@pytest.mark.parametrize('receipt,expected', [('restored','rolled_back'),('restore_failed','blocked')])
def test_rollback(path, receipt, expected):
    assert decide(path) and claim(path)
    reconcile(path, 'failed_health')
    reconcile(path, 'healthy_and_sdk_ready')
    assert snapshot(path) == ([('restoring',)], 0)
    reconcile(path, receipt)
    assert snapshot(path) == ([(expected,)], 0)
    assert not claim(path)


@pytest.mark.parametrize('stage', ['queued','inflight','unknown','restoring','blocked'])
def test_no_parallel_release(path, stage):
    assert decide(path)
    with transaction(path) as db:
        db.execute("UPDATE releases SET stage=?", (stage,))
        with pytest.raises(sqlite3.IntegrityError):
            db.execute("INSERT INTO releases VALUES ('other','rid2','verified-B','queued','admin')")


def release_digest(plan):
    """A test value for a versioned, immutable review record, not a signature."""
    import hashlib
    import json
    return hashlib.sha256(json.dumps(plan, sort_keys=True, separators=(',', ':'),
                                    allow_nan=False).encode()).hexdigest()


@pytest.fixture
def plan(path):
    release = dict(request='rid', source='tree-A', patch='diff-A', tests='report-A',
                   previous_image='image-1', previous_config='config-1',
                   image='image-2', config='config-2', policy='allowed-1')
    with transaction(path) as db:
        db.execute("UPDATE workflow SET bundle=?", (release_digest(release),))
    assert decide(path, bundle=release_digest(release))
    return release


def preflight(path, candidate, current):
    # Hypothesis: the executor holds an environment lock and can read both live identifiers.
    with transaction(path) as db:
        digest = db.execute("SELECT bundle FROM releases WHERE id='attempt'").fetchone()[0]
        if digest != release_digest(candidate) or current != (candidate['previous_image'], candidate['previous_config']):
            db.execute("UPDATE releases SET stage='invalidated' WHERE id='attempt' AND stage='queued'")
            db.execute("UPDATE workflow SET state='invalidated' WHERE request='rid' AND state='queued'")
            return False
    return claim(path)


@pytest.mark.parametrize('field', ['request','source','patch','tests','previous_image','previous_config',
                                   'image','config','policy'])
def test_approval_binds_both_changes(path, plan, field):
    assert not preflight(path, {**plan,field:'changed'}, ('image-1','config-1'))
    assert not preflight(path, plan, ('image-1','config-1'))
    assert snapshot(path) == ([('invalidated',)], 0)


@pytest.mark.parametrize('changed', [('different','config-1'),('image-1','different')])
def test_live_baseline_changed(path, plan, changed):
    assert not preflight(path, plan, changed)
    assert snapshot(path) == ([('invalidated',)], 0)


@pytest.mark.parametrize('applied', [('image-1','config-2'),('image-2','config-1')])
@pytest.mark.parametrize('recovered', [('image-1','config-1'),('image-2','config-1'),('image-1','config-2')])
def test_incomplete_environment_change(path, plan, applied, recovered):
    before = (plan['previous_image'], plan['previous_config'])
    assert preflight(path, plan, before)
    reconcile(path, 'healthy_and_sdk_ready' if applied == (plan['image'],plan['config']) else 'failed_health')
    assert snapshot(path) == ([('restoring',)], 0)
    reconcile(path, 'restored' if recovered == before else 'restore_failed')
    expected = 'rolled_back' if recovered == before else 'blocked'
    assert snapshot(path) == ([(expected,)], 0)


def wait_for_idle(path, elapsed):
    # Synthetic clock. Admission gate and idle check must share a transaction.
    with transaction(path) as db:
        db.execute("CREATE TABLE IF NOT EXISTS intake(id INTEGER PRIMARY KEY, closed INTEGER)")
        db.execute("INSERT OR IGNORE INTO intake VALUES(1,0)")
        if not db.execute("SELECT 1 FROM releases WHERE stage='queued'").fetchone():
            return 'inactive'
        busy = db.execute("""SELECT 1 FROM turns WHERE status IN ('queued','running')
            UNION ALL SELECT 1 FROM service_tasks WHERE status IN ('queued','running')
            UNION ALL SELECT 1 FROM tool_jobs WHERE finished IS NULL LIMIT 1""").fetchone()
        db.execute("UPDATE intake SET closed=?", (int(not busy),))
        return ('deferred' if elapsed>=300 else 'waiting') if busy else 'ready'


@pytest.mark.parametrize('cause',['no_change','new_image','new_config','revoked','changed_candidate'])
def test_deferred_release_rechecks_evidence(path,plan,cause):
    with transaction(path) as db:
        db.execute("""INSERT INTO turns(turn_id,session_id,status,request_id,created_at)
                      VALUES ('work','src','running','chat',1)""")
    assert wait_for_idle(path,299)=='waiting'
    assert wait_for_idle(path,300)=='deferred'
    with transaction(path) as db:
        assert db.execute("SELECT status FROM turns WHERE turn_id='work'").fetchone()==('running',)
        assert db.execute("SELECT closed FROM intake").fetchone()==(0,)
        db.execute("UPDATE turns SET status='completed' WHERE turn_id='work'")
        if cause=='revoked':
            db.execute("UPDATE clients SET enabled=0 WHERE owner_id='admin'")
    assert wait_for_idle(path,500)=='ready'
    current=('changed' if cause=='new_image' else 'image-1',
             'changed' if cause=='new_config' else 'config-1')
    candidate=dict(plan, patch='changed') if cause=='changed_candidate' else plan
    claimed=preflight(path,candidate,current)
    if not claimed:
        with transaction(path) as db:
            db.execute('UPDATE intake SET closed=0')
    assert bool(claimed)==(cause=='no_change')
    with transaction(path) as db:
        assert db.execute('SELECT closed FROM intake').fetchone()==(int(claimed),)
    assert snapshot(path)==([('inflight' if claimed else 'invalidated',)],0)
