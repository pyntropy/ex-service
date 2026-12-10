"""ModuleRegistry: реестр контрактов модулей (правило 6 архитектуры).

Регистрация: register_contract(Protocol, instance). Получение: resolve(Protocol) —
никогда не возвращает None: отсутствие регистрации = ContractNotRegisteredError.
Контракты с зависимостями регистрируются в composition root (main.py), так как
модуль не может импортировать infrastructure с адаптерами (D-4).
"""

from typing import Any, TypeVar

P = TypeVar("P")


class ContractNotRegisteredError(RuntimeError):
    """Контракт не зарегистрирован в ModuleRegistry."""


class ModuleRegistry:
    """Реестр соответствий «Protocol-контракт → экземпляр реализации»."""

    def __init__(self) -> None:
        """Инициализирует пустой реестр."""
        self._contracts: dict[type, Any] = {}

    def register_contract(self, contract: type[P], instance: P) -> None:
        """Регистрирует экземпляр реализации для контракта contract.

        Args:
            contract: Protocol-контракт (ключ реестра).
            instance: экземпляр реализации.
        """
        self._contracts[contract] = instance

    def resolve(self, contract: type[P]) -> P:
        """Возвращает экземпляр, зарегистрированный для контракта contract.

        Args:
            contract: Protocol-контракт.

        Returns:
            P: зарегистрированный экземпляр (никогда None).

        Raises:
            ContractNotRegisteredError: контракт не зарегистрирован.
        """
        try:
            return self._contracts[contract]
        except KeyError:
            raise ContractNotRegisteredError(
                f"контракт {getattr(contract, '__name__', contract)} не зарегистрирован"
            ) from None


module_registry = ModuleRegistry()
# Глобальный реестр контрактов: единый для всего приложения (правило 6).
