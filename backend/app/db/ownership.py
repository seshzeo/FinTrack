from pymongo.asynchronous.database import AsyncDatabase

MIGRATION_ID = "ownership-v1"
UNOWNED_CATEGORIES = {"is_default": False, "user_id": None}
UNOWNED_TRANSACTIONS = {"user_id": None}


async def require_ownership_ready(database: AsyncDatabase) -> None:
    running = await database.migrations.find_one({"_id": MIGRATION_ID, "complete": False})
    if (
        running is not None
        or await database.categories.find_one(UNOWNED_CATEGORIES, {"_id": 1}) is not None
        or await database.transactions.find_one(UNOWNED_TRANSACTIONS, {"_id": 1}) is not None
    ):
        raise RuntimeError("Обнаружены данные без владельца: выполните миграцию ownership-v1 до запуска API")
