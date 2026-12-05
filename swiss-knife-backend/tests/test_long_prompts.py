"""完整来源长文稿能够进入真实任务接口，超过站点上限时仍在提交前拒绝。"""

from uuid import UUID, uuid4

from support import configure_routes, csrf, login_admin, submit

from app.persistence.models import Job


def test_source_length_prompt_is_stored_without_truncation_and_limit_is_enforced(client):
    login_admin(client)
    (_, model_id), *_ = configure_routes(client, client.app.state.settings)
    prompt = "精确保留场景、物体和文字细节。" * 600
    assert len(prompt) > 8143
    created, fields = submit(client, model_id, prompt=prompt, count=1)
    with client.app.state.session_factory() as db:
        assert db.get(Job, UUID(created["id"])).prompt == prompt
    response = client.post(
        "/api/jobs/",
        data={**fields, "request_id": str(uuid4()), "prompt": "长" * 32001},
        headers=csrf(client),
    )
    assert response.status_code == 422
