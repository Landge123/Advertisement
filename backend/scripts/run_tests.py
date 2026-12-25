"""Run Alembic and pytest against disposable local services."""
import os
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory

from cryptography.fernet import Fernet


def main():
    backend = Path(__file__).resolve().parents[1]
    project = "edureach-test-" + secrets.token_hex(6)
    password = secrets.token_hex(32)
    compose = [
        "docker", "compose", "-p", project, "-f",
        str(backend.parent / "infrastructure" / "compose.test.yml"),
    ]
    docker_env = dict(os.environ, TEST_PASSWORD=password)

    def port(service, internal):
        address = subprocess.check_output(
            [*compose, "port", service, internal], env=docker_env, text=True
        ).strip()
        host, number = address.rsplit(":", 1)
        if host != "127.0.0.1" or int(number) in (5432, 6379):
            raise RuntimeError("Expected a dedicated loopback port")
        return number

    try:
        subprocess.run([*compose, "up", "-d", "--wait", "--wait-timeout", "60"],
                       env=docker_env, check=True)
        db = port("db", "5432")
        cache = port("cache", "6379")
        with TemporaryDirectory() as uploads:
            env = dict(
                os.environ, APP_ENV="testing", UPLOAD_DIR=uploads,
                DATABASE_URL=f"postgresql+psycopg://test_runner:{password}@127.0.0.1:{db}/edureach_test",
                REDIS_URL=f"redis://127.0.0.1:{cache}/0",
                JWT_SECRET_KEY=secrets.token_hex(48),
                MSG91_CREDENTIALS_ENCRYPTION_KEY=Fernet.generate_key().decode(),
                MSG91_AUTHKEY="", MSG91_INTEGRATED_NUMBER="",
                ALLOW_PUBLIC_REGISTRATION="true",
            )
            subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"],
                           cwd=backend, env=env, check=True)
            return subprocess.call([sys.executable, "-m", "pytest", *sys.argv[1:]],
                                   cwd=backend, env=env)
    finally:
        subprocess.run([*compose, "down", "--volumes"], env=docker_env, check=True)


if __name__ == "__main__":
    sys.exit(main())
