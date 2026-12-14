"""兑换入账和任务混合额度的隔离回归，不调用上游。"""

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, inspect, select
from support import csrf, login_admin, register_member, submit
from test_user_management import model

from app.generation.quota import quota_today, settle_quota, user_quota
from app.persistence.database import utc_now
from app.persistence.models import (
    CreditBalance,
    CreditEntry,
    DailyUsage,
    Job,
    RedemptionCode,
    StudioPolicy,
    User,
)
from app.persistence.schema import bootstrap_database
from app.redemption import admin as code_admin
from app.redemption import service as code_service


def batch(client, count=2, amount=100, **changes):
    body = {
        "request_id": str(uuid4()),
        "note": "线下发放",
        "count": count,
        "amount": amount,
        "expires_at": (utc_now() + timedelta(days=7)).isoformat(),
        **changes,
    }
    result = client.post("/api/admin/redemption-batches/", json=body, headers=csrf(client))
    assert result.status_code == 201, result.text
    delivery = client.get(f"/api/admin/redemption-batches/{result.json()['id']}/delivery/")
    assert delivery.status_code == 200, delivery.text
    return result.json(), delivery.json()["codes"], body


def redeem(client, value):
    return client.post("/api/profile/redeem/", json={"code": value}, headers=csrf(client))


def test_batch_idempotency_masking_and_single_use(client):
    login_admin(client)
    created, codes, body = batch(client)
    retry = client.post("/api/admin/redemption-batches/", json=body, headers=csrf(client))
    assert retry.json()["id"] == created["id"]
    assert (
        client.post(
            "/api/admin/redemption-batches/", json={**body, "amount": 2}, headers=csrf(client)
        ).status_code
        == 409
    )
    page = client.get("/api/admin/redemption-codes/?q=线下").json()
    assert page["total"] == 2
    assert codes[0]["code"] not in str(page)
    assert "no-store" in retry.headers["cache-control"]
    assert redeem(client, codes[0]["code"]).status_code == 403
    register_member(client, "redeemer")
    normalized = "  " + codes[0]["code"].replace("-", " ").lower() + "  "
    first = redeem(client, normalized)
    assert first.status_code == 200, first.text
    assert first.json()["session"]["quota"]["credit_available"] == 100
    assert first.json()["session"]["quota"]["remaining"] == 150
    assert not first.json()["already_redeemed"]
    assert redeem(client, codes[0]["code"]).json()["already_redeemed"]
    assert client.get("/api/profile/credits/").json()["total"] == 1
    assert client.get("/api/admin/redemption-codes/").status_code == 403
    assert client.post("/api/profile/redeem/", json={"code": codes[1]["code"]}).status_code == 403
    register_member(client, "other-redeemer")
    assert redeem(client, codes[0]["code"]).status_code == 409
    assert client.get("/api/profile/credits/").json()["items"] == []
    with client.app.state.session_factory() as db:
        entries = list(db.scalars(select(CreditEntry)))
        assert len(entries) == 1 and codes[0]["code"] not in str(entries[0].__dict__)


def test_expiry_revocation_and_recovery_after_expiry(client, monkeypatch):
    login_admin(client)
    created, codes, _ = batch(client, count=3)
    path = f"/api/admin/redemption-codes/{codes[0]['id']}/revoke/"
    assert client.post(path, headers=csrf(client)).status_code == 200
    assert client.post(path, headers=csrf(client)).status_code == 200
    register_member(client, "managed-member")
    assert redeem(client, codes[0]["code"]).status_code == 400
    assert redeem(client, codes[1]["code"]).status_code == 200
    future = utc_now() + timedelta(days=8)
    monkeypatch.setattr("app.redemption.service.utc_now", lambda: future)
    assert redeem(client, codes[1]["code"]).json()["already_redeemed"]
    assert redeem(client, codes[2]["code"]).status_code == 400
    login_admin(client)
    monkeypatch.setattr("app.redemption.admin.utc_now", lambda: future)
    states = {row["status"] for row in client.get("/api/admin/redemption-codes/").json()["items"]}
    assert states == {"revoked", "redeemed", "expired"}
    assert (
        client.get(f"/api/admin/redemption-batches/{created['id']}/delivery/").json()["codes"] == []
    )


