# ex-service/
├── AGENTS.md                       # Главный документ агента
├── docker-compose.yml              # Локальная инфраструктура (Postgres, Keycloak, Valkey)
├── opencode.json                   # Конфиг OpenCode (инструкции агента)
├── instructions/                   # Корневые спеки (источник истины по поведению)
│   ├── architecture.md             # Архитектурный регламент (слои, UoW, модули)
│   ├── project-description.md      # Описание проекта: домен, сущности, scope
│   └── documentation-map.md        # Карта документации
├── .planning/                      # Артефакты GSD (codebase map, planning)
└── src/                            # Корень Python-проекта (uv)
    ├── .env.example                # Пример переменных окружения
    ├── pyproject.toml              # Зависимости, линтер, тесты
    ├── uv.lock                     # Lock-файл uv
    ├── app/                        # Импортируемый пакет приложения
    │   ├── main.py                 # Точка входа FastAPI, discover_modules()
    │   ├── core/                   # Ядро фреймворка (config, database, UoW, etc.)
    │   │   ├── config.py           # Настройки через pydantic-settings
    │   │   ├── database.py         # AsyncSession, connection pool
    │   │   ├── uow.py              # Unit of Work (ACID + события)
    │   │   ├── event_bus.py        # Публикация событий после commit
    │   │   ├── ports.py            # Общие порты (FileStoragePort, etc.)
    │   │   ├── logger.py           # structlog + маскирование ПДн
    │   │   ├── security.py         # JWT, Depends(get_current_user)
    │   │   ├── exceptions.py       # RFC 7807 для HTTP-слоя
    │   │   ├── result.py           # Result[T, DomainError] + хелперы
    │   │   └── registry.py         # ModuleRegistry (register_contract/resolve)
    │   ├── infrastructure/         # Адаптеры (реализация портов)
    │   │   ├── storage/            # S3/MinIO, local
    │   │   ├── brokers/            # Kafka, memory
    │   │   ├── crypto/             # КриптоПро, mock
    │   │   └── abs_bank/           # АБС (боевой + mock)
    │   ├── shared/                 # Единственная точка пересечения модулей
    │   │   ├── events.py           # Контракты событий
    │   │   └── dto.py              # Контракты синхронных вызовов
    │   └── modules/                # Изолированные bounded contexts
    │       ├── identity/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py   # private
    │       │   ├── public_api.py   # + *PublicApiProtocol
    │       │   ├── event_handlers.py  # private
    │       │   ├── use_cases/      # 1 файл = 1 действие
    │       │   │   └── verify_authority.py
    │       │   └── README.md
    │       ├── kyc/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── validator.py    # JSON Schema engine
    │       │   ├── public_api.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/{save_draft.py, submit_kyc.py}
    │       │   └── README.md
    │       ├── documents/
    │       │   ├── router.py
    │       │   ├── consumers.py    # входящие статусы из АБС
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── ports.py        # SignatureVerifierPort
    │       │   ├── public_api.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/{upload_document.py, sign_document.py}
    │       │   ├── queries/list_documents.py  # CQRS-lite (read-only)
    │       │   └── README.md
    │       ├── communications/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── event_handlers.py
    │       │   ├── use_cases/send_message.py
    │       │   └── README.md
    │       ├── tasks/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── event_handlers.py
    │       │   ├── queries/get_calendar_events.py
    │       │   └── README.md
    │       ├── accounts/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── ports.py        # AbsAccountPort
    │       │   ├── public_api.py
    │       │   ├── use_cases/create_payment_order.py
    │       │   └── README.md
    │       ├── credits/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── public_api.py
    │       │   ├── use_cases/request_covenant_docs.py
    │       │   └── README.md
    │       ├── trade_finance/
    │       │   ├── router.py
    │       │   ├── schemas.py
    │       │   ├── models.py
    │       │   ├── repository.py
    │       │   ├── public_api.py
    │       │   ├── use_cases/apply_for_guarantee.py
    │       │   └── README.md
    │       └── audit/
    │           ├── router.py
    │           ├── models.py       # audit_logs (append-only)
    │           ├── repository.py
    │           ├── event_handlers.py  # слушает все критичные события
    │           └── README.md
    ├── alembic/                    # Миграции PostgreSQL
    │   ├── env.py
    │   ├── versions/
    │   └── alembic.ini
    └── tests/                      # Тесты
        ├── unit/                   # UseCase + FakeUoW + FakePublicApi
        ├── integration/            # API через httpx + тестовая БД
        └── test_architecture.py    # import-linter как тест