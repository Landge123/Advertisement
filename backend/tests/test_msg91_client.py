import httpx
import pytest
import respx

from app.core.config import settings
from app.integrations.messaging.whatsapp.msg91.client import (
    MSG91Client,
    MSG91_TEMPLATE_URL,
)
from app.integrations.messaging.whatsapp.msg91.exceptions import (
    MSG91APIError,
    MSG91ConnectionError,
)
from app.integrations.messaging.whatsapp.msg91.schemas import (
    SendTemplateRequest,
)


@pytest.fixture
def msg91_credentials(monkeypatch):
    monkeypatch.setattr(settings, "MSG91_AUTHKEY", "test-auth-key")
    monkeypatch.setattr(
        settings, "MSG91_INTEGRATED_NUMBER", "919999999999"
    )


@pytest.fixture
def template_request():
    return SendTemplateRequest.model_validate({
        "payload": {
            "template": {
                "name": "campaign_offer",
                "language": {"code": "en"},
                "to_and_components": [
                    {
                        "to": ["918888888888"],
                        "components": {},
                    }
                ],
            }
        }
    })


@pytest.mark.asyncio
@respx.mock
async def test_send_template_success(
    msg91_credentials, template_request
):
    route = respx.post(MSG91_TEMPLATE_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "success",
                "hasError": False,
                "request_id": "test-request-123",
            },
        )
    )

    client = MSG91Client()

    result = await client.send_template(template_request)

    assert route.called
    assert result["status"] == "success"
    assert result["request_id"] == "test-request-123"

    sent_request = route.calls.last.request

    assert sent_request.headers["authkey"] == "test-auth-key"

    import json
    payload = json.loads(sent_request.content)

    assert payload == {
        "integrated_number": "919999999999",
        "content_type": "template",
        "payload": {
            "type": "template",
            "template": {
                "name": "campaign_offer",
                "language": {
                    "code": "en",
                    "policy": "deterministic",
                },
                "to_and_components": [
                    {
                        "to": ["918888888888"],
                        "components": {},
                    }
                ],
            },
        },
    }


@pytest.mark.asyncio
@respx.mock
async def test_send_template_api_error(
    msg91_credentials, template_request
):
    respx.post(MSG91_TEMPLATE_URL).mock(
        return_value=httpx.Response(400, json={"error": "Bad request"})
    )

    client = MSG91Client()

    with pytest.raises(MSG91APIError, match="HTTP 400"):
        await client.send_template(template_request)


@pytest.mark.asyncio
@respx.mock
async def test_send_template_provider_rejection(
    msg91_credentials, template_request
):
    respx.post(MSG91_TEMPLATE_URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "status": "failed",
                "hasError": True,
                "errors": ["Invalid template"],
            },
        )
    )

    client = MSG91Client()

    with pytest.raises(MSG91APIError):
        await client.send_template(template_request)


@pytest.mark.asyncio
@respx.mock
async def test_send_template_invalid_json(
    msg91_credentials, template_request
):
    respx.post(MSG91_TEMPLATE_URL).mock(
        return_value=httpx.Response(200, text="not-json")
    )

    client = MSG91Client()

    with pytest.raises(MSG91APIError, match="invalid JSON"):
        await client.send_template(template_request)


@pytest.mark.asyncio
@respx.mock
async def test_send_template_timeout(
    msg91_credentials, template_request
):
    respx.post(MSG91_TEMPLATE_URL).mock(
        side_effect=httpx.ReadTimeout("Request timed out")
    )

    client = MSG91Client()

    with pytest.raises(MSG91ConnectionError, match="timed out"):
        await client.send_template(template_request)


@pytest.mark.asyncio
@respx.mock
async def test_send_template_connection_error(
    msg91_credentials, template_request
):
    respx.post(MSG91_TEMPLATE_URL).mock(
        side_effect=httpx.ConnectError("Connection failed")
    )

    client = MSG91Client()

    with pytest.raises(MSG91ConnectionError, match="Unable to connect"):
        await client.send_template(template_request)