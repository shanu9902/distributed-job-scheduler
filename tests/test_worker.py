import pytest
from datetime import datetime, timedelta

from backend.database.models import User, Organization, Project, Queue, Job, JobStatus, RetryPolicy
from worker.worker_engine import WorkerEngine
from worker.executors import run_executor

def test_worker_claiming_logic(db_session, monkeypatch):
    # Setup dependencies
    user = User(email="worker_test@corp.com", password_hash="pw", full_name="Worker tester")
    db_session.add(user)
    db_session.flush()
    
    org = Organization(name="Test Org")
    db_session.add(org)
    db_session.flush()
    
    proj = Project(organization_id=org.id, name="Test Project")
    db_session.add(proj)
    db_session.flush()

    # Create a Queue with concurrency limit = 1
    queue = Queue(
        project_id=proj.id,
        name="test_queue",
        priority=5,
        concurrency_limit=1,
        is_paused=False
    )
    db_session.add(queue)
    db_session.flush()

    # Create 2 jobs in the queue
    job1 = Job(queue_id=queue.id, name="http_request", status=JobStatus.QUEUED, payload={"x": 1}, priority=1)
    job2 = Job(queue_id=queue.id, name="http_request", status=JobStatus.QUEUED, payload={"x": 2}, priority=2)
    db_session.add_all([job1, job2])
    db_session.commit()

    # Instantiate WorkerEngine
    engine = WorkerEngine(worker_id="test-worker-node")

    # Monkeypatch sessionmaker in worker engine to use our testing db session
    monkeypatch.setattr("worker.worker_engine.SessionLocal", lambda: db_session)
    # Prevent the worker engine from closing the test's DB session
    monkeypatch.setattr(db_session, "close", lambda: None)

    # 1. First poll should claim the highest priority job (job2 has priority 2, job1 has 1)
    claimed1 = engine.poll_and_claim_job()
    assert claimed1 is not None
    assert claimed1.id == job2.id
    assert claimed1.status == JobStatus.CLAIMED

    # 2. Second poll should return None because queue has concurrency_limit = 1, and we have 1 active (claimed) job!
    db_session.expire_all()
    claimed2 = engine.poll_and_claim_job()
    assert claimed2 is None

    # 3. Release/Complete job2 to free up concurrency
    db_session.expire_all()
    job2.status = JobStatus.COMPLETED
    db_session.commit()

    # Now we should be able to claim job1
    db_session.expire_all()
    claimed3 = engine.poll_and_claim_job()
    assert claimed3 is not None
    db_session.expire_all()
    assert claimed3.id == job1.id

    # 4. Test Pausing: Pause queue and verify no claiming
    db_session.expire_all()
    job3 = Job(queue_id=queue.id, name="http_request", status=JobStatus.QUEUED, payload={"x": 3})
    queue.is_paused = True
    db_session.add(job3)
    db_session.commit()

    claimed_paused = engine.poll_and_claim_job()
    assert claimed_paused is None  # Paused, cannot claim

def test_workflow_dependencies(db_session, monkeypatch):
    # Setup project and queue
    user = User(email="dep_test@corp.com", password_hash="pw", full_name="Dep tester")
    db_session.add(user)
    db_session.flush()
    org = Organization(name="Org")
    db_session.add(org)
    db_session.flush()
    proj = Project(organization_id=org.id, name="Project")
    db_session.add(proj)
    db_session.flush()
    queue = Queue(project_id=proj.id, name="q", priority=1, concurrency_limit=5, is_paused=False)
    db_session.add(queue)
    db_session.flush()

    # Job A (Parent)
    job_parent = Job(queue_id=queue.id, name="computation", status=JobStatus.QUEUED, payload={})
    db_session.add(job_parent)
    db_session.flush()

    # Job B (Child, depends on A)
    job_child = Job(queue_id=queue.id, name="computation", status=JobStatus.QUEUED, payload={}, parent_job_id=job_parent.id)
    db_session.add(job_child)
    db_session.commit()

    engine = WorkerEngine(worker_id="test-worker")
    monkeypatch.setattr("worker.worker_engine.SessionLocal", lambda: db_session)
    monkeypatch.setattr(db_session, "close", lambda: None)

    # 1. Try to claim: Parent should be claimed, but Child should NOT be claimed because parent status is 'queued'
    claimed_first = engine.poll_and_claim_job()
    assert claimed_first.id == job_parent.id

    # Child should not be eligible yet
    db_session.expire_all()
    claimed_second = engine.poll_and_claim_job()
    assert claimed_second is None

    # 2. Mark parent COMPLETED
    db_session.expire_all()
    job_parent.status = JobStatus.COMPLETED
    db_session.commit()

    # Now child is eligible and should be claimed
    db_session.expire_all()
    claimed_third = engine.poll_and_claim_job()
    assert claimed_third.id == job_child.id
