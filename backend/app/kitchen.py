import math
import re
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, time, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel, Field, StringConstraints
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .core import CurrentUser, Db, require_household
from .models import (
    CookingHistory, ConsumptionRecord, ExpiryRecord, FreshnessAlert, Household, InventoryProduct,
    InventoryTransaction, Notification, ProductCategory, Recipe, RecipeIngredient, Refrigerator,
    RestockRecommendation, ShelfLocation, WasteRecord, utc_now,
)


router = APIRouter(prefix="/api", tags=["Kitchen"])
HouseholdId = Annotated[int, Depends(require_household)]
Text120 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text80 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Text40 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
Text24 = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=24)]
Stock = Annotated[float, Field(ge=0, le=1_000_000, allow_inf_nan=False)]
PositiveStock = Annotated[float, Field(gt=0, le=1_000_000, allow_inf_nan=False)]
DateSource = Literal["printed", "user", "estimated", "unknown"]
ExpiryKind = Literal["expiry", "best_before"]
Freshness = Literal["fresh", "use_soon", "expiring", "expired", "unknown"]
STATUS_LABELS = {"fresh": "Fresh", "use_soon": "Use soon", "expiring": "Expiring", "expired": "Expired", "unknown": "Unknown"}
ATTENTION = {"use_soon", "expiring", "expired"}
USE_FIRST = {"use_soon", "expiring"}
SHELF_REFERENCES = {
    "apple": 21, "banana": 5, "orange": 14, "carrot": 14, "cucumber": 7, "tomato": 5,
    "spinach": 5, "broccoli": 5, "lemon": 21, "bread": 5, "chickpea": 4,
}
CATEGORY_REFERENCES = {
    "Fruits": 7, "Vegetables": 5, "Dairy": None, "Bakery": 5, "Beverages": None,
    "Grains and pulses": None, "Packaged food": None, "Household essentials": None,
    "Eggs": None, "Protein": None, "Other": None,
}
ALIASES = {
    "cherry tomato": "tomato", "roma tomato": "tomato", "baby spinach": "spinach",
    "greek yogurt": "yogurt", "plain yogurt": "yogurt", "curd": "yogurt",
    "chickpeas cooked": "chickpea", "garbanzo bean": "chickpea", "red onion": "onion",
    "whole milk": "milk", "cow milk": "milk", "bell pepper": "capsicum",
}
UNIT_CONVERSION = {
    "pcs": ("count", 1), "pc": ("count", 1), "piece": ("count", 1), "pieces": ("count", 1),
    "item": ("count", 1), "items": ("count", 1), "each": ("count", 1), "unit": ("count", 1),
    "g": ("mass", 1), "kg": ("mass", 1000), "oz": ("mass", 28.349523125), "lb": ("mass", 453.59237),
    "ml": ("volume", 1), "l": ("volume", 1000), "tsp": ("volume", 4.92892), "tbsp": ("volume", 14.7868),
}


class ProductPatch(BaseModel):
    name: Text120 | None = None
    category: Text40 | None = None
    quantity: Stock | None = None
    unit: Text24 | None = None
    confidence: float | None = Field(default=None, ge=0, le=1)
    location: Text80 | None = None
    purchase_date: date | None = None
    expiry_date: date | None = None
    opening_date: date | None = None
    date_source: DateSource | None = None
    expiry_kind: ExpiryKind | None = None
    shelf_life_days: int | None = Field(default=None, ge=1, le=3650)
    storage: Text40 | None = None
    notes: str | None = Field(default=None, max_length=2500)


class ProductCreate(ProductPatch):
    name: Text120
    category: Text40 = "Other"
    quantity: Stock = 1
    unit: Text24 = "pcs"
    location: Text80 = "Middle shelf"
    date_source: DateSource = "unknown"
    expiry_kind: ExpiryKind = "expiry"
    storage: Text40 = "refrigerated"
    notes: str = Field(default="", max_length=2500)


class UsageBody(BaseModel):
    quantity: PositiveStock
    reason: str = Field(default="", max_length=240)


class RestockBody(BaseModel):
    name: Text120
    quantity: PositiveStock
    unit: Text24 = "pcs"


class RestockUpdate(BaseModel):
    quantity: PositiveStock


class CookBody(BaseModel):
    confirm: bool
    request_id: str | None = Field(default=None, min_length=8, max_length=100)


def name_key(name: str) -> str:
    key = " ".join(re.findall(r"[\w]+", name.casefold()))
    if key.endswith("ies") and len(key) > 4:
        key = key[:-3] + "y"
    elif key.endswith("oes"):
        key = key[:-2]
    elif key.endswith("s") and not key.endswith(("ss", "us")) and len(key) > 3:
        key = key[:-1]
    return ALIASES.get(key, key)


