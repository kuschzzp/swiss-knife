"""检查Worker和注册挑战表的清理集成，不触发生成请求。"""

from datetime import timedelta
from uuid import uuid4

from app.auth.challenges import CaptchaChallenge
from app.generation.execution import clean_storage
from app.persistence.database import utc_now


def test_worker_removes_only_expired_registration_challenges(client):
    factory = client.app.state.session_factory
    expired_id, active_id = uuid4(), uuid4()
    now = utc_now()
    with factory.begin() as db:
        db.add_all(
            [
                CaptchaChallenge(
                    id=expired_id,
                    answer_digest="a" * 64,
                    binding_key="b" * 64,
                    expires_at=now - timedelta(seconds=1),
                ),
                CaptchaChallenge(
                    id=active_id,
                    answer_digest="c" * 64,
                    binding_key="d" * 64,
                    expires_at=now + timedelta(minutes=3),
                ),
            ]
        )
    clean_storage(factory, client.app.state.settings)
    with factory() as db:
        assert db.get(CaptchaChallenge, expired_id) is None
        assert db.get(CaptchaChallenge, active_id) is not None
