"""Адаптеры infrastructure/otp: хранилище OTP (Valkey) и SMS-шлюз.

ValkeyOtpAdapter (боевой) и MockOtpAdapter (тесты) реализуют OtpPort;
MockSmsAdapter — SmsPort (лог в Loki, без реальной отправки, Q16).
Выбор адаптера — в composition root (main.py): модуль не импортирует
infrastructure напрямую (правило 7).
"""
