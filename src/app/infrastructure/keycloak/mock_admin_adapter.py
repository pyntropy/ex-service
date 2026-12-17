"""Mock-адаптер Keycloak Admin API: email/телефон всегда свободны для тестов.

Реализует KeycloakAdminPort без сети: find_user_by_email() и find_user_by_phone()
всегда возвращают None. Выбирается по AUTH_PROVIDER=mock (как MockKeycloakAdapter для authz).
"""


class MockKeycloakAdminAdapter:
    """Реализация KeycloakAdminPort без сети: email/телефон всегда свободны."""

    async def find_user_by_email(self, email: str) -> str | None:
        """Возвращает None (email всегда свободен) — заглушка для тестов.

        Args:
            email: email пользователя (игнорируется).

        Returns:
            None — email всегда свободен (user enumeration закрыт на уровне API).
        """
        return None

    async def find_user_by_phone(self, phone: str) -> str | None:
        """Возвращает None (телефон всегда свободен) — заглушка для тестов.

        Args:
            phone: телефон пользователя (игнорируется).

        Returns:
            None — телефон всегда свободен (user enumeration закрыт на уровне API).
        """
        return None
