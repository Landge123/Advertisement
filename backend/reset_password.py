from sqlalchemy import select

from app.backend.app.core.database import SessionLocal
from app.backend.app.core.security import hash_password
from app.backend.app.models.user import User

email = input("Registered email: ").strip().lower()
new_password = input("Enter new password: ")
confirm_password = input("Confirm new password: ")
if len(new_password) < 8:
    raise SystemExit("Password must contain at least 8 characters.")

if new_password != confirm_password:
    raise SystemExit("Passwords do not match.")

db = SessionLocal()

try:
    user = db.scalar(select(User).where(User.email == email))

    if not user:
        raise SystemExit("User not found. Check the registered email.")

    user.hashed_password = hash_password(new_password)
    user.is_active = True

    db.commit()

    print("Password reset successfully.")

finally:
    db.close()
