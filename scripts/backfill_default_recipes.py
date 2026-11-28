#!/usr/bin/env python3
"""
Backfill the default starter recipe set (core/default_recipe_seeding.py)
into existing households that predate it and have never imported anything
of their own.

Context: households used to start with zero recipes and lean entirely on
data/sample_recipes.json, which was unconditionally merged into every
recipe list/menu-generation pool regardless of import state (see the
now-removed fallback logic in core/menu_generator.py, deployment/
flask_app.py's /all-recipes route, deployment/app_core.py's find_recipe(),
and the recipe/menu API routes). Now that sample_recipes.json's live
references are gone and the file itself is scheduled for removal, any
existing household with an empty recipes_db and no imported packs would
otherwise go to a genuinely empty recipe list - this backfills them with
the same default starter set new households get at creation time
(core/household_helpers.py's create_household()), instead.

Deliberately does NOT touch a household that has *any* recipes already
(even a single manually-added one) or has already imported a pack -
"empty AND never imported anything" is the only signal used to decide a
household predates default seeding; anything else is left completely
alone, including a household that imported packs and later removed all of
them on purpose.

Safe by default: runs as a dry-run (lists affected households, makes no
writes) unless --apply is passed. Read the dry-run output before adding
--apply, and only run --apply once, against production, when you've
confirmed the household count looks right.

Usage:
  DATABASE_URL=<production-url> python scripts/backfill_default_recipes.py           # dry run
  DATABASE_URL=<production-url> python scripts/backfill_default_recipes.py --apply   # actually seed
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from database.database import SessionLocal
from database.models import Household
from core.default_recipe_seeding import build_default_starter_recipes


def main():
    apply = "--apply" in sys.argv

    session = SessionLocal()
    try:
        households = session.query(Household).all()
    finally:
        session.close()

    candidates = [h for h in households if not h.recipes_db and not h.imported_packs]

    print(f"Households total: {len(households)}")
    print(f"Households with no recipes and no imported packs: {len(candidates)}")

    if not candidates:
        print("Nothing to backfill.")
        return

    print("\nCandidate households:")
    for h in candidates:
        print(f"  - {h.id}  ({h.name})")

    if not apply:
        print(
            "\nDry run only - no changes made. Re-run with --apply to actually "
            "seed these households with the default starter recipe set."
        )
        return

    print("\nApplying...")
    recipes, pack_metadata = build_default_starter_recipes()
    print(f"Starter set: {len(recipes)} recipes across {len(pack_metadata)} packs")

    succeeded = 0
    failed = []
    for h in candidates:
        write_session = SessionLocal()
        try:
            household = (
                write_session.query(Household).filter(Household.id == h.id).first()
            )
            if not household:
                continue
            household.recipes_db = recipes
            household.imported_packs = pack_metadata
            write_session.commit()
            succeeded += 1
        except Exception as e:
            write_session.rollback()
            failed.append((h.id, str(e)))
        finally:
            write_session.close()

    print(f"\nSeeded {succeeded} household(s).")
    if failed:
        print(f"FAILED for {len(failed)} household(s):")
        for hid, err in failed:
            print(f"  - {hid}: {err}")
        sys.exit(1)


if __name__ == "__main__":
    main()
