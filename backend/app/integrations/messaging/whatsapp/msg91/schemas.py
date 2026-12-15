from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class TemplateLanguage(BaseModel):
    code: str = Field(min_length=2, max_length=20)
    policy: str = "deterministic"


class TemplateRecipient(BaseModel):
    to: list[str] = Field(min_length=1)
    components: dict[str, dict[str, Any]] = Field(default_factory=dict)

    @field_validator("to")
    @classmethod
    def validate_recipients(cls, recipients: list[str]) -> list[str]:
        for number in recipients:
            if not number.isdigit():
                raise ValueError(
                    "Recipient numbers must contain digits only, "
                    "including the country code."
                )
        return recipients


class WhatsAppTemplate(BaseModel):
    name: str = Field(min_length=1, max_length=512)
    language: TemplateLanguage
    to_and_components: list[TemplateRecipient] = Field(min_length=1)


class TemplatePayload(BaseModel):
    type: str = "template"
    template: WhatsAppTemplate


class SendTemplateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content_type: str = "template"
    payload: TemplatePayload