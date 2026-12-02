"""Redis connection settings in shared.config.

Every Redis client (Celery broker + result backend, job queue, worker
registry) is built from REDIS_HOST/PORT/DB/PASSWORD, so the password must
reach the derived URLs. Config reads env vars in __post_init__, so a fresh
Config() picks up monkeypatched values.
"""

import pytest

from shared.config import Config


@pytest.fixture
def redis_env(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "redis")
    monkeypatch.setenv("REDIS_PORT", "6379")
    monkeypatch.setenv("REDIS_DB", "0")
    monkeypatch.delenv("REDIS_PASSWORD", raising=False)
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_RESULT_BACKEND", raising=False)
    return monkeypatch


def test_no_password_gives_plain_url(redis_env):
    cfg = Config()
    assert cfg.redis_password == ""
    assert cfg.redis_url == "redis://redis:6379/0"
    assert cfg.celery_broker_url == cfg.redis_url
    assert cfg.celery_result_backend == cfg.redis_url


def test_password_is_url_encoded_into_all_urls(redis_env):
    redis_env.setenv("REDIS_PASSWORD", "p@ss:w/rd#1")
    cfg = Config()
    expected = "redis://:p%40ss%3Aw%2Frd%231@redis:6379/0"
    assert cfg.redis_password == "p@ss:w/rd#1"
    assert cfg.redis_url == expected
    assert cfg.celery_broker_url == expected
    assert cfg.celery_result_backend == expected


def test_stale_celery_broker_url_env_is_ignored(redis_env):
    # Old .env files carry CELERY_BROKER_URL with a made-up password; it was
    # never read and must not start overriding REDIS_PASSWORD now.
    redis_env.setenv("REDIS_PASSWORD", "real")
    redis_env.setenv("CELERY_BROKER_URL", "redis://:stale@elsewhere:6379/0")
    cfg = Config()
    assert cfg.celery_broker_url == "redis://:real@redis:6379/0"
