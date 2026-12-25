
from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Request,
    status,
)
from redis.exceptions import RedisError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.core.rate_limit import (
    clear_login_failures,
    get_login_attempts,
    record_login_failure,
)
from app.modules.auth.service import (
    authenticate_user,
    register_user,
)
from app.schemas.auth import (
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
)


router = APIRouter(
    prefix="/auth",
    tags=["Authentication"],
)


@router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
def register(
    user_data: UserRegister,
    db: Session = Depends(get_db),
):
    if not settings.ALLOW_PUBLIC_REGISTRATION:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Public registration is disabled",
        )

    try:
        return register_user(db, user_data)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )


@router.post(
    "/login",
    response_model=TokenResponse,
)
def login(
    user_data: UserLogin,
    request: Request,
    db: Session = Depends(get_db),
):
    email = str(user_data.email).strip().lower()

    # Use the direct connection address.
    # Do not trust X-Forwarded-For unless a trusted proxy
    # is explicitly configured.
    client_ip = (
        request.client.host
        if request.client
        else "unknown"
    )

    try:
        attempts, ttl = get_login_attempts(
            email,
            client_ip,
        )

        if attempts >= settings.LOGIN_RATE_LIMIT_ATTEMPTS:
            retry_after = max(ttl, 1)

            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Too many failed login attempts. Try again later.",
                headers={"Retry-After": str(retry_after)},
            )

        token = authenticate_user(
            db,
            email,
            user_data.password,
        )

        if not token:
            record_login_failure(
                email,
                client_ip,
            )

            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password",
                headers={"WWW-Authenticate": "Bearer"},
            )

        clear_login_failures(
            email,
            client_ip,
        )

        return {
            "access_token": token,
            "token_type": "bearer",
        }

    except RedisError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Authentication service temporarily unavailable",
            headers={"Retry-After": "5"},
        )


@router.get(
    "/me",
    response_model=UserResponse,
)
def read_current_user(
    current_user=Depends(get_current_user),
):
    return current_user
