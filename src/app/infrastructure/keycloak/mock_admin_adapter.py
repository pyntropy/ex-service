"""Mock-адаптер Keycloak Admin API: email всегда свободен для тестов.

Реализует KeycloakAdminPort без сети: find_user_by_email() всегда возвращает None.
Выбирается по AUTH_PROVIDER=mock (как MockKeycloakAdapter для authz).
"""


class MockKeycloakAdminAdapter:
    """Реализация KeycloakAdminPort без сети: email всегда свободен."""

    async def find_user_by_email(self, email: str) -> str | None:
        """Возвращает None (email всегда свободен) — заглушка для тестов.

        Args:
            email: email пользователя (игнорируется).

        Returns:
            None — email всегда свободен (user enumeration закрыт на уровне API).
        """
        return None
