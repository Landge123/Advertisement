from getpass import getpass

from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.user import User

email = input("Registered email: ").strip().lower()
new_password = getpass("Enter new password: ")
confirm_password = getpass("Confirm new password: ")
if not 8 <= len(new_password) <= 128:
    raise SystemExit("Password must contain 8 to 128 characters.")

if new_password != confirm_password:
    raise SystemExit("Passwords do not match.")

db = SessionLocal()

try:
    user = db.scalar(select(User).where(User.email == email))

    if not user:
        raise SystemExit("User not found. Check the registered email.")

    user.hashed_password = hash_password(new_password)

    db.commit()

    print("Password reset successfully.")

finally:
    db.close()
