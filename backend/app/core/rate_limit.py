
import hashlib

import redis

from app.core.config import settings


_redis_client = None


def get_redis_client() -> redis.Redis:
    global _redis_client

    if _redis_client is None:
        _redis_client = redis.Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=3,
            socket_timeout=3,
        )

    return _redis_client


def _login_key(email: str, client_ip: str) -> str:
    identity = f"{email.strip().lower()}:{client_ip}"
    digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()

    return f"auth:login:failures:{digest}"


def get_login_attempts(
    email: str,
    client_ip: str,
) -> tuple[int, int]:
    key = _login_key(email, client_ip)
    client = get_redis_client()

    pipeline = client.pipeline(transaction=True)
    pipeline.get(key)
    pipeline.ttl(key)

    attempts, ttl = pipeline.execute()

    return int(attempts or 0), max(int(ttl or 0), 0)


def record_login_failure(
    email: str,
    client_ip: str,
) -> int:
    key = _login_key(email, client_ip)
    client = get_redis_client()

    pipeline = client.pipeline(transaction=True)
    pipeline.incr(key)
    pipeline.expire(
        key,
        settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
        nx=True,
    )

    result = pipeline.execute()

    return int(result[0])


def clear_login_failures(
    email: str,
    client_ip: str,
) -> None:
    key = _login_key(email, client_ip)
    get_redis_client().delete(key)
