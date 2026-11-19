"""首次配置引导：可直接启动、现有配置不变、并发安全及容器环境变量模式。"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest
from dotenv import dotenv_values

from app.core import bootstrap
from app.core.configuration import ConfigurationError
from app.core.environment import ensure_environment, initialize_environment
from app.core.settings import Settings

TEMPLATE = Path(__file__).resolve().parents[2] / ".env.example"


def test_missing_environment_is_created_with_complete_private_configuration(tmp_path):
    destination = tmp_path / ".env"
    assert ensure_environment(destination, TEMPLATE)
    settings = Settings(_env_file=destination)
    settings.validate_runtime()
    values = dotenv_values(destination)
    assert values["DATABASE_TYPE"] == "sqlite"
    assert settings.database_type == "sqlite"
    assert len(settings.secret_key) >= 32 and settings.admin_password
    assert destination.stat().st_mode & 0o777 == 0o600
    assert not list(tmp_path.glob(".env.initialize-*"))
    other = tmp_path / "second.env"
    initialize_environment(other, TEMPLATE)
    second = dotenv_values(other)
    assert values["STUDIO_SECRET_KEY"] != second["STUDIO_SECRET_KEY"]
    assert values["STUDIO_CHANNEL_KEY"] != second["STUDIO_CHANNEL_KEY"]
    assert values["STUDIO_ADMIN_PASSWORD"] != second["STUDIO_ADMIN_PASSWORD"]


def test_existing_environment_is_never_changed_even_when_values_are_missing(tmp_path):
    destination = tmp_path / ".env"
    original = b"# manually configured\nDATABASE_TYPE=postgresql\nSTUDIO_SECRET_KEY=\n"
    destination.write_bytes(original)
    assert not ensure_environment(destination, TEMPLATE)
    assert destination.read_bytes() == original
    with pytest.raises(FileExistsError):
        initialize_environment(destination, TEMPLATE)
    assert destination.read_bytes() == original


def test_concurrent_startup_publishes_one_complete_environment(tmp_path):
    """每个竞争进程看到的都是可解析完整文件，而不是open(O_EXCL)之后的空文件。"""
    destination = tmp_path / ".env"

    def start(_index):
        created = ensure_environment(destination, TEMPLATE)
        settings = Settings(_env_file=destination)
        settings.validate_runtime()
        return created, destination.read_bytes()

    with ThreadPoolExecutor(max_workers=8) as workers:
        outcomes = list(workers.map(start, range(16)))
    assert sum(created for created, _content in outcomes) == 1
    assert all(content == outcomes[0][1] for _created, content in outcomes)
    assert not list(tmp_path.glob(".env.initialize-*"))


def test_publish_race_preserves_the_winner_and_removes_temporary_file(tmp_path, monkeypatch):
    destination = tmp_path / ".env"
    winner = b"# another process completed the configuration\n"

    def another_process_wins(_temporary, target):
        target.write_bytes(winner)
        raise FileExistsError()

    monkeypatch.setattr("app.core.environment.os.link", another_process_wins)
    assert not ensure_environment(destination, TEMPLATE)
    assert destination.read_bytes() == winner
    assert not list(tmp_path.glob(".env.initialize-*"))


def test_failed_publish_leaves_no_partial_environment(tmp_path, monkeypatch):
    destination = tmp_path / ".env"

    def denied(*_args):
        raise PermissionError("test-only permission failure")

    monkeypatch.setattr("app.core.environment.os.link", denied)
    with pytest.raises(PermissionError):
        initialize_environment(destination, TEMPLATE)
    assert not destination.exists()
    assert not list(tmp_path.glob(".env.initialize-*"))


def test_environment_variable_deployment_does_not_require_template_or_write_file(
    tmp_path, monkeypatch
):
    destination = tmp_path / ".env"
    monkeypatch.setenv("STUDIO_SECRET_KEY", "environment-supplied-test-key-at-least-32")
    assert not ensure_environment(destination, tmp_path / "missing-template")
    assert not destination.exists()


def test_missing_template_and_config_is_actionable_without_making_empty_file(tmp_path, monkeypatch):
    for key in ["STUDIO_SECRET_KEY", "STUDIO_CHANNEL_KEY", "DATABASE_TYPE", "DATABASE_URL"]:
        monkeypatch.delenv(key, raising=False)
    destination = tmp_path / ".env"
    with pytest.raises(ConfigurationError) as error:
        ensure_environment(destination, tmp_path / "missing-template")
    assert error.value.field == "ENV_TEMPLATE"
    assert not destination.exists()


def test_bootstrap_uses_shared_file_and_reports_missing_field_without_overwriting(
    tmp_path, monkeypatch, caplog
):
    destination = tmp_path / ".env"
    destination.write_text("STUDIO_SECRET_KEY=\n")
    monkeypatch.setattr(
        bootstrap, "ensure_environment", lambda: ensure_environment(destination, TEMPLATE)
    )
    monkeypatch.setattr(bootstrap, "Settings", lambda: Settings(_env_file=destination))
    monkeypatch.setattr(bootstrap, "configure_logging", lambda *_args, **_kwargs: {})
    with pytest.raises(SystemExit) as error:
        bootstrap.prepare_runtime("web")
    assert error.value.code == 1
    record = next(item for item in caplog.records if getattr(item, "event", "") == "config.invalid")
    assert record.fields["invalid_field"] == "STUDIO_SECRET_KEY"
    assert destination.read_text() == "STUDIO_SECRET_KEY=\n"
