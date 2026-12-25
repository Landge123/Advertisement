import uuid

from app.integrations.messaging.whatsapp.msg91.schemas import (
    SendTemplateRequest,
)


class MockWhatsAppClient:
    """
    Local-only provider simulator.
    Does not make HTTP requests or contact a real provider.
    """

    async def send_template(
        self,
        request: SendTemplateRequest,
    ) -> dict:
        return {
            "status": "success",
            "request_id": f"mock-{uuid.uuid4()}",
            "provider": "mock",
            "message": "Simulated delivery accepted.",
        }
