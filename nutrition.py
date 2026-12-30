"""
NutriCare 800-food nutrition database builder
Downloads:
  1) IFCT 2017-derived Indian food composition data
  2) USDA FoodData Central SR Legacy-derived food data

Output: NutriCare_800_foods_per_100g.csv

All nutrient values are kept on a per-100-g basis. This is the safest
common basis for later portion calculations. Prepared dishes should not
be treated as equivalent to raw ingredients.
"""

import pandas as pd
import requests
from io import BytesIO
from pathlib import Path

IFCT_URL = (
    "https://raw.githubusercontent.com/krishnabhat/"
    "indian-food-nutrition-mcp/main/data/ifct-compositions.csv"
)
USDA_URL = (
    "https://raw.githubusercontent.com/krishnabhat/"
    "indian-food-nutrition-mcp/main/data/usda-foods.csv"
)

OUTPUT = Path("NutriCare_800_foods_per_100g.csv")


def download_csv(url):
    response = requests.get(url, timeout=90)
    response.raise_for_status()
    return pd.read_csv(BytesIO(response.content), low_memory=False)


def number(series):
    return pd.to_numeric(series, errors="coerce")


def build_database():
    print("Downloading IFCT and USDA source datasets...")
    ifct = download_csv(IFCT_URL)
    usda = download_csv(USDA_URL)

    # IFCT 2017-derived data: nutrient values are per 100 g edible portion.
    indian = pd.DataFrame({
        "food_name": ifct["name"],
        "cuisine_region": "Indian food composition",
        "vegetarian_status": ifct.get("tags", pd.Series(index=ifct.index, dtype="object"))
            .fillna("").astype(str).str.contains("vegetarian", case=False).map(
                {True: "Vegetarian / check source tags", False: "Not classified"}
            ),
        "meal_category": "Ingredient / general food",
        "serving_size": "100 g (reference basis)",
        "serving_weight_g": 100,
        "calories_kcal": number(ifct["enerc"]) / 4.184,
        "protein_g": number(ifct["protcnt"]),
        "carbohydrates_g": number(ifct["choavldf"]),
        "fat_g": number(ifct["fatce"]),
        "nutrition_basis": "Per 100 g edible portion",
        "source_name": "ICMR-NIN Indian Food Composition Tables 2017 (IFCT), via IFCT 2017 data extract",
        "source_id": ifct["code"].astype(str),
        "source_url": "https://www.nin.res.in/ebooks/IFCT2017.pdf",
        "nutrition_data_status": "Source-derived; ingredient data, not cooked-recipe data",
    })

    for col in ["calories_kcal", "protein_g", "carbohydrates_g", "fat_g"]:
        indian[col] = number(indian[col])

    indian = indian.dropna(subset=[
        "food_name", "calories_kcal", "protein_g", "carbohydrates_g", "fat_g"
    ])
    indian = indian[indian["food_name"].astype(str).str.strip().ne("")]
    indian = indian.drop_duplicates(subset=["food_name"], keep="first")

    # USDA FoodData Central SR Legacy extract. Values are standardized per 100 g.
    us = pd.DataFrame({
        "food_name": usda["name"],
        "cuisine_region": "International / general",
        "vegetarian_status": "Not classified — check ingredients",
        "meal_category": "Ingredient / general food",
        "serving_size": "100 g (reference basis)",
        "serving_weight_g": 100,
        "calories_kcal": number(usda["cal"]),
        "protein_g": number(usda["protein_g"]),
        "carbohydrates_g": number(usda["carb_g"]),
        "fat_g": number(usda["fat_g"]),
        "nutrition_basis": "Per 100 g reference basis",
        "source_name": "USDA FoodData Central — SR Legacy",
        "source_id": usda["code"].astype(str),
        "source_url": "https://fdc.nal.usda.gov/",
        "nutrition_data_status": "USDA source-derived; branded or prepared items may be recipe-specific",
    })

    for col in ["calories_kcal", "protein_g", "carbohydrates_g", "fat_g"]:
        us[col] = number(us[col])

    us = us.dropna(subset=[
        "food_name", "calories_kcal", "protein_g", "carbohydrates_g", "fat_g"
    ])
    us = us[us["food_name"].astype(str).str.strip().ne("")]
    us = us.drop_duplicates(subset=["food_name"], keep="first")

    # Prioritize the full Indian IFCT set, then add USDA records until exactly 800.
    indian["record_group"] = "Indian IFCT ingredient"
    us["record_group"] = "USDA general/international food"

    remaining = max(0, 800 - len(indian))
    if len(indian) > 800:
        indian = indian.head(800)
        remaining = 0

    us = us[~us["food_name"].isin(indian["food_name"])].head(remaining)
    final = pd.concat([indian, us], ignore_index=True)

    # Do not fabricate missing records if the certified-source extracts do not supply 800.
    if len(final) < 800:
        raise RuntimeError(
            f"Only {len(final)} complete source records were available. "
            "No values were invented. Check source files or add another documented source."
        )

    final.insert(0, "food_id", [f"NC{i:04d}" for i in range(1, len(final) + 1)])
    final = final[[
        "food_id", "food_name", "cuisine_region", "vegetarian_status",
        "meal_category", "serving_size", "serving_weight_g",
        "calories_kcal", "protein_g", "carbohydrates_g", "fat_g",
        "nutrition_basis", "source_name", "source_id", "source_url",
        "nutrition_data_status", "record_group"
    ]]

    final.to_csv(OUTPUT, index=False, encoding="utf-8-sig")
    print(f"Saved {len(final)} rows to: {OUTPUT.resolve()}")
    print(final["record_group"].value_counts().to_string())
    print("\nNutrients are per 100 g. Do not interpret ingredient values as cooked meal values.")


if __name__ == "__main__":
    build_database()
