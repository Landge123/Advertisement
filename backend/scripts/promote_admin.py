
import sys
from pathlib import Path

# Add backend root to Python's import path.
BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from sqlalchemy import text
from app.core.database import engine


def main():
    email = input(
        "Enter the exact email address of the administrator: "
    ).strip().lower()

    if not email:
        raise SystemExit("Email cannot be empty.")

    with engine.begin() as connection:
        result = connection.execute(
            text("""
                UPDATE users
                SET role = 'admin'
                WHERE lower(email) = :email
            """),
            {"email": email},
        )

        if result.rowcount != 1:
            raise SystemExit(
                f"Expected exactly one matching user; "
                f"updated {result.rowcount} rows."
            )

    print("Administrator role assigned successfully.")


if __name__ == "__main__":
    main()
