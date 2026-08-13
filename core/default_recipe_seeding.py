"""
Default starter recipe set for freshly created households.

Historically a brand-new household started with zero recipes of its own,
relying on data/sample_recipes.json as a standing global fallback merged
into every recipe list/menu-generation pool (see core/menu_generator.py,
deployment/flask_app.py's /all-recipes route, and the recipe/menu API
routes) until the household manually imported one or more recipe packs via
Settings -> Recipe Packs.

User testing found the manual-import step was a real point of confusion -
people expected a working set of dinners to just be there. This module
seeds every new household with a small, deliberately-picked starter set
instead: three full packs chosen for broad, everyday appeal (Taco &
Tex-Mex, Ground Meat & Sausages, Salads), plus a hand-picked subset of the
Fish & Seafood pack (the full 42-recipe pack is too large to dump on a new
household by default, and many of its recipes are cured/fermented/
special-occasion dishes rather than everyday weeknight fare).

The seeded recipes are written with the exact same shape and source_pack
tagging a manual pack import produces (see
deployment/routes/recipe_pack_routes.py's api_recipe_packs_import), so a
household that later imports the *full* Fish & Seafood pack gets a normal
upsert-by-id: the 7 seeded recipes are harmlessly overwritten with
themselves, and the other 35 are added as new - no special-casing needed
on the import side, and "Manage Recipe Packs" shows the pack correctly
from day one (7 recipes, growing to 42 if fully imported later).
"""

import json
from pathlib import Path

DATA_DIR = Path(__file__).parent.parent / "data"
PACKS_DIR = DATA_DIR / "recipe-packs"

# Packs seeded in full.
DEFAULT_STARTER_PACK_IDS = [
    "pack_taco_texmex",
    "pack_ground_meat_sausages",
    "pack_salads",
]

# From pack_fish_seafood: broadly familiar, quick/easy weeknight dishes only -
# deliberately excludes cured/fermented/very-long-prep items (Rakfisk,
# Gravlax, King Crab, etc.) that are more special-occasion than everyday.
DEFAULT_STARTER_FISH_PACK_ID = "pack_fish_seafood"
DEFAULT_STARTER_FISH_RECIPE_IDS = {
    "no_018",  # Fish Gratin
    "no_022",  # Cod with Egg Butter Sauce
    "no_028",  # Norwegian Fish Cakes
    "no_082",  # Mackerel in Tomato
    "no_084",  # Boiled Halibut
    "eu_084",  # Fish and Chips
    "nd_004",  # Plokkfisk
}


def _load_pack(pack_id):
    path = PACKS_DIR / f"{pack_id}.json"
    if not path.exists():
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _normalize_pack_recipe(recipe, pack):
    """Mirror the normalization api_recipe_packs_import applies at manual-
    import time, so seeded recipes are indistinguishable from an imported
    pack's recipes (same fields, same unit format, same source_pack tag)."""
    from core.ingredient_deduplicator import normalize_no_unit

    r = dict(recipe)
    r["source_pack"] = pack["packId"]
    r["packIcon"] = pack.get("packImage", "📦")

    if isinstance(r.get("difficulty"), dict):
        r["difficulty"] = (
            r["difficulty"].get("en") or r["difficulty"].get("no") or "Easy"
        )

    if "time_minutes" not in r or not r.get("time_minutes"):
        r["time_minutes"] = r.get("cookTimeMinutes", 30)

    for ing_field in (
        "ingredients",
        "ingredients_included",
        "ingredients_not_included",
    ):
        for ing in r.get(ing_field, []) or []:
            if isinstance(ing, dict) and "unit" in ing:
                ing["unit"] = normalize_no_unit(ing["unit"])

    return r


def _pack_display_metadata(pack):
    pack_name_field = pack.get("packName", {})
    if isinstance(pack_name_field, dict):
        display_name = (
            pack_name_field.get("en") or pack_name_field.get("no") or "Imported Pack"
        )
    else:
        display_name = str(pack_name_field)
    return {
        "display_name": display_name,
        "icon": pack.get("packImage", "📦"),
        "color": pack.get("packColor", "#999999"),
    }


def build_default_starter_recipes():
    """Returns (recipes, pack_metadata) - recipes is a list of fully
    normalized recipe dicts (same shape as a manual pack import produces),
    pack_metadata is {pack_id: {display_name, icon, color}} matching the
    shape household.imported_packs expects. Pure function, no DB/session
    access - safe to call from a request-scoped context or a standalone
    migration script."""
    recipes = []
    pack_metadata = {}

    for pack_id in DEFAULT_STARTER_PACK_IDS:
        pack = _load_pack(pack_id)
        if not pack:
            continue
        pack_metadata[pack["packId"]] = _pack_display_metadata(pack)
        for recipe in pack.get("recipes", []):
            recipes.append(_normalize_pack_recipe(recipe, pack))

    fish_pack = _load_pack(DEFAULT_STARTER_FISH_PACK_ID)
    if fish_pack:
        pack_metadata[fish_pack["packId"]] = _pack_display_metadata(fish_pack)
        for recipe in fish_pack.get("recipes", []):
            if recipe.get("id") in DEFAULT_STARTER_FISH_RECIPE_IDS:
                recipes.append(_normalize_pack_recipe(recipe, fish_pack))

    return recipes, pack_metadata


def seed_default_recipe_packs(household_id):
    """Populate a household's recipes_db/imported_packs columns with the
    default starter set, in the household's own DB transaction (separate
    from whatever session created the household row - mirrors the pattern
    deployment/app_core.py's _save_imported_pack_metadata_db already uses,
    so this is safe to call once the household row exists and is committed,
    regardless of what Flask session/request context is active)."""
    if not household_id:
        return

    from database.database import SessionLocal
    from database.models import Household

    recipes, pack_metadata = build_default_starter_recipes()

    db_session = SessionLocal()
    try:
        household = (
            db_session.query(Household).filter(Household.id == household_id).first()
        )
        if not household:
            return
        household.recipes_db = recipes
        household.imported_packs = pack_metadata
        db_session.commit()
    except Exception:
        db_session.rollback()
        raise
    finally:
        db_session.close()
