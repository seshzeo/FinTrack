import argparse
import asyncio
from datetime import datetime, timezone
from getpass import getpass

from bson import ObjectId
from pydantic import ValidationError
from pymongo import AsyncMongoClient, ReturnDocument
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import DuplicateKeyError

from app.core.auth import hash_password
from app.core.config import get_settings
from app.db.ownership import MIGRATION_ID, UNOWNED_CATEGORIES, UNOWNED_TRANSACTIONS
from app.modules.auth.schemas import UserCreate


async def migrate(database: AsyncDatabase, owner_id: ObjectId) -> tuple[int, int]:
    if await database.users.find_one({"_id": owner_id}, {"_id": 1}) is None:
        raise ValueError("Указанный владелец не существует")
    state = await database.migrations.find_one_and_update(
        {"_id": MIGRATION_ID},
        {"$setOnInsert": {"owner_id": owner_id, "complete": False}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )
    if state["owner_id"] != owner_id:
        raise ValueError("Миграция уже привязана к другому владельцу")
    if state["complete"]:
        if (await database.categories.find_one(UNOWNED_CATEGORIES)
                or await database.transactions.find_one(UNOWNED_TRANSACTIONS)):
            raise ValueError("После завершения миграции появились новые данные без владельца")
        return 0, 0

    categories = await database.categories.update_many(
        UNOWNED_CATEGORIES, {"$set": {"user_id": owner_id, "archived": False}}
    )
    transactions = await database.transactions.update_many(
        UNOWNED_TRANSACTIONS, {"$set": {"user_id": owner_id}}
    )
    if (await database.categories.find_one(UNOWNED_CATEGORIES, {"_id": 1}) is not None
            or await database.transactions.find_one(UNOWNED_TRANSACTIONS, {"_id": 1}) is not None):
        raise ValueError("Не все записи перенесены; остановите запись в БД и повторите миграцию")
    await database.migrations.update_one(
        {"_id": MIGRATION_ID, "owner_id": owner_id},
        {"$set": {"complete": True, "completed_at": datetime.now(timezone.utc)}},
    )
    return categories.modified_count, transactions.modified_count


async def main(args: argparse.Namespace) -> None:
    settings = get_settings()
    if settings.mongodb_database != args.database:
        raise ValueError("--database должен совпадать с MONGODB_DATABASE")
    async with AsyncMongoClient(settings.mongodb_uri, serverSelectionTimeoutMS=3000) as client:
        database = client[args.database]
        print(f"Данные без владельца: категорий={await database.categories.count_documents(UNOWNED_CATEGORIES)}, "
              f"операций={await database.transactions.count_documents(UNOWNED_TRANSACTIONS)}")
        if args.dry_run:
            return
        if args.create_owner:
            if await database.migrations.find_one({"_id": MIGRATION_ID}):
                raise ValueError("Владелец уже выбран; для повторного запуска укажите --owner-id")
            password = getpass("Пароль нового владельца: ")
            if getpass("Повторите пароль: ") != password:
                raise ValueError("Пароли не совпадают")
            try:
                payload = UserCreate(email=args.create_owner, password=password)
            except ValidationError as exc:
                raise ValueError("Email или пароль не соответствуют требованиям") from exc
            email = payload.email.lower()
            await database.users.create_index("email", unique=True, name="uq_users_email")
            try:
                created = await database.users.insert_one({
                    "email": email,
                    "hashed_password": await asyncio.to_thread(hash_password, password),
                    "created_at": datetime.now(timezone.utc),
                })
            except DuplicateKeyError as exc:
                raise ValueError("Аккаунт уже существует; проверьте владельца и укажите --owner-id") from exc
            owner_id = created.inserted_id
            print(f"Создан владелец с ID {owner_id}", flush=True)
        else:
            if not args.owner_id or not ObjectId.is_valid(args.owner_id):
                raise ValueError("Укажите корректный --owner-id или --create-owner")
            owner_id = ObjectId(args.owner_id)
        categories, transactions = await migrate(database, owner_id)
        print(f"Миграция завершена: перенесено категорий={categories}, операций={transactions}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Офлайн-миграция данных FinTrack к схеме с владельцем")
    parser.add_argument("--database", required=True, help="Подтверждение имени базы")
    parser.add_argument("--dry-run", action="store_true", help="Только подсчитать данные")
    owner = parser.add_mutually_exclusive_group()
    owner.add_argument("--owner-id")
    owner.add_argument("--create-owner", metavar="EMAIL")
    try:
        asyncio.run(main(parser.parse_args()))
    except ValueError as exc:
        parser.exit(1, f"{exc}\n")
