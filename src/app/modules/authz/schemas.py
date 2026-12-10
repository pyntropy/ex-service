"""Pydantic DTO модуля authz (public surface — могут импортироваться извне)."""

from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    """Запрос входа: логин и пароль (обязательные, непустые)."""

    login: str = Field(min_length=1, description="Логин пользователя")
    password: str = Field(min_length=1, description="Пароль пользователя")


class LoginResponse(BaseModel):
    """Ответ входа: токены, выданные IdP, без изменений."""

    access_token: str = Field(description="Токен доступа (JWT)")
    token_type: str = Field(description="Тип токена (Bearer)")
    expires_in: int = Field(description="Время жизни access-токена, секунд")
    refresh_token: str | None = Field(default=None, description="Токен обновления или null")
