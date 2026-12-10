"""Result-паттерн ex-service: ожидаемые ошибки — значение, а не исключение (правило 5).

Минимальная реализация (D-5): Ok(value) / Err(error), is_ok/is_err, value/error;
без map/and_then «на всякий случай». Доступ к отсутствующей стороне (value у Err
или error у Ok) бросает MissingValueError — это программная ошибка вызывающего
кода, а не доменный сценарий.
"""

from dataclasses import dataclass


class MissingValueError(RuntimeError):
    """Обращение к отсутствующей стороне Result (value у Err или error у Ok)."""


@dataclass(frozen=True)
class Ok[T, E]:
    """Успешный результат: содержит значение типа T."""

    value: T

    @property
    def is_ok(self) -> bool:
        """Признак успеха: True."""
        return True

    @property
    def is_err(self) -> bool:
        """Признак ошибки: False."""
        return False

    @property
    def error(self) -> E:
        """Ошибка недоступна: результат успешен.

        Raises:
            MissingValueError: всегда — у Ok нет ошибки.
        """
        raise MissingValueError("Result is Ok: значение доступно в .value")


@dataclass(frozen=True)
class Err[T, E]:
    """Ожидаемая доменная ошибка: содержит ошибку типа E."""

    error: E

    @property
    def is_ok(self) -> bool:
        """Признак успеха: False."""
        return False

    @property
    def is_err(self) -> bool:
        """Признак ошибки: True."""
        return True

    @property
    def value(self) -> T:
        """Значение недоступно: результат — ошибка.

        Raises:
            MissingValueError: всегда — у Err нет значения.
        """
        raise MissingValueError("Result is Err: ошибка доступна в .error")


type Result[T, E] = Ok[T, E] | Err[T, E]
"""Юнион-псевдоним для аннотаций: Result[T, E] = Ok[T, E] | Err[T, E]."""
