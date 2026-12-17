"""Порты модуля registration: зависимости от внешних сервисов (DI через конструктор).

KeycloakAdminPort — проверка существования пользователя по email в Keycloak (admin API).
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
