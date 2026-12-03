import argparse
import os
from datetime import date, timedelta

from sqlalchemy import select

from .core import DEMO_EMAIL, DEMO_PASSWORD, DEFAULT_PREFERENCES, VENDOR_DEMO_EMAIL, create_household, create_user
from .database import SessionLocal
from .kitchen import CATEGORY_REFERENCES, create_inventory, recipe_ingredients, recipe_plan, record_transaction
from .models import CookingHistory, Household, HouseholdMember, ProductCategory, Recipe, RecipeIngredient, User, utc_now


RECIPES = [
    {
        "name": "Chickpea & Cucumber Salad", "description": "Crunchy cucumber, creamy chickpeas and a bright lemon dressing.",
        "cuisine": "Mediterranean", "difficulty": "Easy", "minutes": 15, "diet": "vegan",
        "tags": ["gluten-free", "dairy-free", "Lunch"], "image": "/market/chickpea-salad.webp",
        "ingredients": [("Chickpeas", 240, "g", "Cooked white beans"), ("Cucumber", 1, "pcs", "Celery"),
                        ("Tomato", 2, "pcs", "Red bell pepper"), ("Lemon", 1, "pcs", "Lime")],
        "instructions": ["Rinse and drain the cooked chickpeas. Dice the cucumber and tomatoes.",
                         "Toss the chickpeas and vegetables with lemon juice, olive oil, salt and black pepper.",
                         "Rest the salad for five minutes, then taste and adjust the seasoning."],
    },
    {
        "name": "Palak Paneer", "description": "Golden paneer simmered in a gently spiced spinach sauce.",
        "cuisine": "Indian", "difficulty": "Easy", "minutes": 30, "diet": "vegetarian",
        "tags": ["gluten-free", "Dinner"], "image": "/market/palak-paneer.webp",
        "ingredients": [("Spinach", 180, "g", "Swiss chard"), ("Paneer", 150, "g", "Firm tofu"),
                        ("Onion", 1, "pcs", "Shallot"), ("Tomato", 1, "pcs", "Crushed tomato")],
        "instructions": ["Blanch the spinach for 90 seconds, cool it in cold water and blend until smooth.",
                         "Sauté sliced onion in oil. Add diced tomato, cumin, ginger and garam masala and cook until soft.",
                         "Stir in the spinach and simmer for five minutes. Add cubed paneer and warm through."],
    },
    {
        "name": "Tomato & Basil Pasta", "description": "A quick weeknight pasta with a silky fresh tomato sauce and fragrant basil.",
        "cuisine": "Italian", "difficulty": "Easy", "minutes": 25, "diet": "vegan",
        "tags": ["dairy-free", "Dinner"], "image": "/market/tomato-pasta.webp",
        "ingredients": [("Tomato", 3, "pcs", "Canned crushed tomatoes"), ("Pasta", 180, "g", "Gluten-free pasta"),
                        ("Basil", 10, "g", "Flat-leaf parsley")],
        "instructions": ["Boil the pasta in salted water according to the package. Reserve a small cup of the cooking water.",
                         "Cook roughly chopped tomatoes with olive oil, garlic and a pinch of salt until saucy.",
                         "Toss the pasta with the tomatoes and a splash of pasta water, then tear over fresh basil."],
    },
    {
        "name": "Skillet Shakshuka", "description": "Eggs gently cooked in a warm tomato, onion and pepper sauce.",
        "cuisine": "North African", "difficulty": "Easy", "minutes": 25, "diet": "eggetarian",
        "tags": ["gluten-free", "dairy-free", "Brunch"], "image": "/market/shakshuka.webp",
        "ingredients": [("Eggs", 2, "pcs", ""), ("Tomato", 3, "pcs", "Canned crushed tomatoes"),
                        ("Onion", 1, "pcs", "Shallots"), ("Capsicum", 1, "pcs", "Jarred roasted peppers")],
        "instructions": ["Soften diced onion and capsicum in a skillet with olive oil, cumin and paprika.",
                         "Add the tomatoes and simmer until the sauce thickens.",
                         "Make two wells in the sauce and crack in the eggs. Cover and cook until the whites and yolks set."],
    },
    {
        "name": "Banana Yogurt Breakfast Bowl", "description": "Creamy yogurt with ripe banana, toasted oats and cinnamon.",
        "cuisine": "International", "difficulty": "Easy", "minutes": 10, "diet": "vegetarian",
        "tags": ["Breakfast"], "image": "/market/yogurt-bowl.webp",
        "ingredients": [("Banana", 1, "pcs", "Mango"), ("Yogurt", 150, "g", "Plain soy yogurt"),
                        ("Oats", 30, "g", "Granola")],
        "instructions": ["Toast the oats in a dry skillet until fragrant, then let them cool.",
                         "Slice the banana and spoon yogurt into a bowl.",
                         "Add banana and oats. Finish with cinnamon to taste."],
    },
    {
        "name": "Carrot & Red Lentil Dal", "description": "A comforting Indian lentil bowl with soft carrots and toasted spices.",
        "cuisine": "Indian", "difficulty": "Easy", "minutes": 35, "diet": "vegan",
        "tags": ["gluten-free", "dairy-free", "Dinner"], "image": "/market/yellow-dal.webp",
        "ingredients": [("Carrot", 2, "pcs", "Pumpkin"), ("Red lentils", 150, "g", "Split moong dal"),
                        ("Onion", 1, "pcs", "Shallot"), ("Lemon", 1, "pcs", "Lime")],
        "instructions": ["Rinse the lentils. Simmer with diced carrots and water until falling apart.",
                         "Fry chopped onion in oil with cumin, turmeric and chili until soft.",
                         "Stir the onion into the dal, add lemon juice and season before serving."],
    },
    {
        "name": "Apple & Lemon Slaw", "description": "A crisp apple and carrot slaw with a tangy citrus dressing.",
        "cuisine": "International", "difficulty": "Easy", "minutes": 12, "diet": "vegan",
        "tags": ["gluten-free", "dairy-free", "Side"], "image": "",
        "ingredients": [("Apple", 1, "pcs", "Pear"), ("Carrot", 2, "pcs", "Red cabbage"),
                        ("Lemon", 1, "pcs", "Apple cider vinegar")],
        "instructions": ["Cut the apple into matchsticks and grate the carrots.",
                         "Whisk lemon juice, olive oil, salt and pepper.",
                         "Mix the vegetables and dressing and serve immediately."],
    },
    {
        "name": "Cucumber Raita", "description": "Cooling whipped yogurt with cucumber, roasted cumin and lemon.",
        "cuisine": "Indian", "difficulty": "Easy", "minutes": 10, "diet": "vegetarian",
        "tags": ["gluten-free", "Side"], "image": "/market/cucumber-raita.webp",
        "ingredients": [("Cucumber", 1, "pcs", "Grated carrot"), ("Yogurt", 200, "g", "Plain soy yogurt"),
                        ("Lemon", 1, "pcs", "Lime")],
        "instructions": ["Grate the cucumber and gently squeeze out excess liquid.",
                         "Whisk yogurt with lemon juice, salt and roasted ground cumin.",
                         "Fold in cucumber and chill briefly before serving."],
    },
]


