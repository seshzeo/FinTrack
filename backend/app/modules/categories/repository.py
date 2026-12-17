
from datetime import datetime, timezone

from bson import ObjectId
from pymongo import ASCENDING, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.modules.categories.visibility import visible_categories


async def get_all_categories(database: AsyncDatabase, user_id: ObjectId) -> list[dict]:
    """Возвращает все категории, сначала стандартные."""
    cursor = database.categories.find(visible_categories(user_id, active_only=True)).sort(
        [
            ("is_default", -1),
            ("name_normalized", ASCENDING),
        ]
    )

    return await cursor.to_list(length=None)


async def create_category(
    database: AsyncDatabase,
    user_id: ObjectId,
    name: str,
) -> dict:
    """Создаёт пользовательскую категорию."""
    now = datetime.now(timezone.utc)
    if await database.categories.find_one({"name_normalized": name.casefold(), **visible_categories(user_id, active_only=True)}):
        raise ValueError("Категория с таким названием уже существует")

    category = {
        "name": name,
        "user_id": user_id,
        "archived": False,
        "name_normalized": name.casefold(),
        "is_default": False,
        "default_key": None,
        "created_at": now,
        "updated_at": now,
    }

    try:
        result = await database.categories.insert_one(category)
    except DuplicateKeyError as error:
        raise ValueError(
            "Категория с таким названием уже существует"
        ) from error

    created_category = await database.categories.find_one(
        {"_id": result.inserted_id}
    )

    if created_category is None:
        raise RuntimeError(
            "Не удалось получить созданную категорию"
        )

    return created_category


async def get_category_by_id(
    database: AsyncDatabase,
    user_id: ObjectId,
    category_id: str,
) -> dict | None:
    """Находит категорию по её MongoDB ID."""
    if not ObjectId.is_valid(category_id):
        return None

    return await database.categories.find_one(
        {"_id": ObjectId(category_id), **visible_categories(user_id, active_only=True)}
    )


async def update_category(
    database: AsyncDatabase,
    user_id: ObjectId,
    category_id: str,
    name: str,
) -> dict | None:
    """Изменяет название существующей категории."""
    if not ObjectId.is_valid(category_id):
        return None

    now = datetime.now(timezone.utc)
    if await database.categories.find_one({
        "_id": {"$ne": ObjectId(category_id)}, "name_normalized": name.casefold(),
        **visible_categories(user_id, active_only=True),
    }):
        raise ValueError("Категория с таким названием уже существует")

    try:
        return await database.categories.find_one_and_update(
            {"_id": ObjectId(category_id), "user_id": user_id, "is_default": False, "archived": False},
            {
                "$set": {
                    "name": name,
                    "name_normalized": name.casefold(),
                    "updated_at": now,
                }
            },
            return_document=ReturnDocument.AFTER,
        )
    except DuplicateKeyError as error:
        raise ValueError(
            "Категория с таким названием уже существует"
        ) from error


async def delete_category(
    database: AsyncDatabase,
    user_id: ObjectId,
    category_id: str,
) -> bool:
    """Удаляет пользовательскую категорию по ID."""
    if not ObjectId.is_valid(category_id):
        return False

    # Архив сохраняет ссылку, даже если параллельная запись уже прошла проверку.
    result = await database.categories.update_one(
        {
            "_id": ObjectId(category_id),
            "user_id": user_id,
            "is_default": False,
            "archived": False,
        },
        {"$set": {"archived": True, "updated_at": datetime.now(timezone.utc)}},
    )

    return result.modified_count == 1
