"""共享pytest资源入口：统一提供隔离的应用、数据库与HTTP客户端。"""

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from support import ADMIN

from app.core.settings import Settings
from main import create_app


@pytest.fixture
def client(tmp_path):
    """每个用例独占SQLite、媒体目录与随机加密密钥；忽略本机.env。"""
    settings = Settings(
        _env_file=None,
        database_url=f"sqlite:///{tmp_path / 'admin.sqlite3'}",
        secret_key="admin-test-signing-key-000000000000",
        channel_key=Fernet.generate_key().decode(),
        media_root=tmp_path / "media",
        admin_username=ADMIN["username"],
        admin_password=ADMIN["password"],
        allowed_hosts="testserver",
        secure_cookies=False,
    )
    with TestClient(create_app(settings)) as browser:
        yield browser
