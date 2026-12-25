
class MSG91Error(Exception):
    """Base exception for MSG91 integration errors."""


class MSG91APIError(MSG91Error):
    """Raised when MSG91 returns an unsuccessful API response."""


class MSG91RateLimitError(MSG91APIError):
    """Raised when MSG91 explicitly rejects a request due to rate limiting."""


class MSG91ConnectionError(MSG91Error):
    """Raised when the MSG91 API cannot be reached."""
