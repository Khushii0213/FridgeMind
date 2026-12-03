from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from threading import Barrier

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine, event, select
from sqlalchemy.orm import sessionmaker

from app import commerce, core, kitchen, vision
from app.core import DEMO_EMAIL, DEMO_PASSWORD, create_user
from app.database import Base, get_db
from app.models import CookingHistory, ExpiryRecord, InventoryProduct, InventoryTransaction, RestockRecommendation, User
from app.seed import get_demo_vendor, seed_catalog, seed_kitchen


@pytest.fixture()
def kitchen_client(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.sqlite3'}", connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def configure(connection, _record):
        connection.execute("PRAGMA foreign_keys=ON")

    Base.metadata.create_all(engine)
    sessions = sessionmaker(bind=engine, expire_on_commit=False)
    with sessions() as db:
        seed_catalog(db)
        demo = create_user(db, name="Maya Sharma", email=DEMO_EMAIL, password=DEMO_PASSWORD, household_name="Sharma Kitchen")
        seed_kitchen(db, demo)
        db.commit()
    app = FastAPI()
    app.include_router(core.router)
    app.include_router(kitchen.router)
    app.include_router(commerce.commerce_router)
    app.include_router(vision.vision_router)

    def isolated_db():
        with sessions() as db:
            yield db

    app.dependency_overrides[get_db] = isolated_db
    with TestClient(app) as client:
        yield client, sessions
    engine.dispose()


def demo_login(client):
    result = client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": DEMO_PASSWORD})
    assert result.status_code == 200
    assert "HttpOnly" in result.headers["set-cookie"]
    return result.json()


def test_authentication_session_and_household_settings(kitchen_client):
    client, _ = kitchen_client
    assert client.get("/api/inventory").status_code == 401
    assert client.post("/api/auth/login", json={"email": DEMO_EMAIL, "password": "incorrect"}).status_code == 401
    login = demo_login(client)
    assert client.get("/api/users/me").json()["email"] == DEMO_EMAIL
    preferences = {"diet": "vegan", "currency": "EUR", "notifications": False}
    changed = client.patch("/api/users/me", json={"name": "Maya", "household_name": "Home Kitchen", "preferences": preferences})
    assert changed.status_code == 200
    assert changed.json()["preferences"] | preferences == changed.json()["preferences"]
    household = client.get("/api/users/me/household").json()
    assert household["name"] == "Home Kitchen"
    assert household["members"][0]["name"] == "Maya"
    assert household["refrigerators"]
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/users/me").status_code == 401
    assert client.get("/api/users/me", headers={"Authorization": f"Bearer {login['token']}"}).status_code == 401


def test_household_inventory_isolation_and_registration(kitchen_client):
    client, _ = kitchen_client
    demo = demo_login(client)
    assert client.get("/api/inventory").json()
    source_id = client.get("/api/inventory").json()[0]["id"]
    payload = {"name": "Asha", "email": "asha@example.com", "password": "a private password"}
    registered = client.post("/api/auth/register", json=payload)
    assert registered.status_code == 201, registered.text
    assert registered.json()["user"]["household_id"] != demo["user"]["household_id"]
    assert client.get("/api/inventory").json() == []
    assert client.get(f"/api/inventory/{source_id}").status_code == 404
    assert client.patch(f"/api/inventory/{source_id}", json={"quantity": 0}).status_code == 404
    assert client.post("/api/auth/register", json=payload).status_code == 409
    assert client.post("/api/demo/reset").status_code == 403


def test_freshness_sources_and_alerts(kitchen_client):
    client, sessions = kitchen_client
    demo_login(client)
    today = date.today()
    unknown = client.post("/api/inventory", json={"name": "Jam", "category": "Other"})
    assert unknown.status_code == 201
    assert unknown.json()["status"] == "unknown"
    estimated = client.post("/api/inventory", json={
        "name": "Carrots", "category": "Vegetables", "purchase_date": (today - timedelta(days=13)).isoformat(),
    }).json()
    assert estimated["status"] == "expiring"
    assert estimated["date_source"] == "estimated"
    assert estimated["days_left"] == 1
    confirmed = client.patch(f"/api/inventory/{estimated['id']}", json={
        "expiry_date": (today + timedelta(days=2)).isoformat(), "date_source": "printed", "expiry_kind": "best_before",
    }).json()
    assert confirmed["date_source"] == "printed"
    assert confirmed["expiry_kind"] == "best_before"
    tracker = client.get("/api/freshness").json()
    assert tracker["counts"]["expired"] >= 1
    assert any(row["id"] == estimated["id"] for row in tracker["consume_first"])
    feed = client.get("/api/notifications").json()
    target = next(row for row in feed if "Carrots" in row["title"])
    assert client.post(f"/api/notifications/{target['id']}/read").json()["read"] is True
    assert len(client.get("/api/notifications").json()) == len(feed)
    with sessions() as db:
        records = list(db.scalars(select(ExpiryRecord).where(ExpiryRecord.product_id == estimated["id"])))
        assert [entry.source for entry in records] == ["estimated", "printed"]


def test_first_dashboard_and_notifications_requests_can_run_together(kitchen_client):
    client, sessions = kitchen_client
    demo_login(client)
    start = Barrier(2)

    def load(path):
        start.wait(timeout=3)
        return client.get(path)

    with ThreadPoolExecutor(max_workers=2) as pool:
        overview, notifications = pool.map(load, ("/api/dashboard", "/api/notifications"))
    assert overview.status_code == notifications.status_code == 200
    assert overview.json()["restock"]
    assert any(row["kind"] == "restock" for row in notifications.json())
    with sessions() as db:
        records = list(db.scalars(select(RestockRecommendation)))
        assert len({(row.household_id, row.name_key, row.unit) for row in records}) == len(records)


def test_stock_edits_consumption_waste_and_restock(kitchen_client):
    client, _ = kitchen_client
    demo_login(client)
    product = client.post("/api/inventory", json={"name": "Nectarine", "category": "Fruits", "quantity": 4}).json()
    item_id = product["id"]
    assert client.get(f"/api/inventory/{item_id}").json()["quantity"] == 4
    assert client.patch(f"/api/inventory/{item_id}", json={"quantity": 5}).json()["quantity"] == 5
    assert client.post(f"/api/inventory/{item_id}/consume", json={"quantity": 6}).status_code == 409
    assert client.post(f"/api/inventory/{item_id}/consume", json={"quantity": 3}).json()["quantity"] == 2
    assert client.post(f"/api/inventory/{item_id}/waste", json={"quantity": 1, "reason": "Bruised"}).json()["quantity"] == 1
    forecast = client.get("/api/restock").json()
    milk = next(row for row in forecast if row["name"] == "Whole milk")
    assert milk["estimated_daily_use"] > 0 and milk["depletion_date"]
    recommendation = next(row for row in forecast if row["product_id"] == item_id)
    assert client.patch(f"/api/restock/{recommendation['id']}", json={"quantity": 3}).json()["quantity"] == 3
    assert client.delete(f"/api/restock/{recommendation['id']}").status_code == 204
    assert recommendation["id"] not in {row["id"] for row in client.get("/api/restock").json()}
    manual = client.post("/api/restock", json={"name": "Olive oil", "quantity": 1, "unit": "L"})
    assert manual.status_code == 201
    assert manual.json()["current_quantity"] is None
    wasted = client.get("/api/consumption?kind=waste").json()
    assert any(row["name"] == "Nectarine" and row["reason"] == "Bruised" for row in wasted)
    assert client.delete(f"/api/inventory/{item_id}").status_code == 204
    assert client.get(f"/api/inventory/{item_id}").status_code == 404


def test_recipe_matching_rescue_and_idempotent_cooking(kitchen_client):
    client, sessions = kitchen_client
    demo_login(client)
    recipe = client.get("/api/recipes?q=chickpea&rescue=true").json()[0]
    assert recipe["match_percent"] == 100 and recipe["rescued"] and not recipe["missing"]
    assert client.post(f"/api/recipes/{recipe['id']}/cook", json={"confirm": False}).status_code == 422
    initial = {item["id"]: item for item in client.get("/api/inventory").json()}
    body = {"confirm": True, "request_id": "example-meal-request"}
    cooked = client.post(f"/api/recipes/{recipe['id']}/cook", json=body)
    assert cooked.status_code == 200
    assert cooked.json()["deducted"]
    assert client.post(f"/api/recipes/{recipe['id']}/cook", json=body).json() == cooked.json()
    stock = {item["id"]: item for item in client.get("/api/inventory").json()}
    for entry in cooked.json()["deducted"]:
        assert stock[entry["id"]]["quantity"] == pytest.approx(initial[entry["id"]]["quantity"] - entry["quantity"])
    with sessions() as db:
        assert len(list(db.scalars(select(CookingHistory).where(CookingHistory.request_id == body["request_id"])))) == 1
        consumed = list(db.scalars(select(InventoryTransaction).where(InventoryTransaction.reason == f"Cooked {recipe['name']}")))
        assert len(consumed) == len(cooked.json()["deducted"])
        assert db.get(InventoryProduct, cooked.json()["deducted"][0]["id"]) is not None


def test_analytics_date_and_product_filters(kitchen_client):
    client, _ = kitchen_client
    demo_login(client)
    stats = client.get("/api/analytics").json()
    assert stats["restocking"] and stats["consumption"] and stats["waste"]
    assert stats["totals"]["waste"] >= 1
    filtered = client.get("/api/analytics?product=Yogurt").json()
    assert all(row["name"].startswith("Yogurt") for row in filtered["consumption"])
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    assert client.get(f"/api/analytics?start={tomorrow}").json()["consumption"] == []
    assert client.get(f"/api/analytics?start={tomorrow}&end={date.today()}").status_code == 422



def test_demo_reset_preserves_other_households_and_replaces_private_media(kitchen_client, tmp_path, monkeypatch):
    client, sessions = kitchen_client
    monkeypatch.setattr(vision, "MEDIA", tmp_path / "media")
    demo_photo = Path(vision.__file__).parent / "static" / "demo-fridge.jpg"
    with Image.open(demo_photo) as image:
        image.thumbnail((360, 360))
        destination = tmp_path / "demo.jpg"
        image.save(destination)
    monkeypatch.setenv("FRIDGE_DEMO_IMAGE", str(destination))
    with sessions() as db:
        demo = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        commerce.seed_commerce(db, get_demo_vendor(db).id, demo.household_id)
        vision.seed_vision(db, demo.household_id)
        db.commit()

    demo_login(client)
    dashboard = client.get("/api/dashboard").json()
    latest = dashboard["recent_scan"]
    assert latest["image_url"] and client.get(latest["image_url"]).status_code == 200
    old_assets = set((vision.MEDIA / "scans").iterdir())
    assert old_assets

    registered = client.post("/api/auth/register", json={
        "name": "Private Kitchen", "email": "private@example.com", "password": "a private test credential",
    })
    assert registered.status_code == 201
    assert client.get(latest["image_url"]).status_code == 404
    item = client.post("/api/inventory", json={"name": "My dates", "quantity": 9})
    assert item.status_code == 201

    demo_login(client)
    client.post("/api/inventory", json={"name": "Demo test ingredient", "quantity": 4})
    reset = client.post("/api/demo/reset")
    assert reset.status_code == 200, reset.text
    assert client.get(latest["image_url"]).status_code == 404
    assert all(not path.exists() for path in old_assets)
    assert client.get("/api/dashboard").json()["recent_scan"]["id"] != latest["id"]
    assert not any(row["name"] == "Demo test ingredient" for row in client.get("/api/inventory").json())

    client.post("/api/auth/login", json={"email": "private@example.com", "password": "a private test credential"})
    assert client.get(f"/api/inventory/{item.json()['id']}").json()["quantity"] == 9