def reference_days(product: InventoryProduct):
    if product.shelf_life_days:
        return product.shelf_life_days
    if product.storage.casefold() != "refrigerated":
        return None
    return SHELF_REFERENCES.get(name_key(product.name), CATEGORY_REFERENCES.get(product.category))


def effective_expiry(product: InventoryProduct):
    if product.expiry_date is not None:
        return product.expiry_date, product.date_source if product.date_source != "unknown" else "user"
    days = reference_days(product)
    start = product.opening_date or product.purchase_date
    if days and start:
        return start + timedelta(days=min(days, (date.max - start).days)), "estimated"
    return None, "unknown"


def freshness(product: InventoryProduct, today: date | None = None):
    expiry, source = effective_expiry(product)
    if expiry is None:
        return "unknown", None
    remaining = (expiry - (today or date.today())).days
    if remaining < 0:
        return "expired", remaining
    if remaining <= 1:
        return "expiring", remaining
    if remaining <= (2 if source == "estimated" else 3):
        return "use_soon", remaining
    return "fresh", remaining


def inventory_data(item: InventoryProduct):
    status, remaining = freshness(item)
    effective_date, source = effective_expiry(item)
    return {
        "id": item.id, "name": item.name, "category": item.category,
        "quantity": item.quantity, "unit": item.unit, "confidence": item.confidence,
        "location": item.location, "purchase_date": item.purchase_date,
        "expiry_date": effective_date, "recorded_expiry_date": item.expiry_date,
        "opening_date": item.opening_date, "date_source": source, "expiry_kind": item.expiry_kind,
        "shelf_life_days": reference_days(item), "storage": item.storage, "notes": item.notes,
        "status": status, "days_left": remaining, "created_at": item.created_at, "updated_at": item.updated_at,
    }


def record_transaction(db: Session, item: InventoryProduct, kind: str, quantity: float, reason: str = "",
                       price: float = 0, created_at: datetime | None = None):
    if quantity <= 0:
        return None
    transaction = InventoryTransaction(
        household_id=item.household_id, product_id=item.id, name=item.name,
        category=item.category, unit=item.unit, kind=kind, quantity=quantity, reason=reason,
        price=price, created_at=created_at or utc_now(),
    )
    db.add(transaction)
    if kind in ("consume", "waste"):
        db.flush()
        model = ConsumptionRecord if kind == "consume" else WasteRecord
        extra = {"reason": reason} if kind == "waste" else {}
        db.add(model(
            household_id=item.household_id, product_id=item.id, transaction_id=transaction.id,
            quantity=quantity, created_at=transaction.created_at, **extra,
        ))
    return transaction


def record_expiry(db, item):
    expiry, source = effective_expiry(item)
    db.add(ExpiryRecord(product_id=item.id, date=expiry, source=source, kind=item.expiry_kind))


def validate_product_dates(item):
    if item.purchase_date and item.opening_date and item.opening_date < item.purchase_date:
        raise HTTPException(422, "The opening date must be on or after the purchase date.")


def create_inventory(db: Session, user, payload: ProductCreate | dict):
    values = payload if isinstance(payload, ProductCreate) else ProductCreate.model_validate(payload)
    fields = values.model_dump()
    if fields["expiry_date"] and fields["date_source"] == "unknown":
        fields["date_source"] = "user"
    item = InventoryProduct(household_id=require_household(user), **fields)
    validate_product_dates(item)
    db.add(item)
    db.flush()
    record_transaction(db, item, "purchase" if item.purchase_date else "add", item.quantity, "Added to inventory")
    record_expiry(db, item)
    return item


def products(db, household_id, *, for_update=False):
    statement = select(InventoryProduct).where(
        InventoryProduct.household_id == household_id, InventoryProduct.archived.is_(False)
    ).order_by(InventoryProduct.id)
    if for_update:
        statement = statement.with_for_update()
    return list(db.scalars(statement))


def get_product(db, household_id, product_id, *, for_update=False):
    statement = select(InventoryProduct).where(
        InventoryProduct.id == product_id, InventoryProduct.household_id == household_id,
        InventoryProduct.archived.is_(False),
    )
    if for_update:
        statement = statement.with_for_update()
    item = db.scalar(statement)
    if not item:
        raise HTTPException(404, "That inventory item could not be found.")
    return item


