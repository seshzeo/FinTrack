from bson import ObjectId


def visible_categories(user_id: ObjectId, *, active_only: bool = False) -> dict:
    query = {"$or": [
        {"is_default": True, "user_id": {"$type": "null"}},
        {"is_default": False, "user_id": user_id},
    ]}
    if active_only:
        query["archived"] = False
    return query
