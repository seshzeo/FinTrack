
from datetime import datetime, timezone


async def _cat(client, name):
    r = await client.post("/api/v1/categories", json={"name": name})
    assert r.status_code in (200, 201), r.text
    return r.json().get("id") or r.json().get("_id")


async def _tx(client, cat_id, amount, type_):
    result = await client.post("/api/v1/transactions", json={
        "amount": amount,
        "type": type_,
        "category_id": cat_id,
        "description": "t",
        "date": datetime.now(timezone.utc).isoformat(),
    })
    assert result.status_code == 201, result.text


async def test_stats_empty(client):
    r = await client.get("/api/v1/statistics/summary")
    assert r.status_code == 200
    assert isinstance(r.json(), dict)


async def test_stats_with_data(client):
    inc = await _cat(client, "Salary")
    exp = await _cat(client, "Food")
    await _tx(client, inc, 1000, "income")
    await _tx(client, exp, 300, "expense")
    r = await client.get("/api/v1/statistics/summary")
    assert r.status_code == 200
    assert r.json() == {
        "date_from": None, "date_to": None, "total_income": "1000.00",
        "total_expense": "300.00", "balance": "700.00", "operations_count": 2,
        "categories": [
            {"category_id": exp, "category_name": "Food", "income": "0.00", "expense": "300.00", "balance": "-300.00"},
            {"category_id": inc, "category_name": "Salary", "income": "1000.00", "expense": "0.00", "balance": "1000.00"},
        ],
    }
