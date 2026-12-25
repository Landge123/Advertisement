import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.integrations.messaging.whatsapp.msg91.config import MSG91Config


def make_settings(**overrides):
    values = dict(
        APP_ENV="testing",
        JWT_SECRET_KEY="private-signing-key",
        DATABASE_URL="postgresql://user:private-db@localhost/db",
        REDIS_URL="redis://:private-cache@localhost",
        MSG91_AUTHKEY="private-authkey",
        MSG91_CREDENTIALS_ENCRYPTION_KEY="private-provider-key",
    )
    return Settings(_env_file=None, **(values | overrides))


def test_settings_do_not_display_credentials():
    config = make_settings()
    for output in (repr(config), str(config), config.model_dump_json()):
        assert "private-" not in output
    assert "private-" not in repr(MSG91Config("private-authkey", "123"))


@pytest.mark.parametrize("name", ["JWT_SECRET_KEY", "DATABASE_URL", "REDIS_URL"])
def test_required_credentials_reject_whitespace(name):
    with pytest.raises(ValidationError):
        make_settings(**{name: " " * 64})


def test_startup_error_hides_settings():
    with pytest.raises(ValidationError) as error:
        make_settings(APP_ENV="production", TRUSTED_HOSTS="")
    assert "private-" not in str(error.value)
