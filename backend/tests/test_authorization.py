from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.core.dependencies import get_admin_user


def test_admin_user_is_allowed():
    user = SimpleNamespace(role="admin")

    assert get_admin_user(user) is user


def test_regular_user_is_forbidden():
    user = SimpleNamespace(role="user")

    with pytest.raises(HTTPException) as exc:
        get_admin_user(user)

    assert exc.value.status_code == 403
    assert exc.value.detail == "Administrator privileges required."