#!/usr/bin/env python3
"""Validate recipe and category data structure."""
import json

# Check categories
with open("data/categories.json", encoding="utf-8") as f:
    categories = json.load(f)
    print(f"[OK] Found {len(categories)} categories")

    for cat in categories:
        if "code" not in cat or "name_en" not in cat or "name_no" not in cat:
            print(f"[FAIL] Category {cat} missing fields")
            exit(1)
    print("[OK] All categories have required fields")

# Check pantry staples
with open("data/pantry_staples.json", encoding="utf-8") as f:
    pantry = json.load(f)
    staples = pantry.get("pantry_staples")
    if staples and all("en" in s and "no" in s for s in staples):
        print(f"[OK] Pantry staples has {len(staples)} bilingual entries")
    else:
        print("[FAIL] Pantry staples missing pantry_staples list or en/no pairs")
        exit(1)
