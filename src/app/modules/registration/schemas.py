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


class OtpCodeRequest(BaseModel):
    """Запрос подтверждения OTP-кода."""

    code: str = Field(
        ...,
        description="6-значный OTP-код",
        examples=["123456"],
        min_length=6,
        max_length=6,
        pattern=r"^\d{6}$",
    )


class RegistrationEmailVerifyResponse(BaseModel):
    """Ответ на подтверждение email-OTP."""

    step: str = Field(
        default="phone",
        description="Текущий шаг регистрации",
    )


class PhoneRequest(BaseModel):
    """Запрос SMS-OTP для регистрации."""

    phone: str = Field(
        ...,
        description="Телефон пользователя (E.164, формат +7...)",
        examples=["+79991234567"],
        pattern=r"^\+[1-9]\d{10,14}$",
    )


class RegistrationPhoneResponse(BaseModel):
    """Ответ на запрос SMS-OTP."""

    step: str = Field(
        default="phone_otp_sent",
        description="Текущий шаг регистрации",
    )


class RegistrationPhoneVerifyResponse(BaseModel):
    """Ответ на подтверждение SMS-OTP."""

    step: str = Field(
        default="profile",
        description="Текущий шаг регистрации",
    )
