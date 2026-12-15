from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.jwt import create_access_token
from app.core.security import hash_password, verify_password
from app.models.user import User
from app.schemas.auth import UserRegister
from sqlalchemy.exc import IntegrityError


def register_user(db: Session, user_data: UserRegister) -> User:
    existing_user = db.scalar(
        select(User).where(User.email == str(user_data.email).lower())
    )

    if existing_user:
        raise ValueError("Email is already registered")

    user = User(
        email=str(user_data.email).lower(),
        full_name=user_data.full_name,
        hashed_password=hash_password(user_data.password),
    )

    try:
        db.add(user)
        db.commit()
        db.refresh(user)
        return user

    except IntegrityError:
        db.rollback()
        raise ValueError("Email is already registered")


def authenticate_user(
    db: Session,
    email: str,
    password: str,
) -> str | None:

    user = db.scalar(
        select(User).where(User.email == email.lower())
    )

    if not user or not user.is_active:
        return None

    if not verify_password(password, user.hashed_password):
        return None

    return create_access_token(str(user.id))