def test_mixed_reservation_partial_settlement_cross_day_and_failure(client, monkeypatch):
    model_id = model(client)
    _, codes, _ = batch(client)
    register_member(client, "managed-member")
    assert redeem(client, codes[0]["code"]).status_code == 200
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.get(StudioPolicy, 1).daily_user_limit = 1
    result, fields = submit(client, model_id, count=2)
    repeated = client.post("/api/jobs/", data=fields, headers=csrf(client))
    assert repeated.json()["id"] == result["id"]
    with factory.begin() as db:
        job = db.get(Job, UUID(result["id"]))
        assert job.credit_reserved == 1
        balance = db.get(CreditBalance, job.user_id)
        assert (balance.balance, balance.reserved) == (100, 1)
        monkeypatch.setattr(
            "app.generation.quota.quota_today", lambda: quota_today() + timedelta(days=1)
        )
        settle_quota(db, job, 1)
        settle_quota(db, job, 1)
        job.status = Job.Status.SUCCEEDED
    monkeypatch.undo()
    session = client.get("/api/session/").json()["quota"]
    assert session["free_remaining"] == 0 and session["credit_available"] == 100
    second, _ = submit(client, model_id, count=2)
    with factory.begin() as db:
        job = db.get(Job, UUID(second["id"]))
        assert job.credit_reserved == 2
        settle_quota(db, job, 1)
        job.status = Job.Status.SUCCEEDED
    third, _ = submit(client, model_id)
    with factory.begin() as db:
        job = db.get(Job, UUID(third["id"]))
        settle_quota(db, job, 0)
        job.status = Job.Status.FAILED
    assert client.get("/api/session/").json()["quota"]["credit_available"] == 99
    with factory() as db:
        assert all(
            (usage.used, usage.credit_used, usage.reserved, usage.credit_reserved) == (2, 1, 0, 0)
            for usage in db.scalars(select(DailyUsage))
        )
        user = db.scalar(select(User).where(User.username == "managed-member"))
        assert user_quota(db, user)["free_remaining"] == 0
    login_admin(client)
    admin_user = client.get("/api/admin/users/?q=managed-member").json()["items"][0]
    assert admin_user["quota"]["used"] == 1
    assert admin_user["quota"]["credit_available"] == 99


def test_site_limit_preserves_balance_and_zero_free_can_use_credits(client):
    model_id = model(client)
    _, codes, _ = batch(client)
    register_member(client, "managed-member")
    redeem(client, codes[0]["code"])
    with client.app.state.session_factory.begin() as db:
        policy = db.get(StudioPolicy, 1)
        policy.daily_user_limit = 0
        policy.daily_site_limit = 0
    fields = {
        "request_id": str(uuid4()),
        "model": model_id,
        "prompt": "离线测试",
        "size": "1024x1024",
        "count": 1,
    }
    assert client.post("/api/jobs/", data=fields, headers=csrf(client)).status_code == 429
    assert client.get("/api/session/").json()["quota"]["credit_available"] == 100
    with client.app.state.session_factory.begin() as db:
        db.get(StudioPolicy, 1).daily_site_limit = 100
    result, _ = submit(client, model_id)
    with client.app.state.session_factory() as db:
        assert db.get(Job, UUID(result["id"])).credit_reserved == 1


def test_version_eleven_migration_preserves_old_usage(client):
    model_id = model(client)
    register_member(client, "migration-member")
    finished, _ = submit(client, model_id, count=2)
    queued, _ = submit(client, model_id, count=2)
    factory = client.app.state.session_factory
    with factory.begin() as db:
        engine = db.get_bind()
        task = db.get(Job, UUID(finished["id"]))
        settle_quota(db, task, 2)
        task.status = Job.Status.SUCCEEDED
        user_id = task.user_id
        for usage in db.scalars(select(DailyUsage)):
            usage.used = 9
    with engine.begin() as connection:
        for table in (CreditEntry.__table__, CreditBalance.__table__, RedemptionCode.__table__):
            table.drop(connection)
        connection.exec_driver_sql("DROP TABLE redemption_batches")
        # 复制已有旧列和行，移除版本12字段及其约束，真实经过新增列分支。
        for table, new_columns in (
            ("daily_usage", {"credit_used", "credit_reserved"}),
            ("jobs", {"credit_reserved", "quota_settled"}),
        ):
            columns = ", ".join(
                f'"{column["name"]}"'
                for column in inspect(connection).get_columns(table)
                if column["name"] not in new_columns
            )
            connection.exec_driver_sql(f"CREATE TABLE {table}_v11 AS SELECT {columns} FROM {table}")
            connection.exec_driver_sql(f"DROP TABLE {table}")
            connection.exec_driver_sql(f"ALTER TABLE {table}_v11 RENAME TO {table}")
        connection.exec_driver_sql(
            "CREATE UNIQUE INDEX v11_daily_usage_scope ON daily_usage (date, scope)"
        )
        connection.exec_driver_sql("UPDATE studio_schema_revision SET version = 11")
    bootstrap_database(engine, client.app.state.settings)
    bootstrap_database(engine, client.app.state.settings)
    with factory() as db:
        usage = db.scalar(select(DailyUsage))
        assert (usage.used, usage.reserved, usage.credit_used, usage.credit_reserved) == (
            9,
            2,
            0,
            0,
        )
        assert db.get(Job, UUID(finished["id"])).quota_settled
        old_queued = db.get(Job, UUID(queued["id"]))
        assert not old_queued.quota_settled and old_queued.credit_reserved == 0
        assert user_quota(db, db.get(User, user_id))["credit_available"] == 0
    with factory.begin() as db:
        settle_quota(db, db.get(Job, UUID(finished["id"])), 2)
        settle_quota(db, db.get(Job, UUID(queued["id"])), 1)
    with factory() as db:
        assert all(
            (usage.used, usage.reserved, usage.credit_used, usage.credit_reserved) == (10, 0, 0, 0)
            for usage in db.scalars(select(DailyUsage))
        )


