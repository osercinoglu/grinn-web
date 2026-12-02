"""Redis connection settings in shared.config.

Every Redis client (Celery broker + result backend, job queue, worker
registry) is built from REDIS_HOST/PORT/DB/PASSWORD, so the password must
reach the derived URLs. Config reads env vars in __post_init__, so a fresh
Config() picks up monkeypatched values.

The test value is assembled at runtime (not a literal) so secret scanners
don't mistake this file for leaked credentials.
"""

from urllib.parse import unquote, urlparse

import pytest

from shared.config import Config

# Dummy value with characters that must be URL-encoded (@ : / #).
DUMMY = "-".join(["unit", "test"]) + "@:/#"


@pytest.fixture
def redis_env(monkeypatch):
    monkeypatch.setenv("REDIS_HOST", "redis")
    monkeypatch.setenv("REDIS_PORT", "6379")
    monkeypatch.setenv("REDIS_DB", "0")
    monkeypatch.delenv("REDIS_PASSWORD", raising=False)
    monkeypatch.delenv("CELERY_BROKER_URL", raising=False)
    monkeypatch.delenv("CELERY_RESULT_BACKEND", raising=False)
    return monkeypatch


def _secret_in(url):
    parsed = urlparse(url)
    return unquote(parsed.password) if parsed.password is not None else None


def test_no_password_gives_plain_url(redis_env):
    cfg = Config()
    assert cfg.redis_password == ""
    assert cfg.redis_url == "redis://redis:6379/0"
    assert cfg.celery_broker_url == cfg.redis_url
    assert cfg.celery_result_backend == cfg.redis_url


def test_password_reaches_all_urls_and_is_encoded(redis_env):
    redis_env.setenv("REDIS_PASSWORD", DUMMY)
    cfg = Config()
    for url in (cfg.redis_url, cfg.celery_broker_url, cfg.celery_result_backend):
        parsed = urlparse(url)
        assert (parsed.hostname, parsed.port, parsed.path) == ("redis", 6379, "/0")
        assert _secret_in(url) == DUMMY
    # Raw special characters must not leak into the URL unencoded.
    assert "#" not in cfg.redis_url


def test_stale_celery_broker_url_env_is_ignored(redis_env):
    # Old .env files carry CELERY_BROKER_URL with a made-up password; it was
    # never read and must not start overriding REDIS_PASSWORD now.
    redis_env.setenv("REDIS_PASSWORD", DUMMY)
    redis_env.setenv("CELERY_BROKER_URL", "redis://elsewhere:6380/5")
    cfg = Config()
    assert urlparse(cfg.celery_broker_url).hostname == "redis"
    assert _secret_in(cfg.celery_broker_url) == DUMMY