@router.get("/inventory")
def list_products(db: Db, household_id: HouseholdId, q: str = "", category: str = "",
                  status: Freshness | None = None, sort: Literal["expiry", "newest", "name", "quantity"] = "newest",
                  offset: int = Query(0, ge=0), limit: int = Query(200, ge=1, le=500)):
    rows = [
        inventory_data(item) for item in products(db, household_id)
        if (not category or category.casefold() == item.category.casefold())
        and (not q or q.casefold() in (item.name + " " + item.location).casefold())
    ]
    if status:
        rows = [row for row in rows if row["status"] == status]
    if sort == "expiry":
        rows.sort(key=lambda row: (row["days_left"] is None, row["days_left"] or 0, row["name"].casefold()))
    elif sort == "name":
        rows.sort(key=lambda row: row["name"].casefold())
    elif sort == "quantity":
        rows.sort(key=lambda row: (row["quantity"], row["name"].casefold()))
    else:
        rows.sort(key=lambda row: (row["created_at"], row["id"]), reverse=True)
    return rows[offset:offset + limit]


@router.get("/inventory/{product_id}")
def get_inventory(product_id: int, db: Db, household_id: HouseholdId):
    return inventory_data(get_product(db, household_id, product_id))


@router.post("/inventory", status_code=201)
def add_inventory(payload: ProductCreate, db: Db, user: CurrentUser):
    item = create_inventory(db, user, payload)
    db.commit()
    return inventory_data(item)


@router.patch("/inventory/{product_id}")
def update_inventory(product_id: int, payload: ProductPatch, db: Db, household_id: HouseholdId):
    item = get_product(db, household_id, product_id, for_update=True)
    previous_expiry = (effective_expiry(item), item.expiry_kind)
    old_quantity = item.quantity
    old_unit = item.unit
    fields = payload.model_dump(exclude_unset=True)
    nullable = {"confidence", "purchase_date", "expiry_date", "opening_date", "shelf_life_days"}
    for field, value in fields.items():
        if value is not None or field in nullable:
            setattr(item, field, value)
    if "expiry_date" in fields and fields["expiry_date"] and "date_source" not in fields:
        item.date_source = "user"
    validate_product_dates(item)
    if item.unit == old_unit:
        delta = item.quantity - old_quantity
        if delta > 0.000001:
            record_transaction(db, item, "restock", delta, "Quantity increased")
        elif delta < -0.000001:
            record_transaction(db, item, "adjustment", -delta, "Quantity corrected")
    else:
        record_transaction(db, item, "adjustment", item.quantity, "Measurement unit changed")
    if previous_expiry != (effective_expiry(item), item.expiry_kind):
        record_expiry(db, item)
    db.commit()
    return inventory_data(item)


@router.delete("/inventory/{product_id}", status_code=204)
def remove_inventory(product_id: int, db: Db, household_id: HouseholdId):
    item = get_product(db, household_id, product_id, for_update=True)
    item.archived = True
    record_transaction(db, item, "remove", item.quantity, "Removed from inventory")
    db.commit()
    return Response(status_code=204)


def use_stock(db, item, quantity, kind, reason):
    if item.quantity + 0.000001 < quantity:
        raise HTTPException(409, f"Only {item.quantity:g} {item.unit} of {item.name} is available.")
    item.quantity = round(max(0, item.quantity - quantity), 6)
    record_transaction(db, item, kind, quantity, reason)


@router.post("/inventory/{product_id}/consume")
def consume_inventory(product_id: int, payload: UsageBody, db: Db, household_id: HouseholdId):
    item = get_product(db, household_id, product_id, for_update=True)
    use_stock(db, item, payload.quantity, "consume", payload.reason or "Used from inventory")
    db.commit()
    return inventory_data(item)


@router.post("/inventory/{product_id}/waste")
def waste_inventory(product_id: int, payload: UsageBody, db: Db, household_id: HouseholdId):
    item = get_product(db, household_id, product_id, for_update=True)
    use_stock(db, item, payload.quantity, "waste", payload.reason or "Discarded from inventory")
    db.commit()
    return inventory_data(item)


@router.get("/fridge")
def fridge_summary(db: Db, household_id: HouseholdId):
    records = list(db.scalars(select(Refrigerator).where(Refrigerator.household_id == household_id)))
    return [
        {
            "id": record.id, "name": record.name,
            "locations": list(db.scalars(select(ShelfLocation.name).where(ShelfLocation.refrigerator_id == record.id))),
        }
        for record in records
    ]


@router.get("/freshness")
def freshness_summary(db: Db, household_id: HouseholdId):
    rows = [inventory_data(item) for item in products(db, household_id) if item.quantity > 0]
    rows.sort(key=lambda item: (item["days_left"] is None, item["days_left"] or 0, item["name"]))
    counts = Counter(row["status"] for row in rows)
    references = {row.name: row.shelf_life_days for row in db.scalars(select(ProductCategory))}
    return {"items": rows, "counts": {key: counts[key] for key in STATUS_LABELS},
            "shelf_life": references | SHELF_REFERENCES, "consume_first": [row for row in rows if row["status"] in USE_FIRST]}