DEMO_STOCK = [
    # Name, category, quantity, unit, location, recorded days to expiry, source
    ("Tomatoes", "Vegetables", 5, "pcs", "Middle shelf", 1, "estimated"),
    ("Spinach", "Vegetables", 210, "g", "Crisper drawer", 2, "user"),
    ("Yogurt", "Dairy", 320, "g", "Top shelf", 1, "printed"),
    ("Whole milk", "Dairy", 0.34, "L", "Door", 4, "printed"),
    ("Eggs", "Eggs", 6, "pcs", "Top shelf", 10, "user"),
    ("Paneer", "Dairy", 180, "g", "Middle shelf", 5, "printed"),
    ("Cucumber", "Vegetables", 2, "pcs", "Crisper drawer", 5, "estimated"),
    ("Carrots", "Vegetables", 4, "pcs", "Crisper drawer", 12, "estimated"),
    ("Apples", "Fruits", 5, "pcs", "Bottom shelf", 12, "estimated"),
    ("Bananas", "Fruits", 2, "pcs", "Middle shelf", 2, "estimated"),
    ("Lemon", "Fruits", 1, "pcs", "Door", 9, "estimated"),
    ("Onion", "Vegetables", 3, "pcs", "Pantry", 10, "user"),
    ("Chickpeas", "Grains and pulses", 240, "g", "Middle shelf", 3, "user"),
    ("Pasta", "Grains and pulses", 400, "g", "Pantry", 180, "printed"),
    ("Sourdough bread", "Bakery", 1, "pcs", "Top shelf", -2, "user"),
    ("Oats", "Grains and pulses", 0, "g", "Pantry", None, "unknown"),
]


def seed_catalog(db):
    for name, days in CATEGORY_REFERENCES.items():
        if db.get(ProductCategory, name) is None:
            db.add(ProductCategory(name=name, shelf_life_days=days))
    for source in RECIPES:
        existing = db.scalar(select(Recipe).where(Recipe.name == source["name"]))
        if existing:
            if not existing.image and source["image"]:
                existing.image = source["image"]
            continue
        values = dict(source)
        ingredients = values.pop("ingredients")
        recipe = Recipe(**values)
        db.add(recipe)
        db.flush()
        for name, quantity, unit, substitute in ingredients:
            db.add(RecipeIngredient(recipe_id=recipe.id, name=name, quantity=quantity, unit=unit, substitute=substitute))


