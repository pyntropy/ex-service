"""Pydantic-схемы модуля registration."""

from pydantic import BaseModel, EmailStr, Field


class EmailRequest(BaseModel):
    """Запрос email-OTP для регистрации."""

    email: EmailStr = Field(
        ...,
        description="Email пользователя (RFC 5322)",
        examples=["user@company.ru"],
    )


class RegistrationEmailResponse(BaseModel):
    """Ответ на запрос email-OTP."""

    step: str = Field(
        default="email_otp_sent",
        description="Текущий шаг регистрации",
    )
