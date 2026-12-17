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
    pre_auth_id: str | None = Field(
        default=None,
        description=(
            "Идентификатор pre_auth-сессии (UUID v7). None при занятом email "
            "(сессия не создаётся, user enumeration закрыт)."
        ),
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


class ProfileRequest(BaseModel):
    """Запрос профиля и пароля для завершения регистрации."""

    last_name: str = Field(
        ...,
        description="Фамилия (только буквы/дефисы/пробелы, ≤ 128)",
        examples=["Иванов"],
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-zА-Яа-яЁё\- ]+$",
    )
    first_name: str = Field(
        ...,
        description="Имя (только буквы/дефисы/пробелы, ≤ 128)",
        examples=["Иван"],
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-zА-Яа-яЁё\- ]+$",
    )
    middle_name: str | None = Field(
        default=None,
        description="Отчество (опционально, ≤ 128)",
        examples=["Иванович"],
        max_length=128,
        pattern=r"^[A-Za-zА-Яа-яЁё\- ]+$",
    )
    password: str = Field(
        ...,
        description="Пароль (≥ 12 символов, complexity: цифра + заглавная + строчная + спецсимвол)",
        examples=["Str0ngP@ssw0rd!"],
        min_length=12,
        max_length=128,
    )
    password_confirm: str = Field(
        ...,
        description="Подтверждение пароля (должно совпадать с password)",
        examples=["Str0ngP@ssw0rd!"],
        min_length=12,
        max_length=128,
    )


class UserProfile(BaseModel):
    """Профиль пользователя в ответе регистрации."""

    id: str = Field(
        ...,
        description="ID пользователя (UUID v7)",
    )
    email: str = Field(
        ...,
        description="Email пользователя",
    )
    phone: str = Field(
        ...,
        description="Телефон пользователя (E.164)",
    )
    last_name: str = Field(
        ...,
        description="Фамилия",
    )
    first_name: str = Field(
        ...,
        description="Имя",
    )
    middle_name: str | None = Field(
        default=None,
        description="Отчество (опционально)",
    )
    status: str = Field(
        ...,
        description="Статус пользователя (pending_verification)",
    )


class RegistrationProfileResponse(BaseModel):
    """Ответ на завершение регистрации: профиль + токены."""

    user: UserProfile = Field(
        ...,
        description="Профиль пользователя",
    )
    access_token: str = Field(
        ...,
        description="Токен доступа (JWT)",
    )
    expires_in: int = Field(
        ...,
        description="Время жизни access-токена, секунд",
    )
