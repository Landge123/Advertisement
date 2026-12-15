import pytest
from pydantic import ValidationError

from app.integrations.messaging.whatsapp.msg91.schemas import (
    SendTemplateRequest,
    TemplateRecipient,
)


def test_valid_template_request():
    request = SendTemplateRequest.model_validate({
        "content_type": "template",
        "payload": {
            "type": "template",
            "template": {
                "name": "campaign_offer",
                "language": {"code": "en", "policy": "deterministic"},
                "to_and_components": [
                    {
                        "to": ["919999999999"],
                        "components": {},
                    }
                ],
            },
        },
    })

    assert request.content_type == "template"
    assert request.payload.template.name == "campaign_offer"
    assert request.payload.template.to_and_components[0].to == [
        "919999999999"
    ]


def test_rejects_empty_template_name():
    with pytest.raises(ValidationError):
        SendTemplateRequest.model_validate({
            "payload": {
                "template": {
                    "name": "",
                    "language": {"code": "en"},
                    "to_and_components": [{"to": ["919999999999"]}],
                }
            }
        })


def test_rejects_invalid_recipient_number():
    with pytest.raises(ValidationError):
        TemplateRecipient(to=["+919999999999"])


def test_rejects_empty_recipient_list():
    with pytest.raises(ValidationError):
        TemplateRecipient(to=[])


def test_rejects_empty_template_recipient_groups():
    with pytest.raises(ValidationError):
        SendTemplateRequest.model_validate({
            "payload": {
                "template": {
                    "name": "campaign_offer",
                    "language": {"code": "en"},
                    "to_and_components": [],
                }
            }
        })


def test_rejects_unexpected_top_level_fields():
    with pytest.raises(ValidationError):
        SendTemplateRequest.model_validate({
            "content_type": "template",
            "unexpected": "value",
            "payload": {},
        })