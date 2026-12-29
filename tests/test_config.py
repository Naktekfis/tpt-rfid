"""get_config() refuses to start on an unknown environment or a public key."""

import pytest
from werkzeug.security import generate_password_hash

import config

EXAMPLE_KEY = "your-secret-key-here-generate-with-secrets.token_hex(32)"


@pytest.mark.parametrize("env", [None, "", "Production", "prod"])
def test_unknown_flask_env_stops_the_start(monkeypatch, env):
    if env is None:
        monkeypatch.delenv("FLASK_ENV")
    else:
        monkeypatch.setenv("FLASK_ENV", env)
    with pytest.raises(SystemExit):
        config.get_config()


@pytest.mark.parametrize(
    "key", ["", "dev-secret-key-change-in-production", EXAMPLE_KEY, "test", "demo"]
)
def test_production_refuses_an_empty_or_public_key(monkeypatch, key):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", key)
    with pytest.raises(SystemExit):
        config.get_config()


def test_valid_settings_start(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "f" * 64)
    monkeypatch.setenv("ADMIN_PIN_HASH", "set")
    assert config.get_config() is config.ProductionConfig
    monkeypatch.setenv("FLASK_ENV", "development")
    monkeypatch.setenv("SECRET_KEY", "")
    assert config.get_config() is config.DevelopmentConfig


@pytest.mark.parametrize("pin_hash", [None, ""])
def test_production_refuses_a_missing_admin_pin_hash(monkeypatch, pin_hash):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "f" * 64)
    if pin_hash is None:
        monkeypatch.delenv("ADMIN_PIN_HASH", raising=False)
    else:
        monkeypatch.setenv("ADMIN_PIN_HASH", pin_hash)
    with pytest.raises(SystemExit, match="ADMIN_PIN_HASH"):
        config.get_config()


def test_production_accepts_an_explicit_hash_of_the_default_pin(monkeypatch):
    monkeypatch.setenv("FLASK_ENV", "production")
    monkeypatch.setenv("SECRET_KEY", "f" * 64)
    monkeypatch.setenv("ADMIN_PIN_HASH", generate_password_hash(config.Config.DEFAULT_ADMIN_PIN))
    assert config.get_config() is config.ProductionConfig
