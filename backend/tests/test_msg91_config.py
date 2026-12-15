import pytest

from app.integrations.messaging.whatsapp.msg91.config import (
    MSG91Config,
    MSG91ConfigurationError,
    get_msg91_config,
)
from app.core.config import settings


def test_get_msg91_config_with_valid_credentials(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "test-auth-key")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "919999999999")

    config = get_msg91_config()

    assert isinstance(config, MSG91Config)
    assert config.authkey == "test-auth-key"
    assert config.integrated_number == "919999999999"


def test_get_msg91_config_without_credentials(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "")

    with pytest.raises(MSG91ConfigurationError) as exc:
        get_msg91_config()

    assert "MSG91_AUTHKEY" in str(exc.value)
    assert "MSG91_INTEGRATED_NUMBER" in str(exc.value)


def test_get_msg91_config_with_missing_authkey(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "919999999999")

    with pytest.raises(MSG91ConfigurationError, match="MSG91_AUTHKEY"):
        get_msg91_config()


def test_get_msg91_config_with_missing_integrated_number(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "test-auth-key")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "")

    with pytest.raises(MSG91ConfigurationError, match="MSG91_INTEGRATED_NUMBER"):
        get_msg91_config()


def test_get_msg91_config_strips_whitespace(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "  test-auth-key  ")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "  919999999999  ")

    config = get_msg91_config()

    assert config.authkey == "test-auth-key"
    assert config.integrated_number == "919999999999"


def test_get_msg91_config_rejects_whitespace_only_values(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "   ")
    monkeypatch.setattr(settings, "MSG91_INTEGRATED_NUMBER", "   ")

    with pytest.raises(MSG91ConfigurationError):
        get_msg91_config()
