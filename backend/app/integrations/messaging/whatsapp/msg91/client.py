
import httpx

from app.integrations.messaging.whatsapp.msg91.config import get_msg91_config
from app.integrations.messaging.whatsapp.msg91.exceptions import (
    MSG91APIError,
    MSG91ConnectionError,
    MSG91RateLimitError,
)
from app.integrations.messaging.whatsapp.msg91.schemas import SendTemplateRequest


MSG91_TEMPLATE_URL = (
    "https://control.msg91.com/api/v5/whatsapp/"
    "whatsapp-outbound-message/bulk/"
)


class MSG91Client:
    def __init__(self, timeout: float = 20.0, config=None):
        self.config = config or get_msg91_config()
        self.timeout = timeout

    async def send_template(self, request: SendTemplateRequest) -> dict:
        headers = {
            "authkey": self.config.authkey,
            "accept": "application/json",
            "content-type": "application/json",
        }

        payload = request.model_dump()
        payload["integrated_number"] = self.config.integrated_number

        try:
            async with httpx.AsyncClient(timeout=self.timeout, follow_redirects=False) as client:
                response = await client.post(
                    MSG91_TEMPLATE_URL,
                    headers=headers,
                    json=payload,
                )

            response.raise_for_status()

        except httpx.TimeoutException as exc:
            raise MSG91ConnectionError(
                "MSG91 request timed out. Delivery outcome is uncertain."
            ) from exc

        except httpx.HTTPStatusError as exc:
            if exc.response.status_code == 429:
                raise MSG91RateLimitError(
                    "MSG91 rate limit rejected the request."
                ) from exc

            raise MSG91APIError(
                f"MSG91 returned HTTP {exc.response.status_code}."
            ) from exc

        except httpx.RequestError as exc:
            raise MSG91ConnectionError(
                "Unable to connect to MSG91."
            ) from exc

        try:
            result = response.json()
        except ValueError as exc:
            raise MSG91APIError(
                "MSG91 returned invalid JSON."
            ) from exc

        if not isinstance(result, dict):
            raise MSG91APIError(
                "MSG91 returned an unexpected response format."
            )

        if result.get("hasError") is True:
            raise MSG91APIError(
                "MSG91 rejected the template request."
            )

        if result.get("status") != "success":
            raise MSG91APIError(
                "MSG91 did not confirm successful acceptance."
            )

        return result
