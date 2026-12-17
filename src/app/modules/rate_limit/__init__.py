"""Модуль rate_limit: счётчики rate-limit в Valkey.

Счётчики `rl:{operation}:{identifier}` (INCR + TTL = окно сброса),
пороги по операциям, блокировки `block:ip`/`block:acct` (string + TTL).
Fail-closed: Valkey недоступен → ProviderUnavailable → 503.

Вся бизнес-логика (пороги, окна, блокировки) инкапсулирована в Use Cases;
модуль — порт + use cases + public API.
"""
