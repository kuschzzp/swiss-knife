"""使用真实任务和数据库事务，模拟上游生成以验证 Worker 并发。"""

from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Barrier, Event
from uuid import UUID

import pytest
from pydantic import ValidationError
from sqlalchemy import select
from support import create_channel, csrf, login_admin, model_payload, register_member, submit

from app.core.settings import Settings
from app.generation import execution
from app.persistence.models import DailyUsage, Job
from app.providers import GeneratedImage


def queue_jobs(client, count):
    login_admin(client)
    channel = create_channel(client)
    response = client.post(
        "/api/admin/models/", json=model_payload(channel["id"]), headers=csrf(client)
    )
    assert response.status_code == 201
    model_id = response.json()["id"]
    assert register_member(client, "worker-member").status_code == 201
    return {
        prompt: UUID(submit(client, model_id, prompt=prompt)[0]["id"])
        for prompt in (f"并发任务 {index}" for index in range(count))
    }


def test_worker_refills_available_slots_and_drains_on_stop(client, monkeypatch):
    jobs = queue_jobs(client, 4)
    first, second, third, fourth = jobs
    releases = {prompt: Event() for prompt in jobs}
    started = Queue()
    handlers = {}
    factory, settings = client.app.state.session_factory, client.app.state.settings
    settings.worker_concurrency = 2

    def generate(_protocol, *, prompt, **_options):
        started.put(prompt)
        assert releases[prompt].wait(10), "测试未及时释放生成任务"
        return [GeneratedImage(b"worker-test-image", "image/png", "png")]

    monkeypatch.setattr(execution, "generate_images", generate)
    monkeypatch.setattr(execution.signal, "signal", handlers.__setitem__)
    with ThreadPoolExecutor(max_workers=1) as runner:
        worker = runner.submit(execution.run_worker, factory, settings)
        try:
            assert {started.get(timeout=5), started.get(timeout=5)} == {first, second}
            with factory() as db:
                assert [db.get(Job, job_id).status for job_id in jobs.values()] == [
                    Job.Status.RUNNING,
                    Job.Status.RUNNING,
                    Job.Status.QUEUED,
                    Job.Status.QUEUED,
                ]
            releases[first].set()
            assert started.get(timeout=5) == third
        finally:
            handlers[execution.signal.SIGTERM](execution.signal.SIGTERM, None)
            for release in releases.values():
                release.set()
        worker.result(timeout=5)

    with factory() as db:
        assert all(
            db.get(Job, jobs[prompt]).status == Job.Status.SUCCEEDED
            for prompt in (first, second, third)
        )
        assert db.get(Job, jobs[fourth]).status == Job.Status.QUEUED
        assert [(row.used, row.reserved) for row in db.scalars(select(DailyUsage))] == [(3, 1)] * 2
    assert started.empty()


def test_concurrent_claims_do_not_generate_or_settle_the_same_job_twice(client, monkeypatch):
    queue_jobs(client, 1)
    factory, settings = client.app.state.session_factory, client.app.state.settings
    ready = Barrier(2)
    calls = Queue()

    def generate(_protocol, *, prompt, **_options):
        calls.put(prompt)
        return [GeneratedImage(b"worker-test-image", "image/png", "png")]

    def process():
        ready.wait(timeout=5)
        return execution.process_next_job(factory, settings)

    monkeypatch.setattr(execution, "generate_images", generate)
    with ThreadPoolExecutor(max_workers=2) as runners:
        results = [runners.submit(process) for _ in range(2)]
        assert sorted(result.result(timeout=5) for result in results) == [False, True]
    assert calls.qsize() == 1
    with factory() as db:
        assert [(row.used, row.reserved) for row in db.scalars(select(DailyUsage))] == [(1, 0)] * 2


def test_worker_concurrency_setting_reads_environment_and_validates_positive_values(monkeypatch):
    monkeypatch.delenv("STUDIO_WORKER_CONCURRENCY", raising=False)
    assert Settings(_env_file=None).worker_concurrency == 5
    monkeypatch.setenv("STUDIO_WORKER_CONCURRENCY", "7")
    assert Settings(_env_file=None).worker_concurrency == 7
    monkeypatch.setenv("STUDIO_WORKER_CONCURRENCY", "0")
    with pytest.raises(ValidationError, match="STUDIO_WORKER_CONCURRENCY"):
        Settings(_env_file=None)
