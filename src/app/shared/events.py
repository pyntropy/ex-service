"""Контракты доменных событий (shared/events.py — единственная точка пересечения модулей).

Имена: <Entity><PastTenseVerb>Event (правило 9 архитектуры).
События immutable (frozen dataclass); event_handlers модулей подписываются
только на контракты из этого файла.
"""

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class UserRegisteredEvent:
    """Пользователь зарегистрирован (финальный шаг регистрации).

    Пишется в outbox в той же транзакции, что и users (transactional outbox).
    Фоновый outbox-воркер (Celery) публикует событие после commit; обработчик
    аудита асинхронно пишет audit_logs.

    Поля:
        user_id: ID пользователя (UUID v7, строка).
        email: email пользователя.
        device_info: информация об устройстве (user_agent, ip_address, ...).
        created_at: время создания события (UTC).
        published_at: время публикации (NULL = не опубликовано; заполняет воркер).
    """

    user_id: str
    email: str
    device_info: dict
    created_at: datetime
    published_at: datetime | None = field(default=None)
