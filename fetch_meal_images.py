"""Download one photo per dish from Wikipedia into static/meals/<dish-slug>.jpg
Run once from the NutriCare folder:   pip install requests pandas   then   python fetch_meal_images.py
chatbot.py automatically uses any file found in static/meals/ (it overrides the web-search photos).
Wikipedia images are mostly Creative-Commons: keep attribution if you publish the site publicly.
Dishes that are not found are listed at the end - drop your own <slug>.jpg into static/meals/ for those."""
import re, time
from pathlib import Path
import pandas as pd, requests

HERE = Path(__file__).resolve().parent
OUT = HERE / "static" / "meals"; OUT.mkdir(parents=True, exist_ok=True)
HEAD = {"User-Agent": "NutriCareSite/1.0 (student project; image fetch)"}

def slug(s): return re.sub(r"[^a-z0-9]+", "-", str(s).lower().split("/")[0]).strip("-")

# dish slug -> Wikipedia page titles to try (first one that has a photo wins)
WIKI = {"plain-dosa": ["Dosa"], "adai-dosa": ["Adai", "Dosa"], "ragi-dosa": ["Dosa"], "pesarattu": ["Pesarattu", "Dosa"],
 "rava-idli": ["Rava idli", "Idli"], "pongal": ["Pongal (dish)"], "tamarind-rice": ["Puliyogare"], "vegetable-pulao": ["Pilaf"],
 "vegetable-biryani": ["Biryani"], "chicken-biryani": ["Biryani"], "egg-biryani": ["Biryani"], "fish-curry": ["Fish curry"],
 "chicken-curry": ["Chicken curry"], "boiled-egg": ["Boiled egg", "Egg as food"], "fish-fry": ["Fish fry", "Fried fish"],
 "aloo-paratha": ["Aloo paratha", "Paratha"], "ragi-roti": ["Roti"], "chole-masala": ["Chana masala"], "rajma-masala": ["Rajma"],
 "paneer-butter-masala": ["Paneer tikka masala", "Paneer"], "vegetable-kurma": ["Korma"], "bhindi-masala": ["Okra"],
 "vegetable-khichdi": ["Khichdi"], "bonda": ["Aloo bonda", "Bonda"], "curd": ["Curd", "Yogurt"], "oats-porridge": ["Porridge"],
 "vegetable-pasta": ["Pasta"], "chicken-65": ["Chicken 65"], "poori": ["Puri (food)", "Puri"], "parotta": ["Parotta"],
 "mixed-dal": ["Dal"], "panchmel-dal": ["Dal"], "jeera-rice": ["Jeera rice", "Basmati"], "coconut-rice": ["Coconut rice"]}

def photo(title):
    r = requests.get("https://en.wikipedia.org/api/rest_v1/page/summary/" + title.replace(" ", "_"), headers=HEAD, timeout=30)
    if r.status_code != 200: return None
    j = r.json(); src = (j.get("originalimage") or j.get("thumbnail") or {}).get("source")
    if src and "/thumb/" not in src and j.get("thumbnail"): src = j["thumbnail"]["source"]  # prefer the smaller thumbnail
    return src

df = pd.read_csv(HERE / "nutricare_food_database_58_items.csv", sep=None, engine="python")
missing = []
for name in df["food_name"]:
    s = slug(name)
    if any((OUT / f"{s}.{e}").exists() for e in ("jpg", "jpeg", "png", "webp")): continue
    titles = WIKI.get(s) or [name.split("/")[0].strip().capitalize()]
    done = False
    for t in titles:
        try:
            u = photo(t)
            if u:
                data = requests.get(u, headers=HEAD, timeout=60).content
                (OUT / f"{s}.jpg").write_bytes(data); print("saved", s, "<-", t); done = True; break
        except Exception as e:
            print("  error", t, e)
        time.sleep(0.3)
    if not done: missing.append(s); print("no photo for", s)
print("\nDone. Missing:", ", ".join(missing) or "none")