def convert(quantity, source_unit, target_unit):
    source_unit, target_unit = source_unit.casefold(), target_unit.casefold()
    if source_unit == target_unit:
        return quantity
    source = UNIT_CONVERSION.get(source_unit)
    target = UNIT_CONVERSION.get(target_unit)
    if source and target and source[0] == target[0]:
        return quantity * source[1] / target[1]
    return 0


def recipe_ingredients(db, recipe_id):
    return list(db.scalars(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id).order_by(RecipeIngredient.id)))


def recipe_plan(recipe, ingredients, inventory):
    available = {item.id: item.quantity for item in inventory if item.quantity > 0 and freshness(item)[0] != "expired"}
    candidates = sorted(inventory, key=lambda item: (
        freshness(item)[1] is None, freshness(item)[1] or 0, item.id
    ))
    rows, missing = [], []
    deductions = defaultdict(float)
    rescued = set()
    for ingredient in ingredients:
        remaining = ingredient.quantity
        for item in candidates:
            if name_key(item.name) != name_key(ingredient.name):
                continue
            usable = convert(available.get(item.id, 0), item.unit, ingredient.unit)
            amount = min(usable, remaining)
            if amount <= 0:
                continue
            amount_in_stock_unit = convert(amount, ingredient.unit, item.unit)
            available[item.id] -= amount_in_stock_unit
            deductions[item.id] += amount_in_stock_unit
            remaining -= amount
            if freshness(item)[0] in USE_FIRST:
                rescued.add(item.id)
            if remaining < 0.000001:
                break
        row = {"name": ingredient.name, "quantity": ingredient.quantity, "unit": ingredient.unit,
               "substitute": ingredient.substitute, "available": round(ingredient.quantity - remaining, 4)}
        rows.append(row)
        if remaining > 0.000001:
            missing.append({"name": ingredient.name, "quantity": round(remaining, 4), "unit": ingredient.unit})
    used = [{"id": item.id, "name": item.name, "quantity": round(deductions[item.id], 6), "unit": item.unit}
            for item in candidates if item.id in deductions]
    saved = [entry for entry in used if entry["id"] in rescued]
    matching = round(sum(row["available"] / row["quantity"] for row in rows) * 100 / len(rows)) if rows else 100
    result = {
        "id": recipe.id, "name": recipe.name, "description": recipe.description, "cuisine": recipe.cuisine,
        "difficulty": recipe.difficulty, "minutes": recipe.minutes, "diet": recipe.diet, "tags": recipe.tags,
        "image": recipe.image, "image_url": recipe.image, "ingredients": rows, "instructions": recipe.instructions,
        "match_percent": matching, "missing": missing, "used": used, "rescued": saved,
        "remaining": [{"id": item.id, "name": item.name, "quantity": round(available.get(item.id, item.quantity), 4),
                       "unit": item.unit} for item in candidates if item.id in deductions and available.get(item.id, 0) > 0.000001],
        "potential_waste_reduction": len(saved),
    }
    return result, deductions


DIET_TAGS = {
    "vegan": {"vegan"},
    "vegetarian": {"vegan", "vegetarian"},
    "eggetarian": {"vegan", "vegetarian", "eggetarian"},
    "pescatarian": {"vegan", "vegetarian", "eggetarian", "pescatarian"},
}


def recipe_results(db, household_id, q="", diet="", rescue=False, cuisine="", max_minutes=None, difficulty=""):
    inventory = products(db, household_id)
    recipes = list(db.scalars(select(Recipe).order_by(Recipe.name)))
    ingredients = defaultdict(list)
    for entry in db.scalars(select(RecipeIngredient).order_by(RecipeIngredient.id)):
        ingredients[entry.recipe_id].append(entry)
    diet_key = diet.strip().casefold()
    matches = []
    for recipe in recipes:
        if q and q.casefold() not in (recipe.name + " " + recipe.description + " " + recipe.cuisine).casefold():
            continue
        if cuisine and cuisine.casefold() != recipe.cuisine.casefold():
            continue
        if max_minutes is not None and recipe.minutes > max_minutes:
            continue
        if difficulty and difficulty.casefold() != recipe.difficulty.casefold():
            continue
        if diet_key in DIET_TAGS and recipe.diet not in DIET_TAGS[diet_key]:
            continue
        if diet_key in {"gluten-free", "dairy-free"} and diet_key not in recipe.tags:
            continue
        matches.append(recipe_plan(recipe, ingredients[recipe.id], inventory)[0])
    if rescue:
        matches = [recipe for recipe in matches if recipe["rescued"]]
        matches.sort(key=lambda recipe: (-len(recipe["rescued"]), -recipe["match_percent"], recipe["minutes"]))
    else:
        matches.sort(key=lambda recipe: (-recipe["match_percent"], recipe["minutes"], recipe["name"]))
    return matches