def test_two_users_compete_for_one_code_without_double_credit(client):
    login_admin(client)
    _, codes, _ = batch(client, count=1)
    register_member(client, "parallel-one")
    register_member(client, "parallel-two")
    factory = client.app.state.session_factory
    with factory() as db:
        ids = list(
            db.scalars(select(User.id).where(User.username.in_(("parallel-one", "parallel-two"))))
        )

    def attempt(user_id):
        with factory() as db:
            try:
                return code_service.redeem(db, db.get(User, user_id), codes[0]["code"])["amount"]
            except HTTPException as exc:
                return exc.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, ids))
    assert sorted(outcomes) == [100, 409]
    with factory() as db:
        assert db.scalar(select(func.sum(CreditBalance.balance))) == 100
        assert db.scalar(select(func.count()).select_from(CreditEntry)) == 1


def test_redemption_competes_with_revocation_atomically(client):
    login_admin(client)
    _, codes, _ = batch(client, count=1)
    register_member(client, "parallel-member")
    factory = client.app.state.session_factory
    with factory() as db:
        actor_id = db.scalar(select(User.id).where(User.is_superuser.is_(True)))
        user_id = db.scalar(select(User.id).where(User.username == "parallel-member"))

    def attempt(revoking):
        with factory() as db:
            try:
                if revoking:
                    code_admin.revoke(db, db.get(User, actor_id), UUID(codes[0]["id"]))
                    return "revoked"
                code_service.redeem(db, db.get(User, user_id), codes[0]["code"])
                return "redeemed"
            except HTTPException:
                return "rejected"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, (False, True)))
    assert outcomes.count("rejected") == 1
    with factory() as db:
        code = db.get(RedemptionCode, UUID(codes[0]["id"]))
        assert bool(code.redeemed_at) != bool(code.revoked_at)
        assert db.scalar(select(func.coalesce(func.sum(CreditBalance.balance), 0))) == (
            100 if code.redeemed_at else 0
        )


def test_credit_reservation_released_once_on_ban_and_ledger_survives_job_cleanup(client):
    model_id = model(client)
    _, codes, _ = batch(client)
    register_member(client, "managed-member")
    redeem(client, codes[0]["code"])
    factory = client.app.state.session_factory
    with factory.begin() as db:
        db.get(StudioPolicy, 1).daily_user_limit = 0
    job, _ = submit(client, model_id, count=2)
    login_admin(client)
    row = client.get("/api/admin/users/?q=managed-member").json()["items"][0]
    body = {"is_active": False, "reason": "离线额度验证", "expected_version": row["version"]}
    banned = client.put(f"/api/admin/users/{row['id']}/status/", json=body, headers=csrf(client))
    assert banned.status_code == 200
    assert banned.json()["user"]["quota"]["credit_available"] == 100
    with factory.begin() as db:
        task = db.get(Job, UUID(job["id"]))
        settle_quota(db, task, 0)
        db.delete(task)
    with factory() as db:
        balance = db.get(CreditBalance, row["id"])
        assert (balance.balance, balance.reserved) == (100, 0)
        assert db.scalar(select(func.count()).select_from(CreditEntry)) == 3


def test_expiry_boundary_rate_limit_and_forced_password_change(client, monkeypatch):
    login_admin(client)
    _, codes, body = batch(client)
    register_member(client, "managed-member")
    with client.app.state.session_factory() as db:
        expiry = db.get(RedemptionCode, UUID(codes[0]["id"])).expires_at
    monkeypatch.setattr("app.redemption.service.utc_now", lambda: expiry)
    assert redeem(client, codes[0]["code"]).status_code == 400
    monkeypatch.undo()
    for _ in range(29):
        assert redeem(client, "WRONG").status_code == 400
    assert redeem(client, codes[1]["code"]).status_code == 429
    with client.app.state.session_factory.begin() as db:
        user = db.scalar(select(User).where(User.username == "managed-member"))
        user.must_change_password = True
    assert client.get("/api/profile/credits/").status_code == 403
    assert redeem(client, codes[1]["code"]).status_code == 403
