"""Build ``core/data/usda_foods.csv`` from the USDA FoodData Central SR Legacy release.

Source: U.S. Department of Agriculture, Agricultural Research Service. FoodData Central:
SR Legacy (April 2018). https://fdc.nal.usda.gov/ . Public domain (CC0).

Every nutrient value and portion weight in the output comes from the USDA files; nothing
is typed in by hand. To rebuild the snapshot:

    python scripts/fetch_usda_foods.py            # downloads the zip (~6 MB)
    python scripts/fetch_usda_foods.py PATH.zip   # or use a zip you already have

Which foods are included is a curation choice (see FOODS below), not a nutrition claim.
"""

from __future__ import annotations

import csv
import io
import sys
import urllib.request
import zipfile
from pathlib import Path

SR_LEGACY_URL = (
    "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"
)
OUT_PATH = Path(__file__).resolve().parents[1] / "core" / "data" / "usda_foods.csv"

# USDA nutrient ids (nutrient.csv).
NUTRIENT_IDS = {"kcal": "1008", "protein_g": "1003", "carb_g": "1005", "fat_g": "1004"}

# key, state, category, fdc_id, household portion (exact USDA portion text or "").
# Portions are only needed for the as-eaten form; "" means no standard portion.
FOODS: list[tuple[str, str, str, str, str]] = [
    ("beef", "raw", "protein", "174030", ""),
    ("beef", "cooked", "protein", "171794", "3 oz"),
    ("chicken", "raw", "protein", "171077", ""),
    ("chicken", "cooked", "protein", "171477", "0.5 breast, bone and skin removed"),
    ("salmon", "raw", "protein", "175167", ""),
    ("salmon", "cooked", "protein", "175168", "3 oz"),
    ("egg", "raw", "protein", "171287", ""),
    ("egg", "cooked", "protein", "173424", "1 large"),
    ("tofu", "ready", "protein", "172475", "0.25 block"),
    ("rice", "raw", "carb", "169756", ""),
    ("rice", "cooked", "carb", "169757", "1 cup"),
    ("potato", "raw", "carb", "170026", ""),
    ("potato", "cooked", "carb", "170438", "1 potato (2-1/2\" dia, sphere)"),
    ("pasta", "raw", "carb", "168927", ""),
    ("pasta", "cooked", "carb", "168928", "1 cup spaghetti not packed"),
    ("oats", "raw", "carb", "173904", ""),
    ("oats", "cooked", "carb", "173905", "1 cup"),
    ("bread", "ready", "carb", "172688", "1 slice"),
    ("broccoli", "raw", "veg", "170379", ""),
    ("broccoli", "cooked", "veg", "169967", "0.5 cup, chopped"),
    ("spinach", "raw", "veg", "168462", ""),
    ("spinach", "cooked", "veg", "168463", "1 cup"),
    ("salad", "ready", "veg", "169249", "1 cup shredded"),
    ("green_beans", "raw", "veg", "169961", ""),
    ("green_beans", "cooked", "veg", "169141", "1 cup"),
    ("carrots", "raw", "veg", "170393", ""),
    ("carrots", "cooked", "veg", "170394", "0.5 cup slices"),
]

COLUMNS = [
    "key", "state", "category", "fdc_id", "description",
    "kcal_per_100g", "protein_g_per_100g", "carb_g_per_100g", "fat_g_per_100g",
    "portion_label", "portion_g",
]


def _read(zf: zipfile.ZipFile, name: str) -> csv.DictReader:
    member = next(m for m in zf.namelist() if m.endswith("/" + name))
    return csv.DictReader(io.TextIOWrapper(zf.open(member), encoding="utf-8"))


def _portion_label(row: dict[str, str]) -> str:
    amount = row["amount"].removesuffix(".0")
    text = " ".join(p for p in (row["modifier"], row["portion_description"]) if p)
    return f"{amount} {text}".strip()


def build(zip_bytes: bytes) -> list[dict[str, str]]:
    """Extract the curated foods' nutrients (per 100 g) and portion weights (g)."""
    ids = {f[3] for f in FOODS}
    with zipfile.ZipFile(io.BytesIO(zip_bytes)) as zf:
        desc = {r["fdc_id"]: r["description"] for r in _read(zf, "food.csv") if r["fdc_id"] in ids}
        wanted = set(NUTRIENT_IDS.values())
        nutr: dict[str, dict[str, str]] = {}
        for r in _read(zf, "food_nutrient.csv"):
            if r["fdc_id"] in ids and r["nutrient_id"] in wanted:
                nutr.setdefault(r["fdc_id"], {})[r["nutrient_id"]] = r["amount"]
        portions: dict[str, dict[str, str]] = {}
        for r in _read(zf, "food_portion.csv"):
            if r["fdc_id"] in ids:
                portions.setdefault(r["fdc_id"], {})[_portion_label(r)] = r["gram_weight"]

    rows = []
    for key, state, category, fdc_id, portion in FOODS:
        n = nutr[fdc_id]
        missing = set(NUTRIENT_IDS.values()) - set(n)
        if missing:
            raise SystemExit(f"fdc_id {fdc_id} is missing nutrients {missing}")
        portion_g = ""
        if portion:
            if portion not in portions.get(fdc_id, {}):
                raise SystemExit(
                    f"fdc_id {fdc_id}: portion {portion!r} not found; "
                    f"available: {sorted(portions.get(fdc_id, {}))}"
                )
            portion_g = portions[fdc_id][portion]
        rows.append(
            {
                "key": key, "state": state, "category": category, "fdc_id": fdc_id,
                "description": desc[fdc_id],
                "kcal_per_100g": n[NUTRIENT_IDS["kcal"]],
                "protein_g_per_100g": n[NUTRIENT_IDS["protein_g"]],
                "carb_g_per_100g": n[NUTRIENT_IDS["carb_g"]],
                "fat_g_per_100g": n[NUTRIENT_IDS["fat_g"]],
                "portion_label": portion, "portion_g": portion_g,
            }
        )
    return rows


def main(argv: list[str]) -> None:
    if len(argv) > 1:
        zip_bytes = Path(argv[1]).read_bytes()
    else:
        with urllib.request.urlopen(SR_LEGACY_URL, timeout=120) as resp:
            zip_bytes = resp.read()
    rows = build(zip_bytes)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with OUT_PATH.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} foods to {OUT_PATH}")


if __name__ == "__main__":
    main(sys.argv)
