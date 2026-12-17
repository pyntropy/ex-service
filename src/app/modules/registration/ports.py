"""Порты модуля registration: зависимости от внешних сервисов (DI через конструктор).

KeycloakAdminPort — работа с Keycloak Admin API: проверка существования
пользователя по email/телефону, создание/удаление пользователя, установка пароля.
"""

from typing import Protocol


class KeycloakAdminPort(Protocol):
    """Порт для работы с Keycloak Admin API."""

    async def find_user_by_email(self, email: str) -> str | None:
        """Ищет пользователя по email в Keycloak.

        Args:
            email: email пользователя.

        Returns:
            ID пользователя (string) если найден; None если не найден.
            При недоступности Keycloak — raise (обрабатывается Use Case).
        """
        ...

    async def find_user_by_phone(self, phone: str) -> str | None:
        """Ищет пользователя по телефону в Keycloak.

        Args:
            phone: телефон пользователя (E.164).

        Returns:
            ID пользователя (string) если найден; None если не найден.
            При недоступности Keycloak — raise (обрабатывается Use Case).
        """
        ...

    async def create_user(
        self,
        email: str,
        first_name: str,
        last_name: str,
        middle_name: str | None = None,
        phone: str | None = None,
    ) -> str:
        """Создаёт пользователя в Keycloak (admin API POST /users).

        Args:
            email: email пользователя (username).
            first_name: имя.
            last_name: фамилия.
            middle_name: отчество (опционально, attributes).
            phone: телефон (опционально, attributes).

        Returns:
            ID созданного пользователя (UUID из Keycloak).

        Raises:
            Exception: при недоступности Keycloak (обрабатывается Use Case).
        """
        ...

    async def set_password(self, user_id: str, password: str) -> None:
        """Устанавливает пароль пользователя (admin API PUT /users/{id}/credentials).

        Args:
            user_id: ID пользователя.
            password: пароль.

        Raises:
            Exception: при недоступности Keycloak (обрабатывается Use Case).
        """
        ...

    async def delete_user(self, user_id: str) -> None:
        """Удаляет пользователя из Keycloak (admin API DELETE /users/{id}).

        Используется для компенсации при сбое БД после создания пользователя.

        Args:
            user_id: ID пользователя.

        Raises:
            Exception: при недоступности Keycloak (обрабатывается Use Case).
        """
        ...
