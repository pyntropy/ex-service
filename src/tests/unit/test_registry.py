"""Unit-тесты ModuleRegistry: регистрация, резолв, ошибка при отсутствии (правило 6)."""

from typing import Protocol

import pytest
from app.core.registry import ContractNotRegisteredError, ModuleRegistry, module_registry


class GreeterProtocol(Protocol):
    """Тестовый контракт публичного API."""

    def greet(self) -> str: ...


class RussianGreeter:
    """Реализация тестового контракта."""

    def greet(self) -> str:
        """Возвращает приветствие."""
        return "привет"


def test_register_and_resolve() -> None:
    """resolve возвращает тот же экземпляр, что был зарегистрирован."""
    registry = ModuleRegistry()
    impl = RussianGreeter()
    registry.register_contract(GreeterProtocol, impl)
    assert registry.resolve(GreeterProtocol) is impl


def test_resolve_unregistered_raises() -> None:
    """resolve без регистрации бросает ContractNotRegisteredError (а не None)."""
    registry = ModuleRegistry()
    with pytest.raises(ContractNotRegisteredError):
        registry.resolve(GreeterProtocol)


def test_module_registry_global() -> None:
    """Глобальный module_registry регистрирует и резолвит контракты."""
    impl = RussianGreeter()
    module_registry.register_contract(GreeterProtocol, impl)
    assert module_registry.resolve(GreeterProtocol) is impl
