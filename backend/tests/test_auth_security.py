
import jwt
import pytest

from app.core.security import hash_password, verify_password
from app.core.jwt import create_access_token, decode_access_token


def test_password_hashing():
    password = "TestPassword123!"

    hashed = hash_password(password)

    assert hashed != password
    assert verify_password(password, hashed)
    assert not verify_password("WrongPassword123!", hashed)


def test_jwt_token_creation():
    user_id = "test-user-123"

    token = create_access_token(user_id)
    payload = decode_access_token(token)

    assert payload["sub"] == user_id
    assert "exp" in payload
    assert "iat" in payload


def test_invalid_jwt_token():
    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token("invalid.token.value")
