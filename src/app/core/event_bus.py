"""Event Bus: публикация доменных событий после commit (transactional outbox).

См. instructions/architecture.md — core/event_bus.py: публикация событий после commit.
"""

from collections.abc import Callable
from typing import Any


class EventBus:
    """Шина доменных событий.

    Подписчики регистрируются на события, публикуются после commit.
    """

    def __init__(self) -> None:
        """Инициализирует пустую шину."""
        self._subscribers: dict[type, list[Callable[[Any], Any]]] = {}

    def subscribe(self, event_type: type, handler: Callable[[Any], Any]) -> None:
        """Подписывает обработчик на событие.

        Args:
            event_type: тип события.
            handler: обработчик (async callable).
        """
        if event_type not in self._subscribers:
            self._subscribers[event_type] = []
        self._subscribers[event_type].append(handler)

    async def publish(self, event: Any) -> None:
        """Публикует событие всем подписчикам.

        Args:
            event: доменное событие.
        """
        event_type = type(event)
        handlers = self._subscribers.get(event_type, [])
        for handler in handlers:
            await handler(event)
