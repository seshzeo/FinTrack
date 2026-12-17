from bson import ObjectId


async def test_authentication_and_cors(bare_client, make_user):
    assert (await bare_client.get("/api/v1/transactions")).status_code == 401
    email, tokens, headers = await make_user()
    assert (await bare_client.get("/api/v1/auth/me", headers=headers)).json()["email"] == email
    for key, expected in (("access_token", 401), ("refresh_token", 200)):
        result = await bare_client.post("/api/v1/auth/refresh", json={"refresh_token": tokens[key]})
        assert result.status_code == expected
    wrong = await bare_client.post("/api/v1/auth/login", json={"email": email, "password": "WrongPass123"})
    assert wrong.status_code == 401
    weak = await bare_client.post("/api/v1/auth/register", json={"email": email, "password": "private"})
    assert weak.status_code == 422 and '"input"' not in weak.text
    for origin, expected in (("http://localhost:5173", 200), ("https://unlisted.example.com", 400)):
        preflight = await bare_client.options("/api/v1/transactions", headers={
            "Origin": origin, "Access-Control-Request-Method": "GET",
            "Access-Control-Request-Headers": "authorization",
        })
        assert preflight.status_code == expected
    success = await bare_client.get("/api/v1/auth/me", headers={**headers, "X-Request-ID": "test.id"})
    assert success.headers["X-Request-ID"] == "test.id"
    assert success.headers["X-Content-Type-Options"] == "nosniff"


async def test_tenant_isolation(bare_client, make_user, database):
    _, _, headers_a = await make_user()
    _, _, headers_b = await make_user()
    legacy = await database.categories.insert_one({"is_default": False, "name": "Legacy"})
    try:
        response = await bare_client.get("/api/v1/categories", headers=headers_b)
        assert all(c["id"] != str(legacy.inserted_id) for c in response.json())
        default = response.json()[0]["id"]
        assert (await bare_client.delete(f"/api/v1/categories/{default}", headers=headers_b)).status_code == 403
        response = await bare_client.post("/api/v1/categories", json={"name": "Private"}, headers=headers_a)
        assert response.status_code == 201
        category = response.json()["id"]
        same_name = await bare_client.post("/api/v1/categories", json={"name": "Private"}, headers=headers_b)
        assert same_name.status_code == 201
        assert same_name.json()["id"] != category
        attempted_rename = await bare_client.put(f"/api/v1/categories/{category}", json={"name": "Renamed"}, headers=headers_b)
        assert attempted_rename.status_code == 404
        payload = {"type": "expense", "category_id": category, "amount": "3.00", "date": "2025-01-01T00:00:00Z"}
        for secret_id in (category, str(legacy.inserted_id)):
            invalid = await bare_client.post("/api/v1/transactions", json={**payload, "category_id": secret_id}, headers=headers_b)
            assert invalid.status_code == 404
        tx = await bare_client.post("/api/v1/transactions", json=payload, headers=headers_a)
        assert tx.status_code == 201
        path = f"/api/v1/transactions/{tx.json()['id']}"
        assert (await bare_client.get(path, headers=headers_b)).status_code == 404
        assert (await bare_client.put(path, json=payload, headers=headers_b)).status_code == 404
        assert (await bare_client.delete(path, headers=headers_b)).status_code == 404
        summary = await bare_client.get("/api/v1/statistics/summary", headers=headers_b)
        assert summary.json()["operations_count"] == 0
    finally:
        await database.categories.delete_one({"_id": legacy.inserted_id})


async def test_ownership_migration(database):
    from uuid import uuid4

    import pytest

    from app.db.ownership import require_ownership_ready
    from scripts.migrate_ownership import migrate

    isolated = database.client[f"fintrack_test_migration_{uuid4().hex}"]
    try:
        owner, other = ObjectId(), ObjectId()
        await isolated.users.insert_many([{"_id": owner}, {"_id": other}])
        await isolated.categories.insert_many([
            {"is_default": False}, {"is_default": False, "user_id": None}, {"is_default": True},
        ])
        await isolated.transactions.insert_many([{}, {"user_id": None}, {"user_id": other}])
        with pytest.raises(RuntimeError):
            await require_ownership_ready(isolated)
        assert await migrate(isolated, owner) == (2, 2)
        assert await migrate(isolated, owner) == (0, 0)
        with pytest.raises(ValueError):
            await migrate(isolated, other)
        await require_ownership_ready(isolated)
        assert await isolated.transactions.count_documents({"user_id": owner}) == 2
        assert await isolated.transactions.count_documents({"user_id": other}) == 1
    finally:
        await isolated.client.drop_database(isolated.name)
