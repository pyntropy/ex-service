"""Repository модуля pre_auth: доступ к hash-записям Valkey (приватно).

Тонкий слой над PreAuthPort: только запросы к хранилищу, без бизнес-логики
(правило 3). State-машина и шифрование ПДн — в Use Case / адаптере.
Класс обёрнут в Use Cases напрямую через порт; repository нужен для
прямых запросов (например, batch-чтения в тестах).
"""

from app.modules.pre_auth.ports import PreAuthPort


class PreAuthRepository:
    """Тонкая обёртка над портом хранилища anonymous-сессий."""

    def __init__(self, port: PreAuthPort) -> None:
        """Сохраняет порт хранилища (инжект через конструктор, D-4).

        Args:
            port: адаптер Valkey (боевой или mock).
        """
        self._port = port

    async def get(self, pre_auth_id: str):
        """Читает сессию по идентификатору (делегирование порту).

        Args:
            pre_auth_id: идентификатор сессии.

        Returns:
            Result[PreAuthSession, PreAuthError] — как у порта.
        """
        return await self._port.get(pre_auth_id)