def seed_kitchen(db, demo):
    today = date.today()
    inventory = []
    for index, (name, category, quantity, unit, location, days_to_expiry, source) in enumerate(DEMO_STOCK):
        item = create_inventory(db, demo, {
            "name": name, "category": category, "quantity": quantity, "unit": unit, "location": location,
            "purchase_date": today - timedelta(days=5 if days_to_expiry == -2 else 3),
            "expiry_date": today + timedelta(days=days_to_expiry) if days_to_expiry is not None else None,
            "opening_date": (today - timedelta(days=2) if name in {"Yogurt", "Whole milk", "Chickpeas"} else None),
            "date_source": source, "expiry_kind": "best_before" if name in {"Sourdough bread", "Pasta"} else "expiry",
            "storage": "pantry" if location == "Pantry" else "refrigerated",
            "notes": "Demo household inventory",
            "confidence": round(0.86 + index * 0.012, 2) if name in {"Carrots", "Apples", "Bananas"} else None,
        })
        inventory.append(item)
    by_name = {item.name: item for item in inventory}
    events = (
        ("consume", "Whole milk", 1.0, 4, "Breakfast and chai"), ("consume", "Whole milk", 1.1, 11, "Breakfast and chai"),
        ("consume", "Whole milk", 1.5, 23, "Breakfast and chai"), ("consume", "Eggs", 4, 8, "Weekend breakfast"),
        ("consume", "Eggs", 4, 19, "Used in baking"), ("consume", "Tomatoes", 5, 8, "Pasta and curry"),
        ("consume", "Tomatoes", 4, 13, "Prepared lunch"), ("consume", "Yogurt", 200, 9, "Breakfast bowls"),
        ("consume", "Yogurt", 250, 21, "Raita"), ("consume", "Oats", 280, 20, "Breakfast"),
        ("waste", "Spinach", 90, 10, "Wilted before use"), ("waste", "Yogurt", 80, 35, "Past the recorded date"),
        ("waste", "Sourdough bread", 1, 48, "Discarded after storage"),
        ("restock", "Eggs", 6, 14, "Weekly grocery trip"), ("restock", "Whole milk", 1.0, 15, "Weekly grocery trip"),
        ("restock", "Whole milk", 1.0, 24, "Weekly grocery trip"), ("restock", "Tomatoes", 5, 34, "Grocery trip"),
    )
    now = utc_now()
    for kind, name, quantity, days_ago, reason in events:
        record_transaction(db, by_name[name], kind, quantity, reason, created_at=now - timedelta(days=days_ago))
    first_meal = db.scalar(select(Recipe).where(Recipe.name == "Chickpea & Cucumber Salad"))
    if first_meal:
        plan, _ = recipe_plan(first_meal, recipe_ingredients(db, first_meal.id), inventory)
        db.add(CookingHistory(household_id=demo.household_id, recipe_id=first_meal.id,
                              deducted=plan["used"], missing=plan["missing"], created_at=now - timedelta(days=7)))


def get_demo_vendor(db):
    vendor = db.scalar(select(User).where(User.email == VENDOR_DEMO_EMAIL))
    if vendor is None:
        vendor = create_user(db, name="Ananya Rao", email=VENDOR_DEMO_EMAIL, password=DEMO_PASSWORD, role="vendor")
    return vendor


def populate_demo_household(db, demo, vendor):
    from .commerce import seed_commerce
    from .vision import seed_vision

    seed_kitchen(db, demo)
    seed_commerce(db, vendor.id, demo.household_id)
    seed_vision(db, demo.household_id)


def seed_database(db, *, with_demo=True):
    seed_catalog(db)
    if with_demo:
        demo = db.scalar(select(User).where(User.email == DEMO_EMAIL))
        vendor = get_demo_vendor(db)
        if demo is None:
            demo = create_user(db, name="Maya Sharma", email=DEMO_EMAIL, password=DEMO_PASSWORD, household_name="The Sharma Kitchen")
            populate_demo_household(db, demo, vendor)
    db.commit()


def reset_and_seed_demo(db, user):
    if user.email != DEMO_EMAIL:
        raise ValueError("Expected the demo household account")
    from .vision import collect_vision_assets, remove_vision_assets

    user = db.scalar(select(User).where(User.id == user.id).with_for_update().execution_options(populate_existing=True))
    old = db.scalar(select(Household).where(Household.id == user.household_id).with_for_update())
    old_media = collect_vision_assets(db, old.id) if old else []
    replacement = create_household(db, "The Sharma Kitchen")
    user.household_id = replacement.id
    user.name = "Maya Sharma"
    user.preferences = DEFAULT_PREFERENCES.copy()
    db.add(HouseholdMember(household_id=replacement.id, user_id=user.id))
    db.flush()
    populate_demo_household(db, user, get_demo_vendor(db))
    if old:
        db.delete(old)
    db.commit()
    remove_vision_assets(old_media)


def main():
    parser = argparse.ArgumentParser(description="Load reference recipes and optional FridgeMind demonstration data.")
    parser.add_argument("--catalog-only", action="store_true", help="Load the reference catalog without demo accounts or household data.")
    args = parser.parse_args()
    with SessionLocal() as db:
        seed_database(db, with_demo=not args.catalog_only and os.getenv("SEED_DEMO_DATA", "1") != "0")
    print("FridgeMind reference data is ready.")


if __name__ == "__main__":
    main()
