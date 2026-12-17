"""Модуль pre_auth: единый механизм anonymous-сессий (регистрация + вход).

Модуль-механизм (не бизнес-домен): ephemeral-состояние в Valkey по TTL,
state-машины registration/login, шифрование ПДн (Fernet). Потребители —
модули registration и authz через PreAuthPublicApiProtocol.
"""
