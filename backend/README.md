# FinTrack Backend

Backend часть приложения FinTrack. REST API построен на FastAPI, данные хранятся в MongoDB, доступ к базе выполняется асинхронно через PyMongo.

## Технологии

- Python 3.12
- FastAPI
- PyMongo с асинхронным API
- MongoDB
- Pydantic v2 и pydantic-settings
- Uvicorn
- pytest, pytest-asyncio и HTTPX для тестирования

## Требования

- Python 3.12
- Запущенный экземпляр MongoDB
- Git

## Установка

Команды ниже рассчитаны на PowerShell и запуск из корня репозитория.

Создайте виртуальное окружение:

```powershell
python -m venv .venv
```

Установите основные зависимости:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
```

Для запуска тестов установите дополнительные зависимости:

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
```

## Конфигурация

Создайте файл `.env` в каталоге `backend`, скопировав `.env.example`. Основные параметры:

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `APP_NAME` | Название приложения | `FinTrack` |
| `APP_ENV` | Окружение | `development` |
| `API_V1_PREFIX` | Префикс API | `/api/v1` |
| `MONGODB_URI` | Строка подключения MongoDB | `mongodb://127.0.0.1:27017` |
| `MONGODB_DATABASE` | Имя базы данных | `fintrack` |
| `CORS_ORIGINS` | Разрешённые источники CORS | `["http://localhost:5173"]` |

Пример значения `CORS_ORIGINS` в `.env`:

```dotenv
CORS_ORIGINS=["http://localhost:5173"]
```

Если frontend открыт с другого адреса или порта, добавьте его origin в список CORS.

В production задайте `APP_ENV=production` и независимый случайный `JWT_SECRET_KEY`
(`python -c "import secrets; print(secrets.token_urlsafe(64))"`). В development без секрета
токены сбрасываются после перезапуска. `REDIS_URL` нужен для общего лимита при нескольких
процессах/репликах; без него лимит действует на один процесс. Приложение не читает
`X-Forwarded-For` напрямую: включайте обработку на ASGI-сервере только для явно
доверенного прокси, который перезаписывает входные заголовки. Не используйте `*`.
Для Vercel отдельно задайте переменные backend-сервиса; не направляйте preview на
production-базу и не используйте там production JWT-секрет. Для Vercel управление
доверенными прокси и проверку IP-клиента нужно подтвердить в окружении развёртывания.

## Запуск

Из каталога `backend`:

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

По умолчанию API будет доступен по адресу http://127.0.0.1:8000.

Для доступа к API из локальной сети можно запустить сервер с привязкой ко всем сетевым интерфейсам:

```powershell
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 0.0.0.0
```

## API

Префикс API по умолчанию — `/api/v1`.

`POST /auth/register` и `POST /auth/login` принимают email и пароль, `POST /auth/refresh`
принимает `refresh_token` (все пути под `/api/v1`). Для работы с данными и `GET /auth/me`
передавайте `Authorization: Bearer <access_token>`. Форма входа хранит токены в
`sessionStorage`: они доступны JavaScript, поэтому защита от XSS остаётся важной.
Выход очищает сессию браузера, но не отзывает выданные JWT. Refresh-токены остаются
валидны до истечения срока или смены ключа: это не одноразовая ротация.

| Метод | Маршрут | Назначение |
|---|---|---|
| GET | `/api/v1/health` | Проверка доступности API и MongoDB |
| GET | `/api/v1/categories` | Получение списка категорий |
| POST | `/api/v1/categories` | Создание пользовательской категории |
| PUT | `/api/v1/categories/{category_id}` | Переименование категории |
| DELETE | `/api/v1/categories/{category_id}` | Удаление пользовательской категории |
| GET | `/api/v1/transactions` | Получение списка операций |
| POST | `/api/v1/transactions` | Создание операции |
| GET | `/api/v1/transactions/{transaction_id}` | Получение операции по ID |
| PUT | `/api/v1/transactions/{transaction_id}` | Обновление операции |
| DELETE | `/api/v1/transactions/{transaction_id}` | Удаление операции |
| GET | `/api/v1/statistics/summary` | Получение сводной статистики |

### Фильтры списка операций

Для `GET /api/v1/transactions` доступны параметры:

- `type` — тип операции: `income` или `expense`.
- `category_id` — идентификатор категории.
- `date_from`, `date_to` — границы периода.
- `search` — поиск по описанию.
- `limit` — размер страницы (от 1 до 100, по умолчанию 50).
- `offset` — смещение (по умолчанию 0).

Для `GET /api/v1/statistics/summary` доступны параметры `date_from` и `date_to`.

Полные схемы запросов и ответов доступны в Swagger UI: http://127.0.0.1:8000/docs.

## Тестирование

Тесты находятся в каталоге `tests`. Перед запуском убедитесь, что MongoDB запущена.

Из каталога `backend` выполните:

```powershell
..\.venv\Scripts\python.exe -m pytest
```

Тесты создают отдельную базу `fintrack_test_<uuid>` и удаляют её после прогона.
Для другого тестового сервера задайте `FINTRACK_TEST_MONGODB_URI`. Для теста с реальным
Redis задайте `FINTRACK_TEST_REDIS_URL`; без переменной он пропускается. Не направляйте
тесты на production-серверы.

## Переход с прежней схемы данных

Новая версия не запускает API, пока существуют операции или пользовательские
категории без владельца либо миграция незавершена. Чистая база миграции не требует.

1. Остановите старые и новые экземпляры API и любые записи в базу. Сделайте резервную
   копию MongoDB и проверьте, что она восстанавливается. Сначала отрепетируйте переход на копии.
2. Из каталога `backend` проверьте подключение и объём: `python -m scripts.migrate_ownership --database fintrack --dry-run`.
3. Подтвердите, что все legacy-записи действительно принадлежат одному человеку. Создайте
   владельца и задайте пароль интерактивно: `python -m scripts.migrate_ownership --database fintrack --create-owner owner@example.com`.
   Чтобы выбрать проверенный существующий аккаунт или продолжить прерванную миграцию,
   используйте `--owner-id <ObjectId>` вместо `--create-owner`.
4. Сверьте отчёт с исходными количествами и снова выполните dry run: остаток должен быть нулевым.
   Запустите новую версию и проверьте данные владельца и изоляцию второго аккаунта.

Запуск приложения обновляет индексы (в том числе удаляет глобальную уникальность имён
категорий). Не запускайте прежнюю версию поверх уже мигрированной БД: для отката
остановите новую версию и восстановите отдельную копию бэкапа, учитывая записи после cutover.

## Структура backend

```text
backend/
├── app/
│   ├── api/v1/       # HTTP-маршруты категорий, операций и статистики
│   ├── core/         # Конфигурация приложения
│   ├── db/           # Подключение к MongoDB, индексы и начальные данные
│   ├── modules/
│   │   ├── categories/   # Логика и схемы категорий
│   │   ├── statistics/   # Расчёт статистики
│   │   └── transactions/ # Логика и схемы операций
│   └── main.py       # Создание FastAPI-приложения и lifespan
├── tests/            # Автоматические тесты API
├── .env.example
├── pytest.ini
├── requirements.txt
└── requirements-dev.txt
```

При запуске приложения выполняется подключение к MongoDB, создание индексов и инициализация стандартных категорий. При завершении приложения соединение с базой закрывается.
