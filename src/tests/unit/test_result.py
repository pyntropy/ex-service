"""Unit-тесты Result-паттерна (D-5): Ok/Err, доступ к полям, ошибки доступа."""

import pytest
from app.core.result import Err, MissingValueError, Ok, Result


def test_ok_holds_value() -> None:
    """Ok: is_ok=True, value доступен, error — нет."""
    result: Result[int, str] = Ok(42)
    assert result.is_ok is True
    assert result.is_err is False
    assert result.value == 42


def test_err_holds_error() -> None:
    """Err: is_err=True, error доступен, value — нет."""
    result: Result[int, str] = Err("boom")
    assert result.is_err is True
    assert result.is_ok is False
    assert result.error == "boom"


def test_error_access_on_ok_raises() -> None:
    """Доступ к error у Ok бросает MissingValueError."""
    result: Result[int, str] = Ok(42)
    with pytest.raises(MissingValueError):
        _ = result.error


def test_value_access_on_err_raises() -> None:
    """Доступ к value у Err бросает MissingValueError."""
    result: Result[int, str] = Err("boom")
    with pytest.raises(MissingValueError):
        _ = result.value
