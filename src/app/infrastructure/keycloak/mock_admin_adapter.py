"""Mock-адаптер Keycloak Admin API: email/телефон всегда свободны для тестов.

Реализует KeycloakAdminPort без сети: find_user_by_email()/find_user_by_phone()
всегда возвращают None; create_user() возвращает фиксированный UUID.
Выбирается по AUTH_PROVIDER=mock (как MockKeycloakAdapter для authz).
"""

import uuid6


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

    async def create_user(
        self,
        email: str,
        first_name: str,
        last_name: str,
        middle_name: str | None = None,
        phone: str | None = None,
    ) -> str:
        """Возвращает фиксированный UUID пользователя — заглушка для тестов.

        Args:
            email: email пользователя (игнорируется).
            first_name: имя (игнорируется).
            last_name: фамилия (игнорируется).
            middle_name: отчество (игнорируется).
            phone: телефон (игнорируется).

        Returns:
            UUID v7 (строка) — новый пользователь "создан".
        """
        return str(uuid6.uuid7())

    async def set_password(self, user_id: str, password: str) -> None:
        """No-op: пароль не сохраняется — заглушка для тестов.

        Args:
            user_id: ID пользователя (игнорируется).
            password: пароль (игнорируется).
        """

    async def delete_user(self, user_id: str) -> None:
        """No-op: пользователь не удаляется — заглушка для тестов.

        Args:
            user_id: ID пользователя (игнорируется).
        """
