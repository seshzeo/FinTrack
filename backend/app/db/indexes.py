
from pymongo import ASCENDING, DESCENDING
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import OperationFailure


async def create_indexes(database: AsyncDatabase) -> None:
    """Создаёт индексы для коллекций FinTrack."""

    await database.users.create_index("email", unique=True, name="uq_users_email")
    await database.categories.create_index(
        [("user_id", ASCENDING), ("name_normalized", ASCENDING)],
        unique=True,
        partialFilterExpression={"user_id": {"$type": "objectId"}, "archived": False},
        name="uq_categories_active_user_name",
    )
    try:
        await database.categories.drop_index("uq_categories_name_normalized")
    except OperationFailure as exc:
        if exc.code not in (26, 27):  # NamespaceNotFound / IndexNotFound
            raise

    # Ключ стандартной категории должен быть уникальным.
    # Пользовательские категории могут иметь default_key=None.
    await database.categories.create_index(
        [("default_key", ASCENDING)],
        unique=True,
        partialFilterExpression={
            "default_key": {"$type": "string"},
        },
        name="uq_categories_default_key",
    )

    # Сортировка операций по дате и времени создания.
    await database.transactions.create_index(
        [
            ("user_id", ASCENDING),
            ("date", DESCENDING),
            ("created_at", DESCENDING),
            ("_id", DESCENDING),
        ],
        name="ix_transactions_owner_date",
    )

    # Фильтрация операций по типу и периоду.
    await database.transactions.create_index(
        [
            ("user_id", ASCENDING),
            ("type", ASCENDING),
            ("date", DESCENDING),
            ("created_at", DESCENDING),
            ("_id", DESCENDING),
        ],
        name="ix_transactions_owner_type_date",
    )

    # Фильтрация операций по категории и дате.
    await database.transactions.create_index(
        [
            ("user_id", ASCENDING),
            ("category_id", ASCENDING),
            ("date", DESCENDING),
            ("created_at", DESCENDING),
            ("_id", DESCENDING),
        ],
        name="ix_transactions_owner_category_date",
    )