@router.get("/recipes")
def list_recipes(db: Db, user: CurrentUser, q: str = "", diet: str = "", rescue: bool = False, cuisine: str = "",
                 max_minutes: int | None = Query(None, ge=1), difficulty: str = "",
                 offset: int = Query(0, ge=0), limit: int = Query(100, ge=1, le=200)):
    chosen_diet = diet or (user.preferences or {}).get("diet", "")
    return recipe_results(db, require_household(user), q, chosen_diet, rescue, cuisine, max_minutes, difficulty)[offset:offset + limit]


@router.get("/recipes/history")
def cooking_history(db: Db, household_id: HouseholdId, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    rows = db.execute(
        select(CookingHistory, Recipe.name).join(Recipe, Recipe.id == CookingHistory.recipe_id)
        .where(CookingHistory.household_id == household_id)
        .order_by(CookingHistory.created_at.desc(), CookingHistory.id.desc()).offset(offset).limit(limit)
    ).all()
    return [{"id": row.id, "recipe_id": row.recipe_id, "recipe": name, "name": name,
             "deducted": row.deducted, "created_at": row.created_at} for row, name in rows]


@router.get("/recipes/{recipe_id}")
def get_recipe(recipe_id: int, db: Db, household_id: HouseholdId):
    recipe = db.get(Recipe, recipe_id)
    if not recipe:
        raise HTTPException(404, "That recipe could not be found.")
    return recipe_plan(recipe, recipe_ingredients(db, recipe_id), products(db, household_id))[0]


@router.post("/recipes/{recipe_id}/cook")
def cook_recipe(recipe_id: int, payload: CookBody, db: Db, household_id: HouseholdId):
    if not payload.confirm:
        raise HTTPException(422, "Confirm ingredient deductions to record this meal.")
    recipe = db.get(Recipe, recipe_id)
    if not recipe:
        raise HTTPException(404, "That recipe could not be found.")
    db.scalar(select(Household.id).where(Household.id == household_id).with_for_update())
    if payload.request_id:
        previous = db.scalar(select(CookingHistory).where(
            CookingHistory.household_id == household_id, CookingHistory.request_id == payload.request_id
        ))
        if previous:
            if previous.recipe_id != recipe_id:
                raise HTTPException(409, "That request ID already belongs to a different meal.")
            return {"recipe": recipe.name, "deducted": previous.deducted, "deduced": previous.deducted, "missing": previous.missing}
    inventory = products(db, household_id, for_update=True)
    plan, deductions = recipe_plan(recipe, recipe_ingredients(db, recipe_id), inventory)
    for item in inventory:
        if item.id in deductions:
            use_stock(db, item, deductions[item.id], "consume", f"Cooked {recipe.name}")
    db.add(CookingHistory(household_id=household_id, recipe_id=recipe.id, deducted=plan["used"],
                          missing=plan["missing"], request_id=payload.request_id))
    db.commit()
    return {"recipe": recipe.name, "deducted": plan["used"], "deduced": plan["used"], "missing": plan["missing"]}


def stock_forecast(db, household_id, inventory=None, *, include_healthy=False):
    if inventory is None:
        inventory = products(db, household_id)
    grouped = defaultdict(list)
    for item in inventory:
        grouped[(name_key(item.name), item.unit.casefold())].append(item)
    today = date.today()
    start = today - timedelta(days=27)
    recent = db.scalars(
        select(InventoryTransaction).where(InventoryTransaction.household_id == household_id,
                                           InventoryTransaction.created_at >= start_of(start),
                                           InventoryTransaction.created_at < start_of(today + timedelta(days=1)),
                                           InventoryTransaction.kind == "consume")
    )
    usage = defaultdict(float)
    for transaction in recent:
        usage[(name_key(transaction.name), transaction.unit.casefold())] += transaction.quantity
    forecasts = {}
    for key, candidates in grouped.items():
        item = candidates[0]
        current = sum(row.quantity for row in candidates)
        rate = usage[key] / 28
        count_unit = UNIT_CONVERSION.get(item.unit.casefold(), (None, 0))[0] == "count"
        days_left = current / rate if rate > 0 else None
        depletion_date = today + timedelta(days=math.ceil(days_left)) if days_left is not None and days_left < 3650 else None
        low = current <= 0 or (count_unit and current <= 1) or (days_left is not None and days_left <= 3)
        if not low and not include_healthy:
            continue
        recommended = max(0, 7 * rate - current)
        if count_unit:
            recommended = max(1, math.ceil(recommended))
        else:
            recommended = max(round(7 * rate, 2), 1) if current == 0 else max(round(recommended, 2), 0.01)
        if current <= 0:
            reason = "Inventory quantity is zero."
        elif days_left is not None and days_left <= 3:
            reason = f"About {max(1, math.ceil(days_left))} day(s) remaining at the recorded 28-day usage rate."
        elif low:
            reason = "Only one item or less is left."
        else:
            reason = "Current quantity is above the restock threshold."
        forecasts[key] = {
            "product_id": item.id, "name": item.name, "unit": item.unit,
            "current_quantity": round(current, 4), "remaining_quantity": round(max(0, current - 3 * rate), 4),
            "quantity": recommended if low else 0, "reason": reason, "depletion_date": depletion_date,
            "estimated_daily_use": round(rate, 4), "low_stock": low,
        }
    return forecasts


def _lock_household_for_recommendations(db, household_id):
    connection = db.connection()
    if connection.dialect.name == "sqlite":
        # SQLite ignores SELECT FOR UPDATE. Acquire its write lock before checking for missing rows.
        if not connection.connection.driver_connection.in_transaction:
            connection.exec_driver_sql("BEGIN IMMEDIATE")
    else:
        db.scalar(select(Household.id).where(Household.id == household_id).with_for_update())


def restock_entries(db, household_id, inventory=None):
    _lock_household_for_recommendations(db, household_id)
    forecasts = stock_forecast(db, household_id, inventory)
    records = list(db.scalars(select(RestockRecommendation).where(RestockRecommendation.household_id == household_id)))
    mapped = {(entry.name_key, entry.unit.casefold()): entry for entry in records}
    for key, prediction in forecasts.items():
        if key not in mapped:
            row = RestockRecommendation(
                household_id=household_id, product_id=prediction["product_id"], name=prediction["name"],
                name_key=key[0], unit=prediction["unit"],
            )
            db.add(row)
            mapped[key] = row
    db.flush()
    output = []
    for key, entry in mapped.items():
        if entry.dismissed:
            continue
        prediction = forecasts.get(key)
        if prediction is None and entry.quantity is None:
            continue
        default = {
            "name": entry.name, "unit": entry.unit, "product_id": entry.product_id,
            "current_quantity": None, "remaining_quantity": None, "depletion_date": None,
            "estimated_daily_use": 0, "reason": "Added to your restock list.",
        }
        output.append((prediction or default) | {"id": entry.id, "quantity": entry.quantity if entry.quantity is not None else prediction["quantity"]})
    return sorted(output, key=lambda row: (row["current_quantity"] is None, row["current_quantity"] or 0, row["name"].casefold()))


@router.get("/restock")
def restock_list(db: Db, household_id: HouseholdId):
    rows = restock_entries(db, household_id)
    db.commit()
    return rows


@router.post("/restock", status_code=201)
def add_restock(payload: RestockBody, db: Db, household_id: HouseholdId):
    _lock_household_for_recommendations(db, household_id)
    unit = payload.unit.casefold()
    key = name_key(payload.name)
    item = db.scalar(select(RestockRecommendation).where(
        RestockRecommendation.household_id == household_id, RestockRecommendation.name_key == key,
        func.lower(RestockRecommendation.unit) == unit,
    ))
    if not item:
        item = RestockRecommendation(household_id=household_id, name=payload.name, name_key=key, unit=unit)
        db.add(item)
    item.quantity = payload.quantity
    item.dismissed = False
    db.flush()
    row = next(row for row in restock_entries(db, household_id) if row["id"] == item.id)
    db.commit()
    return row


def get_restock_item(db, household_id, item_id):
    item = db.scalar(select(RestockRecommendation).where(
        RestockRecommendation.id == item_id, RestockRecommendation.household_id == household_id,
    ).with_for_update())
    if not item:
        raise HTTPException(404, "That restock item could not be found.")
    return item


@router.patch("/restock/{item_id}")
def update_restock(item_id: int, payload: RestockUpdate, db: Db, household_id: HouseholdId):
    _lock_household_for_recommendations(db, household_id)
    item = get_restock_item(db, household_id, item_id)
    item.quantity = payload.quantity
    item.dismissed = False
    row = next(row for row in restock_entries(db, household_id) if row["id"] == item.id)
    db.commit()
    return row


@router.delete("/restock/{item_id}", status_code=204)
def remove_restock(item_id: int, db: Db, household_id: HouseholdId):
    item = get_restock_item(db, household_id, item_id)
    item.dismissed = True
    db.commit()
    return Response(status_code=204)


def start_of(value: date):
    return datetime.combine(value, time.min, tzinfo=UTC)


def activity_data(event):
    labels = {"purchase": "Added", "add": "Added", "restock": "Restocked", "consume": "Used", "waste": "Discarded",
              "adjustment": "Updated", "remove": "Removed"}
    verbs = {"purchase": "added", "add": "added", "restock": "increased", "consume": "used", "waste": "discarded",
             "adjustment": "adjusted", "remove": "removed"}
    return {
        "id": event.id, "name": event.name, "kind": event.kind, "quantity": event.quantity,
        "unit": event.unit, "reason": event.reason, "price": event.price, "created_at": event.created_at,
        "title": f"{labels.get(event.kind, 'Updated')} {event.name}",
        "description": f"{event.quantity:g} {event.unit} {verbs.get(event.kind, 'updated')}",
    }


@router.get("/consumption")
def consumption_history(db: Db, household_id: HouseholdId, kind: str = "", offset: int = Query(0, ge=0),
                        limit: int = Query(100, ge=1, le=500)):
    query = select(InventoryTransaction).where(InventoryTransaction.household_id == household_id)
    if kind:
        query = query.where(InventoryTransaction.kind == kind)
    return [activity_data(row) for row in db.scalars(query.order_by(
        InventoryTransaction.created_at.desc(), InventoryTransaction.id.desc()).offset(offset).limit(limit))]


@router.get("/consumption/summary")
def consumption_summary(db: Db, household_id: HouseholdId):
    forecasts = list(stock_forecast(db, household_id, include_healthy=True).values())
    end = date.today()
    start = end - timedelta(days=27)
    event_counts = Counter()
    rows = db.scalars(select(InventoryTransaction).where(
        InventoryTransaction.household_id == household_id, InventoryTransaction.kind == "consume",
        InventoryTransaction.created_at >= start_of(start), InventoryTransaction.created_at < start_of(end + timedelta(days=1)),
    ))
    for event in rows:
        event_counts[name_key(event.name)] += 1
    for row in forecasts:
        row["usage_events"] = event_counts[name_key(row["name"])]
    most = sorted(forecasts, key=lambda row: (-row["usage_events"], row["name"]))
    least = sorted(forecasts, key=lambda row: (row["usage_events"], row["name"]))
    return {"window_days": 28, "most_used": most[:5], "least_used": least[:5], "forecasts": forecasts}


@router.get("/dashboard")
def dashboard(db: Db, user: CurrentUser):
    from .commerce import spending_stats
    from .vision import recent_scan

    household_id = require_household(user)
    inventory = products(db, household_id)
    rows = [inventory_data(row) for row in inventory if row.quantity > 0]
    forecast = stock_forecast(db, household_id, inventory)
    restock = restock_entries(db, household_id, inventory)
    recommendations = recipe_results(db, household_id, diet=(user.preferences or {}).get("diet", ""))
    spending = spending_stats(db, household_id)
    waste_count = db.scalar(select(func.count()).select_from(WasteRecord).where(
        WasteRecord.household_id == household_id, WasteRecord.created_at >= start_of(date.today() - timedelta(days=29))
    ))
    waste_volume = db.execute(
        select(InventoryTransaction.unit, func.sum(InventoryTransaction.quantity)).where(
            InventoryTransaction.household_id == household_id, InventoryTransaction.kind == "waste",
            InventoryTransaction.created_at >= start_of(date.today() - timedelta(days=29))
        ).group_by(InventoryTransaction.unit)
    ).all()
    activities = list(db.scalars(select(InventoryTransaction).where(
        InventoryTransaction.household_id == household_id
    ).order_by(InventoryTransaction.created_at.desc(), InventoryTransaction.id.desc()).limit(7)))
    summary = {
        "metrics": {"products": len(rows), "expiring": sum(row["status"] in USE_FIRST for row in rows),
                    "low_stock": len(forecast), "spending": spending["spending"], "savings": spending["savings"],
                    "waste": waste_count or 0},
        "inventory": rows,
        "recipes": recommendations[:4],
        "restock": restock[:5],
        "activity": [activity_data(row) for row in activities],
        "recent_scan": recent_scan(db, household_id),
        "waste_detail": [{"unit": unit, "quantity": round(measure, 4)} for unit, measure in waste_volume],
    }
    db.commit()
    return summary


def series(values, *, limit=None, chronological=False):
    entries = sorted(values.items(), key=(lambda entry: entry[0]) if chronological else (lambda entry: (-entry[1], entry[0])))
    return [{"name": label, "value": round(value, 2)} for label, value in entries[:limit]]


@router.get("/analytics")
def analytics(db: Db, household_id: HouseholdId, start: date | None = None, end: date | None = None, product: str = ""):
    from .commerce import commerce_analytics

    if start and end and start > end:
        raise HTTPException(422, "Choose an end date on or after the start date.")
    query = select(InventoryTransaction).where(InventoryTransaction.household_id == household_id)
    if start:
        query = query.where(InventoryTransaction.created_at >= start_of(start))
    if end and end < date.max:
        query = query.where(InventoryTransaction.created_at < start_of(end + timedelta(days=1)))
    selected = product.strip()
    if end == date.max:
        end = None
    stock = products(db, household_id)
    filtered = [row for row in stock if not selected or selected.casefold() in row.name.casefold()]
    categories = Counter(row.category for row in filtered if row.quantity > 0)
    fresh = Counter(STATUS_LABELS[freshness(row)[0]] for row in filtered if row.quantity > 0)
    usage, restocks, wasted, shopping_costs = Counter(), Counter(), Counter(), Counter()
    totals = Counter()
    usage_units = Counter()
    waste_units = Counter()
    for entry in db.scalars(query):
        if selected and selected.casefold() not in entry.name.casefold():
            continue
        totals[entry.kind] += 1
        month = entry.created_at.strftime("%Y-%m")
        if entry.kind == "consume":
            usage[f"{entry.name} ({entry.unit})"] += entry.quantity
            usage_units[entry.unit] += entry.quantity
        if entry.kind in {"purchase", "restock"}:
            restocks[entry.name] += 1
            if entry.price > 0:
                shopping_costs[month] += entry.price
        if entry.kind == "waste":
            wasted[month] += 1
            waste_units[entry.unit] += entry.quantity

    shopping = commerce_analytics(db, household_id, start, end, selected or None)
    for row in shopping["spending"]:
        shopping_costs[row["name"]] += row["value"]
    return {
        "spending": series(shopping_costs, chronological=True), "consumption": series(usage),
        "categories": series(categories), "restocking": series(restocks), "freshness": series(fresh),
        "waste": series(wasted, chronological=True), "vendors": shopping["vendors"],
        "totals": {"spending": round(sum(shopping_costs.values()), 2), "consumption": totals["consume"],
                   "waste": totals["waste"], "restocking": totals["restock"] + totals["purchase"]},
        "units": {"consumption": dict(usage_units), "waste": dict(waste_units)},
        "filters": {"products": sorted({entry.name for entry in stock}), "household_id": household_id},
    }


def sync_freshness_notifications(db, user):
    if not user.household_id or not (user.preferences or {}).get("notifications", True):
        return
    if not (user.preferences or {}).get("expiry_notifications", True):
        return
    _lock_household_for_recommendations(db, user.household_id)
    for item in products(db, user.household_id):
        status, remaining = freshness(item)
        if item.quantity <= 0 or status not in ATTENTION:
            continue
        expiry, source = effective_expiry(item)
        alert = db.scalar(select(FreshnessAlert).where(
            FreshnessAlert.product_id == item.id, FreshnessAlert.status == status, FreshnessAlert.expiry_date == expiry
        ))
        if not alert:
            alert = FreshnessAlert(product_id=item.id, status=status, expiry_date=expiry)
            db.add(alert)
            db.flush()
        if not db.scalar(select(Notification.id).where(
            Notification.user_id == user.id, Notification.freshness_alert_id == alert.id
        )):
            date_kind = "estimated" if source == "estimated" else "recorded"
            emphasis = f"passed its {date_kind} date" if remaining < 0 else (f"has a {date_kind} date of today" if remaining == 0
                       else f"has {remaining} day{'s' if remaining != 1 else ''} until its {date_kind} date")
            db.add(Notification(user_id=user.id, freshness_alert_id=alert.id, title=f"{item.name} · {STATUS_LABELS[status]}",
                                message=f"{item.name} {emphasis}.", kind="freshness"))


def sync_restock_notifications(db, user):
    if not user.household_id or not (user.preferences or {}).get("notifications", True):
        return
    if not (user.preferences or {}).get("restock_notifications", True):
        return
    rows = restock_entries(db, user.household_id)
    low = [row for row in rows if row.get("low_stock")]
    if not low:
        return
    stored = set(db.scalars(select(Notification.restock_recommendation_id).where(
        Notification.user_id == user.id, Notification.restock_recommendation_id.in_([row["id"] for row in low]),
    )))
    for row in low:
        if row["id"] not in stored:
            db.add(Notification(
                user_id=user.id, restock_recommendation_id=row["id"], title=f"{row['name']} · Low stock",
                message=row["reason"], kind="restock",
            ))


def notification_data(message):
    return {"id": message.id, "title": message.title, "message": message.message,
            "kind": message.kind, "read": message.read, "created_at": message.created_at}


@router.get("/notifications")
def notifications(db: Db, user: CurrentUser, offset: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200)):
    sync_freshness_notifications(db, user)
    sync_restock_notifications(db, user)
    rows = list(db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(
        Notification.created_at.desc(), Notification.id.desc()).offset(offset).limit(limit)))
    db.commit()
    return [notification_data(row) for row in rows]


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: int, db: Db, user: CurrentUser):
    message = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == user.id))
    if not message:
        raise HTTPException(404, "That notification could not be found.")
    message.read = True
    db.commit()
    return notification_data(message)
