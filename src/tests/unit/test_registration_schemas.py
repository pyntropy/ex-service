"""Unit-тесты Pydantic-схем модуля registration."""

import pytest
from app.modules.registration.schemas import EmailRequest, RegistrationEmailResponse
from pydantic import ValidationError


def test_email_request_valid() -> None:
    """EmailRequest принимает корректный email."""
    request = EmailRequest(email="user@company.ru")
    assert request.email == "user@company.ru"


def test_email_request_invalid_format() -> None:
    """EmailRequest отклоняет некорректный формат email."""
    with pytest.raises(ValidationError) as exc_info:
        EmailRequest(email="invalid-email")
    assert "email" in str(exc_info.value)


def test_email_request_missing_field() -> None:
    """EmailRequest требует поле email."""
    with pytest.raises(ValidationError) as exc_info:
        EmailRequest()  # type: ignore[call-arg]
    assert "email" in str(exc_info.value)


def test_registration_email_response_default_step() -> None:
    """RegistrationEmailResponse имеет дефолтный step='email_otp_sent'."""
    response = RegistrationEmailResponse()
    assert response.step == "email_otp_sent"


def test_registration_email_response_custom_step() -> None:
    """RegistrationEmailResponse принимает произвольный step."""
    response = RegistrationEmailResponse(step="custom_step")
    assert response.step == "custom_step"
