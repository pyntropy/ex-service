"""Порты модуля registration: зависимости от внешних сервисов (DI через конструктор).

KeycloakAdminPort — проверка существования пользователя по email/телефону в Keycloak (admin API).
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
