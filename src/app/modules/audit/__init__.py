"""Модуль audit:审计ирование и журнал вердиктов защиты (architecture.md §12).

Содержит:
- models.py — ORM-модели (SecurityEvent);
- repository.py — репозиторий (private, только INSERT — append-only).

См. openspec/changes/add-security-events-table/.
"""
