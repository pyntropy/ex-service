ex-bank/
├── AGENTS.md                       # Главный архитектурный регламент (см. ниже)
├── .importlinter                   # [NEW] Контракты границ модулей
├── .planning/                      # Артефакты GSD (PROJECT.md, ROADMAP.md, STATE.md, фазы)
├── alembic/                        # Миграции PostgreSQL
├── tests/
│   ├── unit/                       # UseCases с FakeUoW + FakePublicApi [NEW: FakePublicApi]
│   ├── integration/                # API и репозитории на тестовой БД
│   └── test_architecture.py        # [NEW] import-linter как тест
├── pyproject.toml                  # + import-linter, result [NEW]
├── docker-compose.yml              # PostgreSQL, MinIO (S3), Redis, Kafka
└── src/
    ├── main.py                     # Сборка FastAPI, discover_modules() [NEW], DI
    │
    ├── core/                       # ЯДРО (механизмы фреймворка и базовые паттерны)
    │   ├── config.py
    │   ├── database.py
    │   ├── middleware.py
    │   ├── uow.py                  # UoW: ACID + накопление доменных событий
    │   ├── event_bus.py            # Публикация строго после uow.commit()
    │   ├── ports.py                # Общие порты (FileStoragePort, MessageBrokerPort)
    │   ├── logger.py               # structlog + маскирование ПДн
    │   ├── security.py             # JWT, Depends(get_current_user)
    │   ├── exceptions.py           # RFC 7807 для HTTP-слоя
    │   ├── result.py               # [NEW] Result[T, DomainError] + хелперы
    │   └── registry.py             # [NEW] ModuleRegistry (register_contract/resolve)
    │
    ├── infrastructure/             # АДАПТЕРЫ (реализация портов)
    │   ├── storage/{s3_adapter.py, local_adapter.py}
    │   ├── brokers/{kafka_adapter.py, memory_adapter.py}
    │   ├── crypto/{cryptopro_adapter.py, mock_adapter.py}
    │   └── abs_bank/mock_abs_adapter.py
    │
    ├── shared/                     # ЕДИНСТВЕННАЯ ТОЧКА ПЕРЕСЕЧЕНИЯ МОДУЛЕЙ
    │   ├── events.py               # Контракты событий (DocumentSignedEvent, ...)
    │   └── dto.py                  # Контракты синхронных вызовов через Public API
    │
    └── modules/                    # ИЗОЛИРОВАННЫЕ BOUNDED CONTEXTS
        │
        ├── identity/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── event_handlers.py   # private
        │   ├── use_cases/          # 1 файл = 1 действие
        │   │   └── verify_authority.py
        │   └── README.md           # [NEW] что публикует / от чего зависит
        │
        ├── kyc/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── validator.py        # JSON Schema engine
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── event_handlers.py   # private
        │   ├── use_cases/{save_draft.py, submit_kyc.py}
        │   └── README.md
        │
        ├── documents/
        │   ├── router.py
        │   ├── consumers.py        # входящие статусы из АБС
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── ports.py            # SignatureVerifierPort (специфичный)
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── event_handlers.py   # private
        │   ├── use_cases/{upload_document.py, sign_document.py}
        │   ├── queries/list_documents.py   # CQRS-lite (read-only)
        │   └── README.md
        │
        ├── communications/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── event_handlers.py   # private
        │   ├── use_cases/send_message.py
        │   └── README.md
        │
        ├── tasks/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── event_handlers.py   # private
        │   ├── queries/get_calendar_events.py
        │   └── README.md
        │
        ├── accounts/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── ports.py            # AbsAccountPort
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── use_cases/create_payment_order.py
        │   └── README.md
        │
        ├── credits/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── use_cases/request_covenant_docs.py
        │   └── README.md
        │
        ├── trade_finance/
        │   ├── router.py
        │   ├── schemas.py
        │   ├── models.py
        │   ├── repository.py       # private
        │   ├── public_api.py       # + *PublicApiProtocol [NEW]
        │   ├── use_cases/apply_for_guarantee.py
        │   └── README.md
        │
        └── audit/
            ├── router.py
            ├── models.py           # audit_logs (append-only)
            ├── repository.py       # private
            ├── event_handlers.py   # слушает все критичные события
            └── README.md