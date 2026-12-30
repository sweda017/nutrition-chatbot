"""NutriCare website - Flask app (Home, Nutrition, BMI Calculator, Meals + AI chatbot that works as a personal nutrition consultant).
Run:  pip install flask pandas python-dotenv groq openai
      python chatbot.py   ->  open http://127.0.0.1:5000
Keep nutricare_food_database_58_items.csv and your .env (GROQ_API_KEY / OPENROUTER_API_KEY) in the same folder."""
import os, re, json, random
from pathlib import Path
import pandas as pd
from dotenv import load_dotenv
from flask import Flask, jsonify, render_template_string, request

load_dotenv()
APP_DIR = Path(__file__).resolve().parent
CSV_FILE = "nutricare_food_database_58_items.csv"
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL = os.getenv("GROQ_MODEL", "openai/gpt-oss-120b").strip()
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "").strip()
OPENROUTER_MODEL = os.getenv("OPENROUTER_MODEL", "openrouter/free").strip()
DEFAULT_BANNER = 1  # choose 1, 2 or 3 (preview any with  /?banner=2 )

app = Flask(__name__)

# ------------------------------------------------------------------ DATA
def load_db():
    p = APP_DIR / CSV_FILE
    if not p.exists():
        return pd.DataFrame()
    d = pd.read_csv(p, sep=None, engine="python")  # auto-detects tab / comma
    d.columns = [c.strip().lower() for c in d.columns]
    for c in ["calories_kcal", "protein_g", "carbohydrates_g", "fat_g", "serving_weight_g"]:
        d[c] = pd.to_numeric(d.get(c), errors="coerce")
    for c in ["food_name", "cuisine_region", "vegetarian_status", "meal_category", "serving_size", "nutrition_data_status", "source_name"]:
        d[c] = d.get(c, "").fillna("").astype(str)
    return d

df = load_db()

# ------------------------------------------------------------------ IMAGES
# Put your own photos in  static/meals/<dish-name>.jpg  (e.g. static/meals/masala-dosa.jpg)
# and they are used automatically. Otherwise a photo is fetched by the dish name.
STATIC_MEALS = APP_DIR / "static" / "meals"

def img(kw, n=1, w=640, h=480):
    return f"https://loremflickr.com/{w}/{h}/{kw}?lock={n}"  # replace with your own images anytime

def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", str(s).lower().split("/")[0]).strip("-")

# search tags per dish (2 tags = photo must match both)
MEAL_TAGS = {
 "idli": "idli", "rava-idli": "idli", "plain-dosa": "dosa", "masala-dosa": "masala,dosa", "poha": "poha",
 "sambar": "sambar", "panchmel-dal": "dal", "mixed-dal": "dal", "pongal": "pongal", "upma": "upma",
 "appam": "appam", "puttu": "puttu", "adai-dosa": "dosa", "ragi-dosa": "dosa", "onion-uttapam": "uttapam",
 "pesarattu": "dosa", "vegetable-pulao": "pulao", "lemon-rice": "lemon,rice", "tamarind-rice": "tamarind,rice",
 "curd-rice": "curd,rice", "coconut-rice": "coconut,rice", "jeera-rice": "jeera,rice",
 "vegetable-biryani": "biryani", "chicken-biryani": "chicken,biryani", "egg-biryani": "egg,biryani",
 "fish-curry": "fish,curry", "chicken-curry": "chicken,curry", "chicken-65": "fried,chicken",
 "boiled-egg": "boiled,egg", "omelette": "omelette", "fish-fry": "fried,fish", "chapati": "chapati",
 "poori": "poori", "parotta": "parotta", "aloo-paratha": "paratha", "ragi-roti": "roti",
 "chole-masala": "chole", "rajma-masala": "rajma", "palak-paneer": "palak,paneer",
 "paneer-butter-masala": "paneer,masala", "vegetable-kurma": "kurma", "aloo-gobi": "aloo,gobi",
 "bhindi-masala": "bhindi", "vegetable-khichdi": "khichdi", "samosa": "samosa", "medu-vada": "vada",
 "bonda": "bonda", "pakora": "pakora", "banana": "banana", "papaya": "papaya", "guava": "guava",
 "watermelon": "watermelon", "apple": "apple", "paneer": "paneer", "curd": "yogurt",
 "buttermilk": "buttermilk", "oats-porridge": "oatmeal", "vegetable-pasta": "pasta",
}

def local_img(folder, name, fallback):
    """Use your own photo static/<folder>/<slug>.jpg if it exists, otherwise the fallback URL."""
    sl = slug(name)
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (APP_DIR / "static" / folder / f"{sl}.{ext}").exists():
            return f"/static/{folder}/{sl}.{ext}"
    return fallback

# Explicit filenames for the nutrient cards. These match the supplied static/nutrients files.
NUTRIENT_IMAGE_FILES = {
    "protein": "protein",
    "carbohydrates": "carbohydrates",
    "healthy fats": "healthy_fats",
    "dietary fiber": "fiber",
    "vitamin a": "vitamin_a",
    "vitamin c": "vitamin_c",
    "vitamin e": "vitamin_e",
    "vitamin k": "vitamin_k",
    "folate (b9)": "folate",
    "iron": "iron",
    "calcium": "calcium",
    "potassium": "potassium",
    "magnesium": "magnesium",
}

def nutrient_img(name, fallback):
    """Return the matching local nutrient image, with a remote fallback if missing."""
    key = str(name).strip().lower()
    filename = NUTRIENT_IMAGE_FILES.get(key, slug(name))
    for ext in ("jpg", "jpeg", "png", "webp"):
        if (APP_DIR / "static" / "nutrients" / f"{filename}.{ext}").exists():
            return f"/static/nutrients/{filename}.{ext}"
    return fallback

def meal_img(name, n=1, w=600, h=400):
    # Try each name variant (e.g. "Rava idli / Semolina idli") before remote fallback.
    variants = [str(name).strip()] + [v.strip() for v in str(name).split("/")[1:]]
    for variant in variants:
        s = slug(variant)
        for ext in ("jpg", "jpeg", "png", "webp"):
            if (STATIC_MEALS / f"{s}.{ext}").exists():
                return f"/static/meals/{s}.{ext}"
    s = slug(str(name).split("/")[0])
    tags = MEAL_TAGS.get(s) or ",".join(re.sub(r"[^a-z ]", "", str(name).lower().split("/")[0]).split()[:2])
    tags = tags or "indian,food"
    return img(tags + ("/all" if "," in tags else ""), n, w, h)

EMOJI_RULES = [
 (r"chicken", "🍗"), (r"fish", "🐟"), (r"egg|omelette", "🍳"), (r"biryani|pulao|rice|khichdi", "🍚"),
 (r"dosa|uttapam|pesarattu|appam|adai", "🥞"), (r"idli", "🍘"), (r"chapati|roti|paratha|parotta|poori", "🫓"),
 (r"samosa|pakora|bonda|vada", "🥟"), (r"palak|masala|chole|rajma|curry|sambar|kurma|gobi|dal", "🍛"),
 (r"paneer", "🧀"), (r"curd|buttermilk", "🥛"), (r"banana", "🍌"), (r"papaya", "🍈"), (r"guava", "🍐"),
 (r"watermelon", "🍉"), (r"apple", "🍎"), (r"oats|porridge|poha|upma|pongal|puttu", "🥣"), (r"pasta", "🍝"),
]

def meal_emoji(name):
    low = str(name).lower()
    for pat, e in EMOJI_RULES:
        if re.search(pat, low):
            return e
    return "🍽️"

def meals_json():
    out = []
    for i, r in df.iterrows():
        row = r.astype(object).where(r.notna(), None).to_dict()
        row["img"] = meal_img(r.food_name, i + 1)
        row["emoji"] = meal_emoji(r.food_name)
        out.append(row)
    return out

FEATURED = ["Idli", "Masala dosa", "Chicken biryani", "Palak paneer", "Poha", "Samosa"]

def featured_meals():
    out = []
    if df.empty:
        return out
    for i, name in enumerate(FEATURED):
        m = df[df.food_name.str.lower() == name.lower()]
        if m.empty:
            continue
        r = m.iloc[0]
        out.append(dict(
            name=r.food_name.split("/")[0].strip(), region=r.cuisine_region, serving=r.serving_size,
            cat=r.meal_category.split("/")[0].strip(), veg=r.vegetarian_status.lower() == "vegetarian",
            kcal=0 if pd.isna(r.calories_kcal) else round(r.calories_kcal),
            protein=0 if pd.isna(r.protein_g) else round(r.protein_g, 1),
            img=meal_img(r.food_name, i + 100, 640, 420), emoji=meal_emoji(r.food_name)))
    return out

# ------------------------------------------------------------------ FOOD LOOKUP
STOP = {"what","is","are","the","for","how","many","much","does","have","with","about","tell","me","please","can","you","give","some","food","foods"}

def stem(w):
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w

def toks(s):
    return [stem(w) for w in re.findall(r"[a-z0-9]+", str(s).lower())]

FOOD_VARIANTS = []  # (row position, frozenset of tokens) - one entry per name variant ("Rava idli / Semolina idli")
if not df.empty:
    for pos, nm in enumerate(df.food_name):
        for v in nm.split("/"):
            t = frozenset(toks(v)) - {"and"}
            if t:
                FOOD_VARIANTS.append((pos, t))

def find_foods(q, limit=4):
    """Foods whose whole name appears in the question (most specific name wins: 'curd rice' beats 'curd')."""
    qt = set(toks(q))
    hit = {}
    for pos, t in FOOD_VARIANTS:
        if t <= qt and (pos not in hit or len(t) > len(hit[pos])):
            hit[pos] = t
    keep = [p for p, t in hit.items() if not any(t < t2 for p2, t2 in hit.items() if p2 != p)]
    return keep[:limit]

def fmt_food(r):
    return (f"Food: {r.food_name}\nCuisine: {r.cuisine_region}\nDiet: {r.vegetarian_status}\nMeal: {r.meal_category}\n"
            f"Serving: {r.serving_size}\nWeight: {r.serving_weight_g} g\nCalories: {r.calories_kcal} kcal\nProtein: {r.protein_g} g\n"
            f"Carbohydrates: {r.carbohydrates_g} g\nFat: {r.fat_g} g\nData status: {r.nutrition_data_status}\nSource: {r.source_name}\n")

def get_food_context(q):
    if df.empty:
        return "The food database is currently unavailable."
    pos = find_foods(q)
    kws = [w for w in re.findall(r"[a-zA-Z]+", q.lower()) if len(w) > 2 and w not in STOP]
    if kws:
        text = df[["food_name", "cuisine_region", "meal_category"]].agg(" ".join, axis=1).str.lower()
        score = text.apply(lambda t: sum(w in t for w in kws))
        extra = score[score > 0].sort_values(ascending=False).index.tolist()
        pos += [p for p in extra if p not in pos]
    return "\n".join(fmt_food(df.iloc[p]) for p in pos[:8])

# ------------------------------------------------------------------ GREETINGS / HELP
GREET_VOCAB = set("""hi hii hiii hello helo hey heyy hola namaste vanakkam yo sup good morning afternoon evening night how are you r u
doing today there nutricare bot assistant friend buddy bro dear so much a lot very thank thanks thx tysm bye goodbye see take care again
whats what s up it going hows greetings ok okay cool nice great awesome fine well and i am im pleased to meet""".split())

def greeting_reply(q):
    words = re.findall(r"[a-z]+", q.lower().replace("'", " "))
    if not words or len(words) > 9 or any(w not in GREET_VOCAB for w in words):
        return None
    low = " ".join(words)
    if re.search(r"\b(bye|goodbye|see you|take care)\b", low):
        return "Goodbye! 👋 Stay healthy and come back anytime you have a nutrition question."
    parts = []
    m = re.search(r"good (morning|afternoon|evening|night)", low)
    if m:
        parts.append({"morning": "Good morning! ☀️", "afternoon": "Good afternoon! 🌤️", "evening": "Good evening! 🌙", "night": "Good night! 🌙"}[m.group(1)])
    elif re.search(r"\b(hi+|hel+o+|hey+|hola|namaste|vanakkam|yo|greetings)\b", low):
        parts.append("Namaste! 🙏" if re.search(r"namaste|vanakkam", low) else "Hello! 👋")
    if re.search(r"\b(thanks?|thank|thx|tysm)\b", low):
        parts.append("You're welcome! 😊")
    if re.search(r"how (are|r) (you|u)|hows it going|how do you do|whats up|what s up|\bsup\b", low):
        parts.append("I'm doing great, thank you for asking!")
    if not parts:
        parts.append("😊")
    return " ".join(parts) + " How can I help you with nutrition today? You can ask me about foods, calories, vitamins, or say “suggest something for dinner” and I'll ask a few quick questions to personalise it."

HELP_RE = re.compile(r"\b(what can you do|what do you do|who are you|how can you help( me)?|your features|what are your features)\b|^\s*help\s*[!?.]*\s*$")
HELP_TEXT = ("I'm **NutriCare**, your AI nutrition assistant 🥗. I can:\n"
             "• Answer any question about food, nutrition, vitamins, minerals, diets and healthy eating\n"
             "• Look up calories, protein, carbs and fat in our food database\n"
             "• Open the **BMI calculator** – say “calculate my BMI, I'm 70 kg and 175 cm”\n"
             "• Open **Daily Nutrition** – say “how many calories should I eat?”\n"
             "• Be your **personal consultant** – say “suggest something for dinner”, “weekly meal plan” or “give me a workout plan”; I'll ask a few quick questions first (you can skip any)\n"
             "• Open the **Food Calculator** – say “nutrition of 150 g paneer”")

# ------------------------------------------------------------------ ACTIONS (pop-up tools)
def bmi_cat(b):
    return "Underweight" if b < 18.5 else "Normal" if b < 25 else "Overweight" if b < 30 else "Obesity range"

def parse_numbers(q):
    low = q.lower()
    out = {}
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:kgs?|kilos?|kilograms?)\b", low)
    if m:
        out["weight"] = float(m.group(1))
    else:
        m = re.search(r"(\d+(?:\.\d+)?)\s*(?:lbs?|pounds?)\b", low)
        if m:
            out["weight"] = round(float(m.group(1)) * 0.4536, 1)
        else:
            m = re.search(r"\b(?:weigh|weighs|weight(?: is| of)?)\s*:?\s*(\d{2,3}(?:\.\d+)?)\b", low)
            if m:
                out["weight"] = float(m.group(1))
    m = re.search(r"(\d+(?:\.\d+)?)\s*cm\b", low)
    if m:
        out["height"] = float(m.group(1))
    else:
        m = re.search(r"\b(\d)\s*(?:'|ft|feet|foot)\s*(\d{1,2})?\s*(?:in|inch|inches|\")?", low)
        if m:
            out["height"] = round(int(m.group(1)) * 30.48 + int(m.group(2) or 0) * 2.54)
        else:
            m = re.search(r"\b([12](?:\.\d+)?)\s*(?:m|meters?|metres?)\b", low)
            if m and 1.0 <= float(m.group(1)) <= 2.5:
                out["height"] = round(float(m.group(1)) * 100)
            else:
                m = re.search(r"\bheight(?: is| of)?\s*:?\s*(\d{3})\b", low)
                if m:
                    out["height"] = float(m.group(1))
    m = re.search(r"(\d{1,3})\s*(?:years?|yrs?|yo|y/o)\b", low) or re.search(r"\bage(?: is| of)?\s*:?\s*(\d{1,3})\b", low)
    if m:
        out["age"] = int(m.group(1))
    if re.search(r"\b(female|woman|girl|lady)\b", low):
        out["sex"] = "female"
    elif re.search(r"\b(male|man|boy|guy)\b", low):
        out["sex"] = "male"
    if re.search(r"\b(lose|loss|reduce|slim|cut)\b", low):
        out["goal"] = "loss"
    elif re.search(r"\b(gain|bulk)\b", low):
        out["goal"] = "gain"
    return out

def region_of(r):
    return "South Indian" if re.search("south", r, re.I) else "North Indian" if re.search("north", r, re.I) else "West Indian" if re.search("west", r, re.I) else "Other"

def filter_meals(diet="Any", cat="Any", reg="Any"):
    out = []
    for r in df.itertuples():
        veg = r.vegetarian_status.lower() == "vegetarian"
        c = cat.lower()[:-1] if cat.lower().endswith("s") else cat.lower()
        if (diet == "Any" or (diet == "Vegetarian") == veg) and (cat == "Any" or c in r.meal_category.lower()) and (reg == "Any" or region_of(r.cuisine_region) == reg):
            out.append(r.food_name.split("/")[0].strip())
    return out

NUTRIENT_FOCUS = re.compile(r"\b(rich in|high in|low in|source of|sources of|iron|calcium|protein|vitamin|fibre|fiber|zinc|magnesium|omega|potassium|diabetes|diabetic|cholesterol|thyroid|pcos|bp|pressure)\b")
FOOD_CTX = re.compile(r"\b(food|foods|meal|meals|dish|dishes|eat|breakfast|lunch|dinner|snack|snacks|fruit|fruits|veg|vegetarian|non[- ]?veg|south indian|north indian|west indian)\b")
REC_RE = re.compile(r"\b(recommend\w*|suggest\w*|ideas?|options?|show|give|list|what should i eat|what to eat|something to eat|what can i eat|meal plan\w*)\b")

def detect_action(q):
    """Returns {answer, action:{tool, prefill}} when the message asks for one of the site's tools."""
    low = q.lower()
    nums = parse_numbers(q)
    explain = re.search(r"\b(what is|what's|whats|define|explain|meaning of|tell me about|difference between|why)\b", low)
    calc_verb = re.search(r"\b(calculate|calculator|calc|compute|check|find|work out|open|use|tool|measure|estimate|planner|my)\b", low)

    # 1) food nutrition calculator: "nutrition of 150 g paneer"
    foods = find_foods(q, 1)
    gm = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|gm|gms|grams?)\b", low)
    if (foods and gm) or re.search(r"\b(food|nutrition|calorie) calculator\b", low):
        pre = {}
        txt = "I've opened the **Food Nutrition Calculator** – pick a food and quantity, then press Calculate."
        if foods:
            r = df.iloc[foods[0]]
            pre["food"] = r.food_name
            pre["grams"] = float(gm.group(1)) if gm else 100
            if pd.notna(r.serving_weight_g) and r.serving_weight_g:
                k = pre["grams"] / r.serving_weight_g
                txt = (f"**{pre['grams']:g} g of {r.food_name}** gives about **{r.calories_kcal*k:.0f} kcal**, {r.protein_g*k:.1f} g protein, "
                       f"{r.carbohydrates_g*k:.1f} g carbs and {r.fat_g*k:.1f} g fat.\n\nI've opened the calculator so you can try other foods or quantities.")
        return dict(answer=txt, action=dict(tool="food", prefill=pre))

    # 2) daily calories / nutrition planner
    if re.search(r"\b(daily (calorie|calories|nutrition|intake|requirement|needs)|calorie (needs|requirement|intake|calculator|target|planner)|tdee|bmr|maintenance calories|calories (should|do|must) i (eat|need|take|consume)|how many calories (should|do|must) i|calories do i need)\b", low):
        return dict(answer="I've opened the **Daily Nutrition Planner**. Enter your height, weight, age, activity and goal to see your calorie and macro targets. These are general estimates, not a medical diet plan.",
                    action=dict(tool="daily", prefill=nums))

    # 3) BMI calculator
    if re.search(r"\b(bmi|body mass index)\b", low) or re.search(r"\bam i (over ?weight|under ?weight|obese|fat|thin)\b", low):
        if explain and not calc_verb and not ("weight" in nums and "height" in nums):
            return None  # a pure "what is BMI?" question is answered by the AI
        if "weight" in nums and "height" in nums:
            b = nums["weight"] / ((nums["height"] / 100) ** 2)
            txt = (f"Your BMI is **{b:.1f}** – **{bmi_cat(b)}** (healthy range is 18.5–24.9).\n\n"
                   "I've opened the BMI calculator with your numbers so you can see your calorie targets too. BMI is a screening measure, not a diagnosis.")
        else:
            txt = "Sure! I've opened the **BMI Calculator**. Enter your height and weight and press Calculate."
        return dict(answer=txt, action=dict(tool="bmi", prefill=nums))

    return None

# ------------------------------------------------------------------ DIRECT DATABASE ANSWERS
DATA_RE = re.compile(r"\b(calorie|calories|kcal|protein|carb|carbs|carbohydrate|carbohydrates|fat|fats|nutrition|nutritional|nutrients?|macros?|energy)\b")
COMPLEX_RE = re.compile(r"\b(better|healthier|should|why|good for|bad for|safe|diabet\w*|bp|cholesterol|thyroid|pregnan\w*|lose|loss|gain|benefits?|how to|can i|replace|instead)\b")

def format_foods(positions, q=""):
    qty = [float(x) for x in re.findall(r"(?<![\d.])(\d{1,2}(?:\.\d+)?)(?!\s*(?:g|gm|gms|gram|grams|kg|cm|kcal|%|\d))\b", q.lower())]
    mult = qty[0] if len(positions) == 1 and len(qty) == 1 and 0 < qty[0] <= 20 else 1
    lines = []
    for p in positions:
        r = df.iloc[p]
        if pd.isna(r.calories_kcal):
            continue
        l = f"**{r.food_name}** ({r.cuisine_region} · {r.meal_category})\nServing: {r.serving_size}\n"
        if mult != 1:
            l += f"{mult:g} servings: "
        l += f"🔥 {r.calories_kcal*mult:.0f} kcal · Protein {r.protein_g*mult:.1f} g · Carbs {r.carbohydrates_g*mult:.1f} g · Fat {r.fat_g*mult:.1f} g"
        if pd.notna(r.serving_weight_g) and r.serving_weight_g:
            k = 100 / r.serving_weight_g
            l += f"\nPer 100 g: {r.calories_kcal*k:.0f} kcal · P {r.protein_g*k:.1f} g · C {r.carbohydrates_g*k:.1f} g · F {r.fat_g*k:.1f} g"
        lines.append(l)
    if not lines:
        return None
    r0 = df.iloc[positions[0]]
    return "\n\n".join(lines) + f"\n\nFrom the NutriCare food database ({r0.nutrition_data_status or 'source data'}; source: {r0.source_name}). Values depend on recipe and portion size."

def direct_db_answer(q):
    low = q.lower()
    foods = find_foods(q)
    if not foods or not DATA_RE.search(low) or COMPLEX_RE.search(low) or len(low.split()) > 16:
        return None
    return format_foods(foods, q)

# ------------------------------------------------------------------ NUTRITION TOPIC CHECK (used when no AI key is available)
NUTRITION_KEYWORDS = ["food","nutri","calori","protein","carb","fat","fiber","fibre","vitamin","mineral","diet","meal","breakfast","lunch","dinner","snack","fruit","vegetable","veggie","weight","bmi","healthy","health","hydrat","water","sugar","iron","calcium","magnesium","zinc","potassium","sodium","salt","cholesterol","vegetarian","vegan","eating","eat","drink","juice","milk","curd","paneer","egg","chicken","fish","meat","rice","roti","chapati","dal","lentil","bean","nut","almond","oil","ghee","butter","millet","oats","probiotic","gut","digest","metabol","immun","anemia","anaemia","diabet","thyroid","pcos","obes","fasting","keto","supplement","omega","antioxidant","recipe","cook","hungry","appetite","bloat","constipat","muscle","exercise","workout","gym","fitness","pregnan","kids"]
KW_RE = re.compile(r"\b(" + "|".join(map(re.escape, NUTRITION_KEYWORDS)) + ")")

def is_nutrition_related(q):
    return bool(KW_RE.search(q.lower())) or bool(find_foods(q))

LOCAL = {
 "vitamin d": "**Vitamin D** helps the body absorb calcium and supports bone and muscle health. The body can produce it after exposure to sunlight. Food sources include fatty fish, egg yolks and fortified foods.",
 "vitamin c": "**Vitamin C** is an antioxidant that supports immune function, collagen formation and wound healing. Sources include guava, amla, oranges, lemon and capsicum.",
 "vitamin b12": "**Vitamin B12** supports nerves and red blood cell formation. It is found in milk, curd, eggs, fish and meat; vegans usually need fortified foods or a doctor-advised supplement.",
 "protein": "**Protein** helps build and repair muscles and body tissues. Sources include lentils, beans, milk, curd, paneer, eggs, fish, chicken, nuts and soy foods.",
 "fiber": "**Dietary fibre** supports digestion and bowel regularity. It is found in vegetables, fruits, whole grains, beans, lentils, seeds and nuts.",
 "fibre": "**Dietary fibre** supports digestion and bowel regularity. It is found in vegetables, fruits, whole grains, beans, lentils, seeds and nuts.",
 "calcium": "**Calcium** is important for bones, teeth, muscles and nerve function. Sources include milk, curd, paneer, ragi, some leafy greens and calcium-fortified foods.",
 "iron": "**Iron** helps the body make haemoglobin, which carries oxygen in the blood. Food sources include lentils, beans, leafy greens, meat and fortified foods. Vitamin C can help the body absorb plant-based iron.",
 "carb": "**Carbohydrates** are the body's main fuel. Prefer whole grains, millets, fruits, vegetables and pulses over refined sugar and white flour.",
 "fat": "**Fats** supply energy and help absorb vitamins A, D, E and K. Prefer nuts, seeds, olive/groundnut oil and fish; limit deep-fried and ultra-processed foods.",
 "water": "Most adults do well with about 2–3 litres of fluids a day, more in hot weather or with exercise. Water, buttermilk, coconut water and fruit-rich foods all count.",
 "bmi": "BMI is weight in kilograms divided by height in metres squared. Say “calculate my BMI” and I'll open the calculator for you.",
 "calorie": "Calories measure the energy supplied by food. Your needs depend on age, height, weight, sex, activity and goals. Say “how many calories should I eat?” and I'll open the Daily Nutrition planner.",
 "weight loss": "For gradual weight management, focus on balanced meals, adequate protein, vegetables, fibre, portion awareness and regular physical activity. Avoid extreme diets.",
 "lose weight": "For gradual weight management, focus on balanced meals, adequate protein, vegetables, fibre, portion awareness and regular physical activity. Avoid extreme diets.",
 "gain weight": "Healthy weight gain generally involves regular balanced meals, adequate protein and nutrient-dense foods. A healthcare professional can help if weight gain is unexpected or difficult.",
 "weight gain": "Healthy weight gain generally involves regular balanced meals, adequate protein and nutrient-dense foods. A healthcare professional can help if weight gain is unexpected or difficult.",
}

def local_answer(q):
    low = q.lower()
    for k in sorted(LOCAL, key=len, reverse=True):
        if re.search(r"\b" + re.escape(k), low):
            return LOCAL[k]
    foods = find_foods(q)
    if foods:
        return "Here is what I found in the NutriCare database (the AI service is offline, so I can't give a detailed opinion right now):\n\n" + (format_foods(foods) or "")
    return None

SYSTEM_PROMPT = """
You are NutriCare, a friendly AI assistant inside the NutriCare nutrition website.

Scope: food and nutrition, Indian and international foods, calories, protein, carbohydrates, fats, vitamins and minerals,
healthy eating habits, vegetarian / non-vegetarian / vegan diets, weight management, hydration, food labels, cooking and meal
planning, fitness-related nutrition, BMI and general health education.

Rules:
- Answer every nutrition / food / diet / health-education question clearly and practically (Indian examples when relevant).
- If local food database records are supplied and relevant, use their values exactly and say they come from the NutriCare database.
- If the database does not contain the answer, answer from general nutrition knowledge and say it is general guidance (never invent database values).
- Do not diagnose conditions, prescribe medicine, or give personalised supplement doses. For symptoms, pregnancy, chronic illness,
  eating disorders or medical nutrition therapy, advise consulting a qualified healthcare professional.
- BMI and calorie numbers are general guidance estimates, not a medical diagnosis; say so whenever you discuss them.
- Personalised meal suggestions, meal plans, workout plans and weight-loss / muscle-gain advice are handled by a separate step-by-step consultation, so for such requests just invite the user to say e.g. "suggest something for dinner" or "give me a workout plan".
- Greetings and small talk are welcome - reply warmly and invite a nutrition question.
- The website itself opens a BMI calculator, daily-calorie planner, food-recommendation screen and food calculator when users ask for them,
  so never say you cannot do these.
- If the message is clearly NOT about food, nutrition, diet, health or fitness (e.g. politics, coding, maths, movies), reply with exactly
  the single word OFF_TOPIC and nothing else. Use the conversation history: short follow-ups to a nutrition discussion are on-topic.
- Style: friendly, concise (under about 180 words unless asked for detail), short paragraphs or "•" bullets. No markdown tables or headings. Use **bold** sparingly.
"""
OFF_TOPIC = ("Sorry! 😊 That question is outside my topic. I'm NutriCare, and I focus on food, nutrition, vitamins, "
             "minerals, healthy eating and weight management. Please ask me something related to nutrition.")
NO_AI = ("I couldn't reach the AI service just now, and I don't have this answer in my built-in knowledge. "
         "Please try again in a moment (site owner: check GROQ_API_KEY / OPENROUTER_API_KEY in the .env file).")

def call_groq(msgs, temp=0.5):
    from groq import Groq
    r = Groq(api_key=GROQ_API_KEY).chat.completions.create(model=GROQ_MODEL, messages=msgs, temperature=temp, max_tokens=1200, timeout=30)
    return r.choices[0].message.content.strip()

def call_openrouter(msgs, temp=0.5):
    from openai import OpenAI
    r = OpenAI(api_key=OPENROUTER_API_KEY, base_url="https://openrouter.ai/api/v1", timeout=40).chat.completions.create(
        model=OPENROUTER_MODEL, messages=msgs, temperature=temp, max_tokens=1200)
    return r.choices[0].message.content.strip()

def get_ai_reply(q, history, prof=None):
    """Local database + AI. Returns (answer, provider)."""
    ctx = get_food_context(q) or "No directly matching food records found."
    known = profile_summary(prof or {})
    msgs = [{"role": "system", "content": SYSTEM_PROMPT + (f"\nWhat the user already told you in this chat (respect it, never ask for it again): {known}" if known else "")}]
    msgs += [{"role": m["role"], "content": str(m.get("content", ""))[:1200]} for m in history if m.get("role") in ("user", "assistant")]
    msgs.append({"role": "user", "content": f"User message:\n{q}\n\nRelevant NutriCare food database records (may be empty or unrelated):\n{ctx}\n\n"
                 "Answer using the records when they are relevant; otherwise use general nutrition knowledge."})
    for key, fn, name in ((GROQ_API_KEY, call_groq, "Groq"), (OPENROUTER_API_KEY, call_openrouter, "OpenRouter backup")):
        if key:
            try:
                a = fn(msgs)
                if a:
                    return (OFF_TOPIC, "Not used") if a.strip().upper().startswith("OFF_TOPIC") else (a, name)
            except Exception as e:  # try the next provider
                print(f"[{name}] error: {e}")
    # no AI available -> built-in knowledge
    if not is_nutrition_related(q):
        return OFF_TOPIC, "Built-in"
    return (local_answer(q) or NO_AI), "Local fallback"

# ------------------------------------------------------------------ PERSONAL NUTRITION CONSULTANT
# The profile (what we know about the user) lives in the browser's sessionStorage for the current chat and is sent with every message,
# so the server stays stateless. The AI decides what is still missing and what to ask next; plain Python rules guard the important
# parts (never repeat a question, always ask about allergies before a plan, recommendations come only from the food database)
# and also run the whole conversation when no AI key is available.
FIELDS = {  # field: (default question, quick-reply chips)
 "meal_type": ("Which meal is this for?", ["Breakfast", "Lunch", "Dinner", "Snack"]),
 "diet": ("Do you prefer vegetarian or non-vegetarian food?", ["Vegetarian", "Non-Vegetarian", "Vegan"]),
 "style": ("Would you like something light or filling?", ["Light", "Filling"]),
 "cuisine": ("South Indian, North Indian or any cuisine?", ["South Indian", "North Indian", "Any cuisine"]),
 "avoid": ("Any ingredients you want to avoid, or any food allergies?", ["Nothing to avoid"]),
 "allergies": ("Before I plan your meals: do you have any food allergies, medical restrictions (like diabetes or high BP) or ingredients to avoid?", ["No allergies"]),
 "goal": ("What is your main goal: weight loss, building muscle / gaining weight, or staying fit?", ["Weight loss", "Build muscle", "Stay fit"]),
 "level": ("How would you describe your fitness level?", ["Beginner", "Intermediate", "Advanced"]),
 "place": ("Where will you work out?", ["Home", "Gym", "Outdoors"]),
 "schedule": ("How many days a week, and how many minutes per session, can you give?", ["3 days, 30 min", "4 days, 45 min", "5 days, 60 min"]),
 "limits": ("Any injuries, joint or back problems, or health conditions I should plan around?", ["None"]),
 "activity": ("How active are you in daily life?", ["Mostly sitting", "Lightly active", "Moderately active", "Very active"]),
 "body": ("Optional: share your age, sex, height and weight (like “25 years, male, 170 cm, 65 kg”) so I can estimate your calories.", []),
}
ENUM = {"diet": ("Vegetarian", "Non-Vegetarian", "Vegan"), "meal_type": ("Breakfast", "Lunch", "Dinner", "Snack"), "style": ("Light", "Filling"),
        "cuisine": ("South Indian", "North Indian", "West Indian", "Any"), "goal": ("loss", "gain", "maintain"), "sex": ("male", "female"),
        "activity": ("sedentary", "light", "moderate", "very", "extra"),
        "level": ("Beginner", "Intermediate", "Advanced"), "place": ("Home", "Gym", "Outdoor")}
NUM = {"age": (5, 110), "height_cm": (80, 250), "weight_kg": (20, 300), "days": (1, 7), "minutes": (10, 180)}
ACTF = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55, "very": 1.725, "extra": 1.9}
SHARE = {"Breakfast": .25, "Lunch": .35, "Snack": .10, "Dinner": .30}  # share of the daily calories per meal
REQ = {"meal": ("meal_type", "diet", "avoid"), "plan": ("diet", "allergies", "goal"),
       "workout": ("goal", "level", "limits"), "advice": ("goal", "limits")}  # must be answered (or skipped) before recommending
# the database has no ingredient column, so ingredients are matched against dish names
AVOID = {"egg": "egg|omelette", "fish": "fish|prawn|seafood", "dairy": "curd|paneer|buttermilk|milk|ghee|butter|raita|lassi|cheese", "gluten": "chapati|roti|poori|parotta|paratha|pasta|samosa|upma|rava|bread|naan|semolina",
         "nuts": "almond|cashew|peanut|nut|walnut|pista", "peanut": "peanut", "soy": "soy|tofu", "shellfish": "prawn|shrimp|crab", "coconut": "coconut", "onion": "onion", "garlic": "garlic",
         "chicken": "chicken", "mutton": "mutton|lamb", "meat": "chicken|mutton|lamb|beef|pork|meat", "potato": "potato|aloo", "mushroom": "mushroom", "rice": "rice|biryani|pulao|khichdi"}
SYN = {"eggs": "egg", "milk": "dairy", "lactose": "dairy", "curd": "dairy", "wheat": "gluten", "prawn": "shellfish", "prawns": "shellfish", "seafood": "fish", "peanuts": "peanut",
       "tree nuts": "nuts", "beef": "meat", "pork": "meat", "potatoes": "potato"}
COND_RE = re.compile(r"diabet|\bbp\b|pressure|cholesterol|thyroid|pcos|kidney|pregnan|heart|gout|celiac")
MEALWORD = re.compile(r"\b(breakfast|lunch|dinner|snacks?)\b")
PLAN_RE = re.compile(r"\b(meal|diet|food|eating) plan|\bplan (my|a|the) (meals?|diet|day)|\b(weekly|daily|full[- ]day|one[- ]day|7[- ]day) (meal|diet)")
START_RE = re.compile(r"what (should|can|do) i (eat|have)|what to (eat|have|cook)|i('m| am) hungry|(suggest|recommend)( me)?( something| a meal)|\bmeal (ideas|suggestions|recommendations)\b|\bfood recommendations?\b")
WORKOUT_RE = re.compile(r"\b(work ?outs?|exercises?|gym|training|routine|cardio|yoga|fitness plan|physical activity)\b")
GUIDE_RE = re.compile(r"\b(lose|reduce|burn|cut) (my )?(weight|fat|belly)|\b(gain|put on|build) (weight|muscle|mass)|how (can|do|to) i (lose|gain|get fit|get slim)|\bdiet (for|to)\b|tips (for|to) (lose|gain)")
EXPLAIN_RE = re.compile(r"\b(what is|what's|whats|define|explain|meaning of|benefits? of|why|difference between)\b")
WEEK_RE = re.compile(r"\b(week|weekly|7[- ]day|seven[- ]day)\b")
LIMIT_RE = re.compile(r"injur\w*|knee|back pain|shoulder|joint\w*|arthritis|asthma|slip disc|hernia|diabet\w*|\bbp\b|blood pressure|heart|thyroid|pcos|pregnan\w*|cholesterol")
MORE_RE = re.compile(r"\b(more|another|different|else|other)\b")
SKIP_RE = re.compile(r"\b(skip|pass|prefer not|rather not|not sure|no preference|doesn'?t matter|whatever|any|anything|don'?t (want|wish) to (say|answer|share))\b")
NO_RE = re.compile(r"^\s*(no|none|nothing|nope|nil|na|n/a|not really|no thanks?|no,? nothing|no allergies|no restrictions|nothing to avoid)[\s.!]*$")
AVOID_PAT = re.compile(r"(?:allergic to|allergy to|allergies to|avoid(?:ing)?|without|can'?t eat|cannot eat|don'?t eat|intolerant to)\s+([a-z ,&/']+)")
LACT_RE = re.compile(r"lactose|dairy[- ]free|gluten[- ]free|nut[- ]free|egg[- ]free")

def food_req(low):
    return bool(START_RE.search(low) or (REC_RE.search(low) and FOOD_CTX.search(low) and (MEALWORD.search(low) or not (NUTRIENT_FOCUS.search(low) or DATA_RE.search(low)))))

def intent_of(low):
    if PLAN_RE.search(low): return "plan"
    if food_req(low): return "meal"
    if WORKOUT_RE.search(low): return "workout"
    return "advice" if GUIDE_RE.search(low) else "meal"

def mtype(s):
    return s.title().rstrip("s")

def canon(t):
    t = re.sub(r"[^a-z ]", "", str(t).lower()).strip()
    t = SYN.get(t, SYN.get(t.rstrip("s"), t))
    return t.rstrip("s") if t.rstrip("s") in AVOID else t

def parse_list(t):
    t = re.sub(r"\b(i am|i'm|im|i|am|allergic|allergy|allergies|avoid|avoiding|without|no|not|cant eat|cannot eat|dont eat|dont like|dislike|intolerant|intolerance|to|also|please|my|the|any|some|food|foods|ingredients?|is|are|have|a|and)\b",
               ",", t.replace("'", ""))
    out = []
    for it in (x.strip() for x in re.split(r"[,&/;+]", t)):
        if not it or len(it) > 25:
            continue
        known = [w for w in it.split() if canon(w) in AVOID]
        out += [canon(w) for w in known] if len(it.split()) > 1 and known else [canon(it)]
    return list(dict.fromkeys(x for x in out if x))[:8]

def clean_updates(u):
    out = {}
    for k, v in (u if isinstance(u, dict) else {}).items():
        if k in ENUM:
            m = next((e for e in ENUM[k] if str(v).lower() == e.lower()), None)
            if m:
                out[k] = m
        elif k == "limits" and isinstance(v, list):
            out[k] = [str(x).strip().lower()[:80] for x in v if str(x).strip()][:6]
        elif k in ("avoid", "allergies") and isinstance(v, list):
            out[k] = [canon(x) for x in v if canon(x)][:8]
        elif k in NUM:
            try:
                x = float(v)
            except (TypeError, ValueError):
                continue
            if NUM[k][0] <= x <= NUM[k][1]:
                out[k] = int(x) if k in ("age", "days", "minutes") else x
    return out

def clean_profile(p):
    p = p if isinstance(p, dict) else {}
    out = clean_updates(p)
    iv = lambda x: max(0, min(99, int(x))) if isinstance(x, (int, float)) else 0
    out.update(_stage=p.get("_stage") if p.get("_stage") in ("asking", "done") else None, _intent=p.get("_intent") if p.get("_intent") in ("plan", "workout", "advice") else "meal", _days=7 if p.get("_days") == 7 else 1, _q=str(p.get("_q") or "")[:200],
               _pending=p.get("_pending") if p.get("_pending") in FIELDS else None, _n=iv(p.get("_n")), _round=iv(p.get("_round")),
               _seed=str(p.get("_seed") or random.random())[:12],
               _skip=[f for f in p["_skip"] if f in FIELDS] if isinstance(p.get("_skip"), list) else [],
               _tries={k: iv(v) for k, v in p["_tries"].items() if k in FIELDS} if isinstance(p.get("_tries"), dict) else {},
               _shown=[str(x)[:20] for x in p["_shown"]][-60:] if isinstance(p.get("_shown"), list) else [])
    return out

def remember(prof, nums):
    prof.update(clean_updates({{"weight": "weight_kg", "height": "height_cm"}.get(k, k): v for k, v in nums.items()}))

def answered(p, f):
    sk = p["_skip"]
    if f in ("avoid", "allergies"):  # one shared topic: "ingredients to avoid / allergies"
        return any(k in p or k in sk for k in ("avoid", "allergies"))
    if f == "schedule":
        return f in sk or "days" in p or "minutes" in p
    if f == "body":
        return f in sk or any(k in p for k in ("age", "height_cm", "weight_kg"))
    return f in p or f in sk

def needed(p):
    if p["_intent"] == "plan":
        return ["diet", "allergies", "goal", "cuisine", "body"]
    if p["_intent"] == "workout":
        return ["goal", "level", "place", "schedule", "limits"]
    if p["_intent"] == "advice":
        return ["goal", "diet", "activity", "limits"]
    return ["meal_type", "diet"] + ([] if p.get("meal_type") == "Snack" else ["style"]) + ["cuisine", "avoid"]

def profile_summary(p):
    return ", ".join(f"{k}: {v}" for k, v in p.items() if k[0] != "_" and v not in (None, "", []))

def rule_extract(q, prof):
    """Built-in understanding of an answer (used on its own when no AI is available, and as a safety net otherwise)."""
    low, pend = q.lower().strip(), prof["_pending"]
    u, nums = {}, parse_numbers(q)
    if re.search(r"non[- ]?veg", low): u["diet"] = "Non-Vegetarian"
    elif re.search(r"\bvegan\b", low): u["diet"] = "Vegan"
    elif re.search(r"\b(veg|vegetarian)\b", low): u["diet"] = "Vegetarian"
    m = MEALWORD.search(low)
    if m: u["meal_type"] = mtype(m.group(1))
    if re.search(r"\b(light|small|low[- ]?cal\w*)\b", low): u["style"] = "Light"
    elif re.search(r"\b(filling|heavy|hearty|full meal|big)\b", low): u["style"] = "Filling"
    m = re.search(r"\b(south|north|west)\b", low)
    if m: u["cuisine"] = f"{m.group(1).title()} Indian"
    elif pend == "cuisine" and re.search(r"\b(any|anything|all|no preference|mix)\b", low): u["cuisine"] = "Any"
    if re.search(r"\b(maintain|maintenance|stay(ing)? fit|fitness|toned?)\b", low) or (pend == "goal" and re.search(r"healthy|balanced|same|stay", low)): u["goal"] = "maintain"
    if re.search(r"muscle|strength|bulk", low): u["goal"] = "gain"
    if re.search(r"\b(beginner|new to|never|just start\w*)\b", low): u["level"] = "Beginner"
    elif re.search(r"\bintermediate\b", low): u["level"] = "Intermediate"
    elif re.search(r"\b(advanced|expert|experienced)\b", low): u["level"] = "Advanced"
    if re.search(r"\bgym\b", low): u["place"] = "Gym"
    elif re.search(r"\bhome\b", low): u["place"] = "Home"
    elif re.search(r"outdoor|\bpark\b|outside", low): u["place"] = "Outdoor"
    if prof["_intent"] == "workout" or pend == "schedule":
        m = re.search(r"(\d)\s*[- ]?(?:days?|x|times)", low)
        if m: u["days"] = int(m.group(1))
        m = re.search(r"(\d{2,3})\s*[- ]?(?:min|mins|minutes)", low)
        if m: u["minutes"] = int(m.group(1))
        m = re.search(r"(\d(?:\.\d)?)\s*(?:hours?|hrs?)\b", low)
        if m and "minutes" not in u: u["minutes"] = int(float(m.group(1)) * 60)
    for pat, a in ((r"sedentary|desk job|sitting", "sedentary"), (r"light(ly)? active", "light"), (r"moderate", "moderate"), (r"very active", "very"), (r"extra active|athlete", "extra")):
        if re.search(pat, low): u["activity"] = a; break
    for k, v in nums.items(): u[{"weight": "weight_kg", "height": "height_cm"}.get(k, k)] = v
    skipping = bool(pend and len(low.split()) <= 6 and SKIP_RE.search(low) and pend not in u)
    key = pend if pend in ("avoid", "allergies") else ("allergies" if re.search(r"allerg|intoleran", low) else "avoid")
    if pend in ("avoid", "allergies") and NO_RE.match(low):
        u[key] = []
    elif pend == "limits":
        if NO_RE.match(low): u["limits"] = []
        elif not skipping: u["limits"] = list(dict.fromkeys(LIMIT_RE.findall(low))) or [low[:80]]
    elif not skipping:
        mm, items = AVOID_PAT.search(low), []
        if mm: items = parse_list(mm.group(1))
        elif pend in ("avoid", "allergies"): items = parse_list(low)
        items += [canon(x.split("-")[0].replace("lactose", "dairy")) for x in LACT_RE.findall(low)]
        if items: u[key] = list(dict.fromkeys(items))
    if "limits" not in u and prof["_intent"] in ("workout", "advice"):
        if re.search(r"\b(no|without|nil|zero|none)\b[^.,]{0,20}(injur|pain|problem|condition|issue)", low): u["limits"] = []
        elif LIMIT_RE.search(low): u["limits"] = list(dict.fromkeys(LIMIT_RE.findall(low)))
    return clean_updates(u), ([pend] if skipping else [])

CONSULT_PROMPT = """You are NutriCare's personal nutrition consultant. Before recommending food you hold a short, friendly conversation to understand the person.
You receive JSON: request_type ("meal" = one meal suggestion, "plan" = a meal plan, "workout" = a workout plan, "advice" = personal weight/diet guidance), original_request, the profile collected so far, fields already skipped,
last_question_was_about, fields_still_unknown, recent_chat and user_message.
Profile fields: diet (Vegetarian|Non-Vegetarian|Vegan), meal_type (Breakfast|Lunch|Dinner|Snack), style (Light|Filling), cuisine (South Indian|North Indian|West Indian|Any),
avoid (list of ingredients to avoid), allergies (list of allergies/medical restrictions; [] means none), goal (loss|gain|maintain), age, sex (male|female), height_cm, weight_kg,
activity (sedentary|light|moderate|very|extra), level (Beginner|Intermediate|Advanced), place (Home|Gym|Outdoor), days (workout days per week), minutes (per session),
limits (list of injuries / health conditions to plan around; [] means none).
Reply with ONLY this JSON: {"updates":{},"skipped":[],"exit":false,"next":null,"question":"","options":[],"ack":""}
- updates: only fields the user actually stated in user_message (also corrections of earlier answers). "no"/"none" to avoid/allergies -> []. Never guess.
- skipped: fields the user declined to answer. Never put an answered field here.
- exit: true only if user_message is NOT an answer but a different topic or a general nutrition question.
- next: the ONE field from fields_still_unknown that is most useful to ask next given the request, or null if you already know enough to recommend.
  A "plan" needs diet, allergies/restrictions and goal. A "meal" needs meal_type, diet and avoid. A "workout" needs goal, level and limits (injuries/health), and is better with place and schedule (days and minutes). "advice" needs goal and limits, and is better with diet and activity. Ask only what is relevant; never ask what is already known or skipped.
- question: one short, warm question about "next" (no lists of questions). options: 2-4 short tappable answers. ack: one short friendly sentence reacting to what they just said (no advice, no food suggestions).
- Never diagnose or give medical advice. No text outside the JSON."""

def ai_text(msgs, temp=0.4, as_json=False):
    for key, fn, name in ((GROQ_API_KEY, call_groq, "Groq"), (OPENROUTER_API_KEY, call_openrouter, "OpenRouter backup")):
        if key:
            try:
                t = fn(msgs, temp)
                if as_json:
                    t = json.loads(re.search(r"\{.*\}", t, re.S).group(0))
                if t:
                    return t, name
            except Exception as e:
                print(f"[{name}] consultant error: {e}")
    return None, "NutriCare consultant"

def ai_json(msgs):
    return ai_text(msgs, 0.2, True)

def consult_msgs(q, prof, history):
    ctx = {"request_type": prof["_intent"], "profile": {k: v for k, v in prof.items() if k[0] != "_"}, "skipped": prof["_skip"], "last_question_was_about": prof["_pending"],
           "original_request": prof["_q"], "fields_still_unknown": [f for f in needed(prof) if not answered(prof, f)],
           "recent_chat": [f'{m.get("role")}: {str(m.get("content", ""))[:200]}' for m in history[-4:]], "user_message": q}
    return [{"role": "system", "content": CONSULT_PROMPT}, {"role": "user", "content": json.dumps(ctx, ensure_ascii=False)}]

def wants_consult(q, prof):
    low = q.lower()
    if PLAN_RE.search(low) or food_req(low):
        return True
    if (WORKOUT_RE.search(low) or GUIDE_RE.search(low)) and not EXPLAIN_RE.search(low):
        return True
    return prof["_stage"] == "done" and prof["_intent"] in ("meal", "plan") and bool(MORE_RE.search(low)) and (len(low.split()) <= 4 or bool(re.search(r"\b(options?|suggestions?|ideas?|dish(es)?|meals?|ones?)\b", low)))

def kcal_target(p):
    try:
        a, w, h, s = p["age"], p["weight_kg"], p["height_cm"], p["sex"]
    except KeyError:
        return None
    t = 10 * w + 6.25 * h - 5 * a + (5 if s == "male" else -161)
    t = t * ACTF.get(p.get("activity", "light"), 1.375) + {"loss": -500, "gain": 400}.get(p.get("goal"), 0)
    return int(round(max(t, 1500 if s == "male" else 1200) / 5) * 5)

def pick_meals(prof, cat, n, target=None):
    """Choose dishes from the food database that fit the profile. Different users (seed) and different rounds get different dishes."""
    bad = [AVOID.get(canon(a), re.escape(canon(a))) for a in prof.get("avoid", []) + prof.get("allergies", []) if canon(a) and not COND_RE.search(a)]
    if prof.get("diet") == "Vegan":
        bad += [AVOID["dairy"], AVOID["egg"]]
    def pool(cuisine):
        out = []
        for r in df.itertuples():
            nm, veg = r.food_name.lower(), r.vegetarian_status.lower() == "vegetarian"
            if pd.isna(r.calories_kcal) or (cat and cat.lower() not in r.meal_category.lower()): continue
            if prof.get("diet") in ("Vegetarian", "Vegan") and not veg: continue
            if cuisine and region_of(r.cuisine_region) != cuisine: continue
            if any(re.search(b, nm) for b in bad): continue
            out.append(r)
        return out
    cu = prof.get("cuisine") if prof.get("cuisine") not in (None, "Any") else None
    rows, wide = pool(cu), False
    if len(rows) < n and cu:
        rows, wide = pool(None), True
    rows = [r for r in rows if str(getattr(r, "food_id", r.Index)) not in prof["_shown"]] or rows  # prefer dishes not shown yet
    if prof.get("diet") == "Non-Vegetarian":
        nv = [r for r in rows if r.vegetarian_status.lower() != "vegetarian"]
        rows = nv if len(nv) >= n else rows
    style = prof.get("style") or {"loss": "Light", "gain": "Filling"}.get(prof.get("goal"))
    rows.sort(key=lambda r: r.calories_kcal)
    k = max(n, int(len(rows) * .6))
    rows = rows[:k] if style == "Light" else rows[-k:] if style == "Filling" else rows
    if target:
        rows = sorted(rows, key=lambda r: abs(r.calories_kcal - target))[:max(2 * n, 4)]
    rng = random.Random(f"{prof['_seed']}-{cat}-{prof['_round']}-{len(prof['_shown'])}")
    return rng.sample(rows, min(n, len(rows))), wide

def recommend(prof, lead=""):
    t, plan = kcal_target(prof), prof["_intent"] == "plan"
    lines, picked, wide, total = [], [], False, 0
    days = prof["_days"] if plan else 1
    for d in range(days):
        day = []
        for cat in (list(SHARE) if plan else [prof.get("meal_type") or ""]):
            rows, w = pick_meals(prof, cat, 1 if plan else 3, t * SHARE[cat] if t and cat in SHARE else None)
            wide |= w
            picked += rows
            prof["_shown"] += [str(getattr(r, "food_id", r.Index)) for r in rows]  # so the next slot / day picks a different dish
            for r in rows:
                total += r.calories_kcal
                name = r.food_name.split("/")[0].strip()
                if days > 1:
                    day.append(f"{cat} – {name} ({r.calories_kcal:.0f} kcal, {r.protein_g:.0f} g protein)")
                else:
                    lines.append(("" if not plan else f"**{cat}:** ") + ("• " if not plan else "") + f"**{name}** ({r.serving_size}) – {r.calories_kcal:.0f} kcal · "
                                 f"protein {r.protein_g:.1f} g · carbs {r.carbohydrates_g:.1f} g · fat {r.fat_g:.1f} g")
        if day:
            lines.append(f"**Day {d + 1}:** " + " · ".join(day))
    prof.update(_stage="done", _pending=None)
    if not picked:
        return dict(answer="I couldn't find dishes in the NutriCare database that match all of that. Try loosening something, for example the cuisine or the ingredients to avoid, and ask me again.", options=["Suggest something for dinner"])
    prof["_shown"] = prof["_shown"][-60:]
    who = " ".join(x for x in [str(prof.get("style") or "").lower(), (prof.get("diet") or "").lower(), prof.get("cuisine") if prof.get("cuisine") != "Any" else "", "" if plan else (prof.get("meal_type") or "meal").lower()] if x)
    head = (f"Here is a {'7-day' if days > 1 else 'one-day'} meal plan for you ({who or 'balanced'}):" if plan else f"Here are my {who} picks for you:")
    notes = ["Values are per serving, taken from the NutriCare food database."]
    if plan and picked:
        notes.insert(0, f"{'Daily average' if days > 1 else 'Plan total'}: about {total / days:.0f} kcal" + (f" against your estimated need of about {t:,} kcal." if t else "."))
    if wide:
        notes.append(f"There weren't enough {prof['cuisine']} dishes that fit, so I included other cuisines too.")
    if prof.get("avoid") or prof.get("allergies"):
        notes.append("I screen dishes by name because the database doesn't list every ingredient, so please check the ingredients yourself if you have a serious allergy.")
    conds = [x for x in prof.get("avoid", []) + prof.get("allergies", []) if COND_RE.search(x)]
    if conds:
        notes.append(f"Since you mentioned {', '.join(conds)}, please check these suggestions with your doctor or a registered dietitian.")
    if t or plan:
        bmi = ""
        if "height_cm" in prof and "weight_kg" in prof:
            b = prof["weight_kg"] / (prof["height_cm"] / 100) ** 2
            bmi = f" Your BMI is about {b:.1f} ({bmi_cat(b)})."
        notes.append(((f"Your estimated daily need is about {t:,} kcal (assuming a {prof.get('activity', 'light')} activity level)." if t else "") + bmi
                      + " BMI and calorie figures are general guidance only, not a medical diagnosis.").strip())
    if days > 1:
        notes.append("Ask me about any dish for its full protein, carbs and fat.")
    if plan and t and total / days < .85 * t:
        notes.append("Each meal above is one serving, so you may need larger portions or sides to reach your calorie estimate.")
    if plan and not t:
        notes.append("Share your age, sex, height and weight and I'll tune the plan to your calorie needs.")
    if any(f in prof["_skip"] for f in ("diet", "style", "cuisine", "avoid", "allergies", "goal")):
        notes.append("You skipped a few questions, so these picks are a little broader.")
    pre = dict(diet={"Vegetarian": "Vegetarian", "Vegan": "Vegetarian", "Non-Vegetarian": "Non-Vegetarian"}.get(prof.get("diet"), "Any"),
               category="Any" if plan else prof.get("meal_type") or "Any", region=prof.get("cuisine") or "Any")
    return dict(answer=(lead + "\n\n" if lead else "") + head + "\n\n" + "\n".join(lines) + "\n\n" + " ".join(notes) + "\n\nSay “show me more” for different options, or tell me what to change.",
                action=dict(tool="meals", prefill=pre), auto=False, options=["Show me more options"] + ([] if plan else ["Make a full-day meal plan"]))

PERSONAL_PROMPT = """You are NutriCare, a personal nutrition and fitness consultant. Write a personalised answer for this one person using ONLY the facts in their profile. Do not ask more questions.
- Open with one friendly sentence showing you used their answers (goal, level, diet, time available...).
- Workout plan: a day-by-day weekly plan using exactly their days per week (default 3) and session length (default 30 min), matched to level, place (home/gym/outdoor), goal and any injuries. Include warm-up and cool-down, rest days, sets x reps, and one progression tip. Add one short food tip that supports the goal (Indian examples).
- Nutrition guidance: 4-6 practical, specific points matched to goal, diet type, activity level and limits, with Indian food examples. Mention calories only as a rough estimate.
- If an answer was skipped, say in a few words what you assumed. Respect injuries and health conditions: avoid risky advice and tell them to check with a doctor or physiotherapist.
- No diagnosis, no medicines or supplement doses. Plain text, "•" bullets, **bold** sparingly, no headings or tables, under about 260 words."""

def basic_workout(p):
    """Built-in weekly plan used when the AI service is unavailable."""
    d, m, g = p.get("days", 3), p.get("minutes", 30), p.get("goal", "maintain")
    lvl, pl = p.get("level", "Beginner"), p.get("place", "Home")
    moves = {"Home": "squats, push-ups (on knees if needed), lunges, glute bridges, plank", "Gym": "leg press, chest press, lat pulldown, dumbbell rows, plank",
             "Outdoor": "brisk walk or jog, step-ups, bodyweight squats, lunges, plank"}[pl]
    sets = {"Beginner": "2 sets of 10-12", "Intermediate": "3 sets of 10-12", "Advanced": "4 sets of 8-12"}[lvl]
    cardio = "brisk walk, cycling or light jog, steady pace"
    if re.search(r"knee|joint|arthritis|injur|back", " ".join(p.get("limits", []))):  # keep it joint-friendly
        moves, cardio = "seated chest press or wall push-ups, lat pulldown or band rows, glute bridges, plank (skip deep squats, lunges and jumping)", "walking or stationary cycling at an easy pace"
    out = [f"Here is a {d}-day plan ({m} min per session, {lvl.lower()}, {pl.lower()}) for your goal. Warm up for 5 minutes first and stretch for 5 at the end."]
    for i in range(d):
        out.append(f"• Day {i + 1}: " + (f"Strength ({['upper', 'lower'][i % 2]}-body focus) – {moves}, {sets}" if g == "gain" else f"Strength – {moves}, {sets}" if i % 2 == 0 else f"Cardio – {cardio}"))
    out.append("• Other days: rest or an easy walk. Add a little more weight or one more set when it starts to feel easy.")
    return "\n".join(out)

def basic_advice(p):
    """Built-in personalised guidance used when the AI service is unavailable."""
    g, veg = p.get("goal", "maintain"), p.get("diet") in ("Vegetarian", "Vegan")
    plan = {"loss": "aim for a modest calorie deficit (about 300-500 kcal a day) instead of crash dieting", "gain": "eat a little above your needs (about 300-400 kcal a day extra) across 4-5 meals and snacks",
            "maintain": "keep meals balanced: half the plate vegetables, a quarter protein, a quarter whole grains"}[g]
    out = [f"Here is general guidance matched to your answers ({', '.join(x for x in [{'loss': 'weight loss', 'gain': 'weight / muscle gain', 'maintain': 'staying healthy'}[g], (p.get('diet') or '').lower()] if x)}):",
           f"• {plan.capitalize()}.", f"• Build meals around protein ({'dal, sprouts, paneer or tofu, curd' if veg else 'eggs, fish, chicken, dal, curd'}) and fibre (vegetables, millets, fruit).",
           "• " + ("Add a 20-30 minute walk every day and stand up every hour." if p.get("activity") in (None, "sedentary", "light") else "Keep your current activity and add two strength sessions a week."),
           "• Drink enough water, sleep 7-8 hours, and limit sugary drinks and deep-fried snacks."]
    if p.get("limits"):
        out.append(f"• Because you mentioned {', '.join(p['limits'])}, please check the plan with your doctor or a dietitian first.")
    return "\n".join(out + ["• Say “suggest something for dinner” or “give me a workout plan” for personalised meals and exercise."])

def personal(prof, lead=""):
    """Workout plan or personal guidance written from everything gathered in the consultation."""
    prof.update(_stage="done", _pending=None)
    workout = prof["_intent"] == "workout"
    msgs = [{"role": "system", "content": PERSONAL_PROMPT}, {"role": "user", "content": f"Request: {prof['_q']}\nWrite a {'weekly workout plan' if workout else 'personalised nutrition guidance answer'}.\n"
            f"Profile: {profile_summary(prof)}\nQuestions the person skipped: {', '.join(prof['_skip']) or 'none'}"}]
    txt, prov = ai_text(msgs)
    if not txt:
        txt, prov = (basic_workout(prof) if workout else basic_advice(prof)), "Built-in"
    foot = ("This is general fitness guidance, not medical advice. If you have an injury or health condition, check with your doctor or physiotherapist before starting, and stop if you feel pain, dizziness or breathlessness."
            if workout else "This is general nutrition guidance, not medical advice. BMI and calorie figures are estimates, not a medical diagnosis; please see a doctor or dietitian for health conditions.")
    return dict(answer=(lead + "\n\n" if lead else "") + txt.strip() + "\n\n" + foot, provider=prov,
                options=["Make it easier", "Make it harder", "Suggest a meal plan"] if workout else ["Suggest something for dinner", "Make a workout plan"])

def finish(prof, lead=""):
    return personal(prof, lead) if prof["_intent"] in ("workout", "advice") else recommend(prof, lead)

def consult(q, prof, history):
    """One turn of the consultation. Returns a reply dict, or None when the user moved on to something else."""
    low = q.lower()
    if prof["_stage"] == "done" and prof["_intent"] in ("meal", "plan"):
        mt = MEALWORD.search(low)
        if MORE_RE.search(low) and not PLAN_RE.search(low) and (not mt or mtype(mt.group(1)) == prof.get("meal_type")):
            prof["_round"] += 1
            return dict(recommend(prof, "Sure, here are some different options:"), provider="NutriCare database")
    if prof["_stage"] != "asking":  # a new request starts a fresh consultation but keeps everything already learnt about the person
        prof.update(_stage="asking", _intent=intent_of(low), _days=7 if WEEK_RE.search(low) else 1, _q=q[:200], _pending=None, _n=0, _tries={}, _round=0)
        for k in ("meal_type", "style"):
            prof.pop(k, None)
        prof["_skip"] = [f for f in prof["_skip"] if f not in ("meal_type", "style")]
    pend = prof["_pending"]
    ups, skipped = rule_extract(q, prof)
    ai, prov = ai_json(consult_msgs(q, prof, history))
    if pend and ((ai and ai.get("exit") is True and not ups) or (not ai and not ups and not skipped and q.strip().endswith("?") and len(q.split()) > 3)):
        prof["_stage"] = None  # a side question: answer it normally; the profile is kept
        return None
    ack = ""
    if ai:
        for k, v in clean_updates(ai.get("updates")).items():
            if k in ("avoid", "allergies") and not v and pend not in ("avoid", "allergies"):
                continue  # never invent "nothing to avoid"
            ups[k] = v
        skipped += [s for s in ai.get("skipped", []) if s in FIELDS] if isinstance(ai.get("skipped"), list) else []
        ack = ai["ack"].strip()[:200] if isinstance(ai.get("ack"), str) else ""
    prof.update(ups)
    prof["_skip"] = [f for f in prof["_skip"] if f not in ups] + [s for s in dict.fromkeys(skipped) if s not in prof["_skip"] and s not in ups]
    retry = False
    if pend and not answered(prof, pend):  # the last question wasn't answered
        prof["_tries"][pend] = prof["_tries"].get(pend, 0) + 1
        if ups or prof["_tries"][pend] >= 2: prof["_skip"].append(pend)  # they talked about something else, or it failed twice: stop asking it
        else: retry = True  # nothing understood: re-ask once
    need = [f for f in needed(prof) if not answered(prof, f)]
    req = [f for f in REQ[prof["_intent"]] if not answered(prof, f)]
    nx = ai.get("next") if ai else "?"
    if retry: nxt = pend
    elif ai and nx in (None, "", "null"): nxt = req[0] if req else None
    elif nx in need: nxt = nx
    else: nxt = need[0] if need else None
    if nxt and not req and not retry and prof["_n"] >= 5:  # don't interrogate: enough questions asked
        nxt = None
    if nxt is None:
        r = finish(prof, ack)
        return dict(r, provider=r.get("provider", prov))
    prof.update(_pending=nxt, _n=prof["_n"] + 1)
    use_ai = bool(ai) and nx == nxt
    text = ai["question"].strip() if use_ai and isinstance(ai.get("question"), str) and ai["question"].strip() else FIELDS[nxt][0]
    opts = ai.get("options") if use_ai and isinstance(ai.get("options"), list) and ai["options"] else FIELDS[nxt][1]
    lead = "Sorry, I didn't quite catch that." if retry else ack or ("Happy to help! A few quick questions first so my suggestions really suit you. You can skip any of them. 😊" if prof["_n"] == 1 else "")
    return dict(answer=(lead + "\n\n" if lead else "") + text, options=[str(o)[:30] for o in opts][:4] + ["Skip"], provider=prov)

@app.post("/api/chat")
def api_chat():
    j = request.get_json(force=True, silent=True) or {}
    q = (j.get("question") or "").strip()[:1500]
    history = (j.get("history") or [])[-8:]
    prof = clean_profile(j.get("profile"))
    def out(**k):
        return jsonify(profile=prof, **k)
    if not q:
        return out(answer="Please type a question about nutrition 😊", provider="Not used")
    asking = prof["_stage"] == "asking"  # in the middle of a consultation: short answers like "ok" or "no" are answers, not greetings
    g = None if asking else greeting_reply(q)
    if g:
        return out(answer=g, provider="Built-in")
    act = detect_action(q)
    if act:
        remember(prof, act["action"]["prefill"])
        return out(**act, provider="NutriCare tools")
    if asking or wants_consult(q, prof):
        r = consult(q, prof, history)
        if r:
            return out(**r)
    nums = parse_numbers(q)
    if nums:
        remember(prof, nums)  # height / weight / age mentioned in passing are remembered for this chat
        if prof["_stage"] == "done" and prof["_intent"] in ("meal", "plan") and {"age", "height", "weight"} & set(nums):
            return out(**recommend(prof, "Thanks! I've noted your details. Here are picks tuned to your calorie estimate:"), provider="NutriCare database")
    if HELP_RE.search(q.lower()) and len(q.split()) <= 8:
        return out(answer=HELP_TEXT, provider="Built-in")
    d = direct_db_answer(q)
    if d:
        return out(answer=d, provider="NutriCare database")
    a, p = get_ai_reply(q, history, prof)
    return out(answer=a, provider=p)

@app.get("/api/meals")
def api_meals():
    return jsonify(meals_json())

# ------------------------------------------------------------------ STYLE + SCRIPTS
CSS = r"""
:root{--navy:#0e1526;--navy2:#172036;--or:#f59e0b;--or2:#e98a00;--cream:#fbf9f4;--ink:#18202f;--mut:#6a7284;--line:#ece6d8}
*{box-sizing:border-box;margin:0;padding:0}body{font-family:Inter,system-ui,sans-serif;background:var(--cream);color:var(--ink);line-height:1.55}
a{color:inherit;text-decoration:none}h1,h2,h3,.serif{font-family:'Newsreader',Georgia,serif;font-weight:700;letter-spacing:-.01em}
.wrap{max-width:1180px;margin:auto;padding:0 28px}
nav.top{display:flex;align-items:center;justify-content:space-between;padding:18px 28px;max-width:1180px;margin:auto}
.brand{display:flex;align-items:center;gap:10px;font-family:'Newsreader',Georgia,serif;font-size:22px;font-weight:800;letter-spacing:.14em;text-transform:uppercase}
.brand i{width:30px;height:30px;border-radius:9px;background:var(--or);display:grid;place-items:center;font-style:normal;font-size:16px}
.links{display:flex;gap:34px;font-size:14px;font-weight:500}.links a{padding:6px 0;border-bottom:2px solid transparent;opacity:.85}
.links a.on{color:var(--or);border-color:var(--or);opacity:1}.links a:hover{color:var(--or)}
.avatar{width:32px;height:32px;border-radius:50%;background:#e9e4d6;display:grid;place-items:center}
.dark{background:var(--navy);color:#fff}.dark .avatar{background:#26304a}
.kick{font-size:11px;letter-spacing:.16em;text-transform:uppercase;color:var(--or2);font-weight:700;display:flex;align-items:center;gap:10px;margin-bottom:10px}
.kick:after{content:"";width:34px;height:2px;background:var(--or)}
.btn{display:inline-flex;align-items:center;gap:8px;background:var(--or);color:#1a1200;font-weight:700;border:0;border-radius:10px;padding:13px 22px;font-size:15px;cursor:pointer;font-family:inherit}
.btn:hover{background:var(--or2)}.btn.ghost{background:#222c45;color:#fff}.btn.full{width:100%;justify-content:center}
.card{background:#fff;border:1px solid var(--line);border-radius:16px;box-shadow:0 2px 10px rgba(30,25,10,.04)}
.hero{padding:40px 0 80px}.hero .wrap{display:grid;grid-template-columns:1fr 1.05fr;gap:50px;align-items:center}
.pill{display:inline-block;background:#262b3a;color:var(--or);font-size:11px;letter-spacing:.12em;font-weight:700;padding:7px 14px;border-radius:8px;margin-bottom:22px;border:1px solid #3a3f52}
.hero h1{font-size:60px;line-height:1.05;margin-bottom:20px}.hero h1 em{color:var(--or);font-style:normal}.hero p.lead{color:#b9c0d0;max-width:470px;margin-bottom:28px}
.stats{display:flex;gap:40px;margin-top:38px}.stats b{display:block;font-size:22px;color:var(--or);font-family:'Newsreader',serif}.stats span{font-size:10px;letter-spacing:.14em;color:#9aa3b8;text-transform:uppercase}
.banner{position:relative;border-radius:22px;overflow:hidden;height:440px;background:linear-gradient(135deg,#f59e0b,#b45309)}
.banner img{width:100%;height:100%;object-fit:cover;display:block}.banner .banner-slide{position:absolute;inset:0;opacity:0;animation:bannerFade 18s infinite}.banner .banner-slide:nth-child(1){animation-delay:0s}.banner .banner-slide:nth-child(2){animation-delay:6s}.banner .banner-slide:nth-child(3){animation-delay:12s}@keyframes bannerFade{0%,28%{opacity:1}33%,95%{opacity:0}100%{opacity:1}}
.float{position:absolute;left:18px;right:18px;bottom:18px;background:#fff;color:var(--ink);border-radius:14px;padding:14px 18px;display:flex;align-items:center;gap:14px}
.float b{display:block;font-size:15px}.float small{color:var(--mut)}.float .dot{width:38px;height:38px;background:var(--or);border-radius:50%;display:grid;place-items:center}
.sw{display:flex;gap:8px;margin-top:12px;font-size:12px;color:#9aa3b8;align-items:center}.sw a{border:1px solid #3a3f52;border-radius:8px;padding:3px 11px}.sw a.on{background:var(--or);color:#1a1200;border-color:var(--or)}
.sec{padding:70px 0}.sec h2{font-size:38px;margin-bottom:6px}.sec .sub{color:var(--mut);max-width:560px}
.head{display:flex;justify-content:space-between;gap:40px;align-items:flex-end;margin-bottom:34px}
.g3{display:grid;grid-template-columns:repeat(3,1fr);gap:20px}.g4{display:grid;grid-template-columns:repeat(4,1fr);gap:18px}
.feat{padding:24px}.feat .ic{width:40px;height:40px;border-radius:10px;background:#fff4dc;display:grid;place-items:center;font-size:20px;margin-bottom:34px}
.feat small{float:right;font-size:10px;letter-spacing:.14em;color:var(--mut);margin-top:-72px;background:#f3efe4;padding:3px 9px;border-radius:6px}.feat h3{font-size:21px;margin-bottom:8px}.feat p{color:var(--mut);font-size:14px;margin-bottom:18px}
.feat .tag{background:#faf6ec;border-radius:9px;padding:10px 14px;font-size:12px;font-weight:600;display:flex;justify-content:space-between}
.nut{overflow:hidden;display:flex;flex-direction:column}.nut .pic{height:150px;background:linear-gradient(135deg,#fde9b8,#f9c660);position:relative}.nut img{width:100%;height:100%;object-fit:cover;display:block}
.nut .ty{position:absolute;left:12px;top:12px;background:#fff;border-radius:20px;padding:3px 11px;font-size:11px;font-weight:600}
.nut .bd{padding:18px 20px 20px;display:flex;flex-direction:column;gap:8px;flex:1}.nut h3{font-size:20px}.nut p{font-size:13.5px;color:var(--mut)}
.nut .fd{margin-top:auto;font-size:12.5px;background:#fff7e6;border-radius:9px;padding:9px 12px;white-space:nowrap;overflow-x:auto}.nut .fd b{color:var(--or2)}
.fv-emoji{font-size:34px;min-width:48px;height:48px;display:flex;align-items:center;justify-content:center;border-radius:12px;background:#f1f7ef;flex-shrink:0}.fv{display:flex;gap:12px;align-items:center;padding:12px}.fv img{width:68px;height:68px;border-radius:12px;object-fit:cover;background:#fde9b8;flex:none}
.fv b{font-family:'Newsreader',serif;font-size:17px;display:block}.fv span{font-size:12px;color:var(--mut);display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.fv:hover{border-color:var(--or);transform:translateY(-2px)}.fv{transition:.15s}
.bmi{display:grid;grid-template-columns:.9fr 1.1fr;gap:24px}.bmi .card{padding:26px}.bmi h3{font-size:22px;margin-bottom:4px}
label{display:block;font-size:11px;letter-spacing:.1em;text-transform:uppercase;font-weight:700;color:var(--mut);margin:14px 0 6px}
input,select{width:100%;padding:12px 14px;border:1px solid var(--line);background:#f4f1e8;border-radius:10px;font:inherit}
.row{display:grid;grid-template-columns:1fr 1fr;gap:12px}.seg{display:flex;gap:8px}.seg button{flex:1;padding:11px;border-radius:10px;border:1px solid var(--line);background:#f4f1e8;font:inherit;font-weight:600;cursor:pointer}
.seg button.on{background:var(--navy);color:#fff;border-color:var(--navy)}.goals button.on{background:#fff4dc;border-color:var(--or);color:#8a5200}
.res{background:var(--navy);color:#fff;border-radius:16px;padding:26px}.res .n{font-size:54px;font-family:'Newsreader',serif;font-weight:800}
.badge{display:inline-block;background:var(--or);color:#1a1200;font-size:11px;font-weight:700;padding:3px 12px;border-radius:20px}
.bar{height:10px;border-radius:6px;margin:18px 0 6px;position:relative;background:linear-gradient(90deg,#60a5fa 0 24%,#34d399 24% 50%,#fbbf24 50% 76%,#f87171 76%)}
.bar i{position:absolute;top:-5px;width:6px;height:20px;background:#fff;border-radius:3px;box-shadow:0 0 0 2px var(--navy)}.res small{color:#9aa3b8}
.kc{display:grid;grid-template-columns:repeat(3,1fr);gap:10px;margin-top:6px}.kc div{background:#fff;border:1px solid var(--line);border-radius:12px;padding:12px;text-align:center;cursor:pointer}
.kc div.on{border-color:var(--or);background:#fff4dc}.kc b{display:block;font-size:22px;font-family:'Newsreader',serif}.kc small{font-size:11px;color:var(--mut);text-transform:uppercase;letter-spacing:.08em}
.mac{margin:12px 0}.mac div{display:flex;justify-content:space-between;font-size:14px;font-weight:600}.mac span{display:block;height:7px;background:#eee8d9;border-radius:5px;margin-top:5px}.mac span i{display:block;height:100%;border-radius:5px;background:var(--or)}
.flt{padding:18px 22px;display:flex;gap:30px;flex-wrap:wrap;margin-bottom:22px}.flt h4{font-size:10px;letter-spacing:.14em;color:var(--mut);margin-bottom:8px}
.chips{display:flex;gap:8px;flex-wrap:wrap}.chip{border:1px solid var(--line);background:#fff;border-radius:20px;padding:6px 16px;font-size:13px;font-weight:600;cursor:pointer;font-family:inherit}.chip.on{background:var(--or);border-color:var(--or);color:#1a1200}
.meal{overflow:hidden}.meal .pic{height:170px;position:relative;background:linear-gradient(135deg,#fde9b8,#f9c660)}.meal img{width:100%;height:100%;object-fit:cover;display:block}
.meal .t1,.meal .t2{position:absolute;top:12px;background:#fff;border-radius:6px;padding:3px 10px;font-size:11px;font-weight:700}.t1{left:12px}.t2{right:12px;background:var(--or)!important}
.meal .bd{padding:16px 18px}.meal small.rg{font-size:10px;letter-spacing:.12em;color:var(--or2);font-weight:700;text-transform:uppercase}.meal h3{font-size:19px;margin:2px 0}.meal p{font-size:12.5px;color:var(--mut);margin-bottom:12px}
.nv{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-bottom:14px}.nv div{background:#f7f3e8;border-radius:8px;text-align:center;padding:7px 2px}.nv b{display:block;font-size:14px}.nv small{font-size:10px;color:var(--mut)}
.ring{width:64px;height:64px;border-radius:50%;display:grid;place-items:center;background:conic-gradient(var(--or) calc(var(--p)*1%),#eee8d9 0)}.ring span{width:48px;height:48px;border-radius:50%;background:#fff;display:grid;place-items:center;font-size:12px;font-weight:700}
footer{border-top:1px solid var(--line);margin-top:30px}footer .wrap{display:flex;justify-content:space-between;padding:22px 28px;font-size:13px;color:var(--mut)}footer b{color:var(--ink)}.dark+*{}
/* chatbot */
#cb-fab{position:fixed;right:22px;bottom:22px;width:58px;height:58px;border-radius:50%;background:var(--or);border:0;cursor:pointer;display:grid;place-items:center;box-shadow:0 8px 22px rgba(245,158,11,.5);z-index:50}
#cb-fab:hover{background:var(--or2)}#cb{position:fixed;right:22px;bottom:92px;width:360px;height:560px;max-height:calc(100vh - 110px);background:#fff;border:1px solid #f1dcae;border-radius:22px;box-shadow:0 20px 50px rgba(0,0,0,.25);z-index:50;display:none;flex-direction:column;overflow:hidden;color:var(--ink)}
#cb.open{display:flex}.cbh{background:linear-gradient(120deg,#f59e0b,#fb923c);color:#fff;padding:14px 16px;display:flex;align-items:center;gap:10px}.cbh b{flex:1;font-size:15px}.cbh small{display:block;font-weight:400;opacity:.9;font-size:11px}
.cbh button{background:rgba(255,255,255,.25);border:0;color:#fff;border-radius:8px;padding:5px 9px;cursor:pointer;font-size:12px}
.tools{display:flex;gap:6px;padding:9px 10px;overflow-x:auto;border-bottom:1px solid #f4e9d0;background:#fffaf0}.tools button{white-space:nowrap;border:1px solid #f1dcae;background:#fff;color:#8a5200;border-radius:16px;padding:5px 11px;font-size:12px;font-weight:600;cursor:pointer}.tools button.on{background:var(--or);color:#fff;border-color:var(--or)}
#tool{display:none;padding:10px 12px;border-bottom:1px solid #f4e9d0;background:#fffdf8;max-height:230px;overflow-y:auto;font-size:13px}#tool label{margin:7px 0 3px;font-size:10px}#tool input,#tool select{padding:7px 9px;font-size:13px}#tool .btn{padding:8px 14px;font-size:13px;margin-top:9px}
#tool .mini{border:1px solid #f1dcae;border-radius:10px;padding:7px 10px;margin-top:7px;font-size:12px}.res2{margin-top:9px;display:grid;grid-template-columns:repeat(2,1fr);gap:6px}.res2 div{background:#fff4dc;border-radius:9px;padding:7px;text-align:center}.res2 b{display:block;font-size:15px}
#msgs{flex:1;overflow-y:auto;padding:14px;display:flex;flex-direction:column;gap:10px;background:#fffdf9}.m{max-width:86%;padding:9px 13px;border-radius:14px;font-size:13.5px}.m.assistant{background:#fff4dc;align-self:flex-start;border-bottom-left-radius:4px}.m.user{background:var(--or);color:#1a1200;align-self:flex-end;border-bottom-right-radius:4px}
.cbf{display:flex;gap:8px;padding:10px;border-top:1px solid #f4e9d0}.cbf input{border-radius:20px;background:#fff;border-color:#f1dcae}.cbf button{width:40px;border:0;border-radius:50%;background:var(--or);cursor:pointer;font-size:16px}
.qr{display:flex;flex-wrap:wrap;gap:6px;margin-top:9px}.qr button{border:1px solid #f1dcae;background:#fff;color:#8a5200;border-radius:14px;padding:4px 11px;font-size:12px;font-weight:600;cursor:pointer}.qr button:hover{background:var(--or);color:#fff;border-color:var(--or)}
.cap{font-size:10px;color:var(--mut);text-align:center;padding:0 10px 8px}
@media(max-width:900px){.hero .wrap,.bmi,.g3,.g4{grid-template-columns:1fr}.hero h1{font-size:42px}.links{gap:14px;font-size:12px}.head{flex-direction:column;align-items:flex-start}}
@media(max-width:420px){#cb{right:8px;left:8px;width:auto}}
/* pictures + emoji fallback */
.em{position:absolute;inset:0;display:grid;place-items:center;font-size:56px;z-index:0}
.nut .pic img{width:100%;height:100%;object-fit:cover;display:block}

.pic img{position:relative;z-index:1}.nut .ty,.meal .t1,.meal .t2{z-index:2}
.banner img{position:relative;z-index:1}.banner .float{z-index:2}
.fimg{width:100%;height:150px;object-fit:cover;border-radius:12px;margin-bottom:18px;display:block;background:#fde9b8}
a.meal{display:block}a.meal:hover{border-color:var(--or);transform:translateY(-2px)}a.meal{transition:.15s}
.meal .ln{font-size:13px;color:var(--ink);background:#f7f3e8;border-radius:8px;padding:8px 10px;margin-top:6px}
.rb{display:grid;grid-template-columns:repeat(8,1fr);gap:16px;margin-top:30px}.rbi{text-align:center}
.rbi .pic{width:100%;aspect-ratio:1;border-radius:50%;overflow:hidden;position:relative;background:linear-gradient(135deg,#fde9b8,#f9c660);margin-bottom:10px;border:3px solid #fff;box-shadow:0 4px 14px rgba(30,25,10,.12)}
.rbi .pic img{width:100%;height:100%;object-fit:cover;display:block}.rbi .pic .em{font-size:42px;z-index:1}.rbi b{display:block;font-size:14px}.rbi .s{font-size:11px;color:var(--mut)}
/* tool pop-up */
#mdl{position:fixed;inset:0;background:rgba(14,21,38,.6);display:none;align-items:center;justify-content:center;padding:18px;z-index:70}#mdl.open{display:flex}
.mbox{background:var(--cream);color:var(--ink);border-radius:22px;width:min(980px,100%);max-height:92vh;display:flex;flex-direction:column;overflow:hidden;box-shadow:0 24px 60px rgba(0,0,0,.4)}
.mh{padding:14px 22px;display:flex;justify-content:space-between;align-items:center;background:#fff;border-bottom:1px solid var(--line)}.mh b{font-family:'Newsreader',Georgia,serif;font-size:22px}
.mh button{border:0;background:#f3efe4;border-radius:10px;padding:7px 12px;font-size:14px;cursor:pointer}#mdl-b{padding:22px;overflow-y:auto}
.pl{display:grid;grid-template-columns:.9fr 1.1fr;gap:20px}.m .reopen{margin-top:8px;border:1px solid #f1dcae;background:#fff;color:#8a5200;border-radius:14px;padding:4px 11px;font-size:12px;font-weight:600;cursor:pointer}
@media(max-width:900px){.pl{grid-template-columns:1fr}.rb{grid-template-columns:repeat(4,1fr)}}
"""

JS = r"""
const $=s=>document.querySelector(s),esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ACT={sedentary:1.2,light:1.375,moderate:1.55,very:1.725,extra:1.9};
function calc(age,sex,w,h,act,adj){const bmr=10*w+6.25*h-5*age+(sex=='male'?5:-161);let c=bmr*ACT[act]+adj;
 return c}
function bmiCat(b){return b<18.5?'Underweight':b<25?'Normal':b<30?'Overweight':'Obesity range'}
let MEALS=null;const getMeals=()=>MEALS?Promise.resolve(MEALS):fetch('/api/meals').then(r=>r.json()).then(d=>MEALS=d);
const isVeg=m=>m.vegetarian_status.toLowerCase()=='vegetarian';
const regionOf=m=>{const r=m.cuisine_region;return /south/i.test(r)?'South Indian':/north/i.test(r)?'North Indian':/west/i.test(r)?'West Indian':'Other'};
function filt(ms,diet,cat,reg){return ms.filter(m=>(diet=='Any'||(diet=='Vegetarian')==isVeg(m))&&(cat=='Any'||m.meal_category.toLowerCase().includes(cat.toLowerCase().replace(/s$/,'')))&&(reg=='Any'||regionOf(m)==reg))}
const f1=v=>v==null?'N/A':(+v).toFixed(1);
/* ---------- tool pop-ups (opened by the chatbot or by the tool buttons) ---------- */
const TITLES={bmi:'⚖️ BMI Calculator',daily:'🔥 Daily Nutrition Planner',meals:'🍽️ Food Recommendations',food:'🥑 Food Nutrition Calculator'};
const PN={loss:'Weight Loss',maintain:'Weight Maintain',gain:'Weight Gain'},PADJ={loss:-500,maintain:0,gain:400};
const popOpt=a=>a.map(x=>`<option>${esc(x)}</option>`).join('');
const pic=m=>`<span class="em">${m.emoji||'🍽️'}</span><img src="${m.img}" alt="${esc(m.food_name)}" loading="lazy" onerror="this.remove()">`;
function closeTool(){$('#mdl').classList.remove('open');document.body.style.overflow=''}
async function openTool(tool,pre){
 pre=pre||{};$('#mdl-t').textContent=TITLES[tool]||'NutriCare';$('#mdl-b').innerHTML='<p style="color:var(--mut)">Loading…</p>';
 $('#mdl').classList.add('open');document.body.style.overflow='hidden';
 try{await getMeals()}catch(_){}
 ({bmi:plannerView,daily:plannerView,meals:mealsView,food:foodView}[tool]||plannerView)(pre,tool);$('#mdl-b').scrollTop=0}

function plannerView(pre){
 let sex=pre.sex==='female'?'female':'male',goal=PN[pre.goal]?pre.goal:'maintain';
 const v=(k,d)=>pre[k]!=null?pre[k]:d;
 $('#mdl-b').innerHTML=`<div class="pl"><div class="card" style="padding:22px"><h3 style="font-size:20px">Your Biometrics</h3><small style="color:var(--mut)">Enter your current measurements</small>
 <div class="row"><div><label>Height (cm)</label><input id="p-h" type="number" value="${v('height',170)}"></div><div><label>Weight (kg)</label><input id="p-w" type="number" value="${v('weight',65)}"></div></div>
 <div class="row"><div><label>Age (yrs)</label><input id="p-a" type="number" value="${v('age',25)}"></div><div><label>Gender</label><div class="seg" id="p-sx"><button data-v="male">Male</button><button data-v="female">Female</button></div></div></div>
 <label>Activity level</label><select id="p-ac"><option value="sedentary">Sedentary (little or no exercise)</option><option value="light">Lightly Active (1-3 days/week)</option><option value="moderate" selected>Moderately Active (3-5 days/week)</option><option value="very">Very Active (6-7 days/week)</option><option value="extra">Extra Active (hard daily exercise)</option></select>
 <label>Your goal</label><div class="seg goals" id="p-gl"><button data-v="loss">Weight Loss</button><button data-v="maintain">Maintain</button><button data-v="gain">Weight Gain</button></div>
 <br><button class="btn full" id="p-go">Calculate BMI &amp; Calories</button></div>
 <div><div class="res"><small>BODY MASS INDEX</small> <span class="badge" id="p-cat" style="float:right"></span><div class="n" id="p-bv">--</div><div class="bar"><i id="p-pin" style="left:50%"></i></div><small>&lt;18.5 Under · 18.5-24.9 Normal · 25-29.9 Over · 30+ Obese</small><p id="p-adv" style="margin-top:12px;color:#d7dcea;font-size:14px"></p></div>
 <div class="card" style="padding:18px;margin-top:14px"><small style="color:var(--mut)">DAILY TARGET</small><br><b class="serif" style="font-size:30px" id="p-tg">--</b> kcal <small id="p-gn" style="color:var(--mut)"></small>
 <label>Calories for each goal (tap to choose)</label><div class="kc" id="p-kc"></div><label>Daily macronutrient targets</label><div id="p-mc"></div></div></div></div>`;
 const sync=()=>{document.querySelectorAll('#p-sx button').forEach(b=>b.classList.toggle('on',b.dataset.v==sex));document.querySelectorAll('#p-gl button').forEach(b=>b.classList.toggle('on',b.dataset.v==goal))};
 const run=()=>{const w=+$('#p-w').value,h=+$('#p-h').value,a=+$('#p-a').value,ac=$('#p-ac').value;
  if(!(w>0&&h>0&&a>0)||h<50||h>260||w>400||a>120){$('#p-bv').textContent='--';$('#p-cat').textContent='';$('#p-adv').textContent='Please enter a valid height (cm), weight (kg) and age.';return}
  const b=w/((h/100)**2),kc={};for(const g in PADJ)kc[g]=Math.round(Math.max(calc(a,sex,w,h,ac,PADJ[g]),sex=='male'?1500:1200)/5)*5;
  $('#p-bv').textContent=b.toFixed(1);$('#p-cat').textContent=bmiCat(b);$('#p-pin').style.left=Math.min(97,Math.max(1,(b-15)/25*100))+'%';
  const rec=b<18.5?'gain':b>=25?'loss':'maintain';
  $('#p-adv').textContent=`For your BMI, the usual recommendation is: ${PN[rec]}. Healthy range is 18.5 - 24.9. BMI is a screening measure, not a diagnosis.`;
  const t=kc[goal];$('#p-tg').textContent=t.toLocaleString();$('#p-gn').textContent='· '+PN[goal];try{localStorage.nc_target=t}catch(_){}
  $('#p-kc').innerHTML=Object.keys(kc).map(g=>`<div class="${g==goal?'on':''}" data-g="${g}"><small>${PN[g]}</small><b>${kc[g].toLocaleString()}</b>kcal</div>`).join('');
  document.querySelectorAll('#p-kc div').forEach(d=>d.onclick=()=>{goal=d.dataset.g;sync();run()});
  const M=[['Protein',t*.25/4,25],['Carbohydrates',t*.5/4,50],['Healthy Fats',t*.25/9,25]];
  $('#p-mc').innerHTML=M.map(m=>`<div class="mac"><div><b>${m[0]}</b><em style="font-style:normal">${Math.round(m[1])}g · ${m[2]}%</em></div><span><i style="width:${m[2]}%"></i></span></div>`).join('')};
 document.querySelectorAll('#p-sx button').forEach(b=>b.onclick=()=>{sex=b.dataset.v;sync();run()});
 document.querySelectorAll('#p-gl button').forEach(b=>b.onclick=()=>{goal=b.dataset.v;sync();run()});
 $('#p-go').onclick=run;sync();run()}

function mealsView(pre){
 const MS=MEALS||[],F={d:pre.diet||'Any',c:pre.category||'Any',r:pre.region||'Any'};
 const O={d:['Any','Vegetarian','Non-Vegetarian'],c:['Any','Breakfast','Lunch','Dinner','Snack','Fruit','Dairy'],r:['Any','South Indian','North Indian','West Indian','Other']};
 const T={d:'DIETARY TYPE',c:'MEAL CATEGORY',r:'CUISINE REGION'};
 let plan=[];try{plan=JSON.parse(localStorage.nc_plan||'[]')}catch(_){}
 $('#mdl-b').innerHTML=`<div class="card flt" style="margin-bottom:14px">${Object.keys(O).map(k=>`<div><h4>${T[k]}</h4><div class="chips" data-k="${k}">${O[k].map(o=>`<button class="chip ${F[k]==o?'on':''}" data-v="${o}">${o=='Any'?'All':o}</button>`).join('')}</div></div>`).join('')}</div>
 <p id="m-cnt" style="color:var(--mut);font-size:13px;margin-bottom:14px"></p><div class="g3" id="m-grid"></div>`;
 const draw=()=>{const ms=filt(MS,F.d,F.c,F.r);$('#m-cnt').textContent=ms.length?`Showing ${ms.length} meals`:'No meals match these filters - try changing them.';
  $('#m-grid').innerHTML=ms.map(m=>`<div class="card meal"><div class="pic">${pic(m)}<span class="t1">${isVeg(m)?'🟢 Veg':'🔴 Non-Veg'}</span><span class="t2">${esc(m.meal_category.split('/')[0])}</span></div>
  <div class="bd"><small class="rg">${esc(m.cuisine_region)}</small><h3>${esc(m.food_name)}</h3><p>${esc(m.serving_size)}</p>
  <div class="nv"><div><b>${Math.round(m.calories_kcal)}</b><small>Calories</small></div><div><b>${f1(m.protein_g)}g</b><small>Protein</small></div><div><b>${f1(m.carbohydrates_g)}g</b><small>Carbs</small></div><div><b>${f1(m.fat_g)}g</b><small>Fat</small></div></div>
  <button class="btn full add" data-id="${m.food_id}">${plan.some(p=>p.food_id==m.food_id)?'✓ Added':'🍽 Add to Daily Plan'}</button></div></div>`).join('');
  document.querySelectorAll('#m-grid .add').forEach(b=>b.onclick=()=>{const m=MS.find(x=>x.food_id==b.dataset.id),i=plan.findIndex(p=>p.food_id==m.food_id);
   i<0?plan.push({food_id:m.food_id,calories_kcal:m.calories_kcal}):plan.splice(i,1);try{localStorage.nc_plan=JSON.stringify(plan)}catch(_){}b.textContent=i<0?'✓ Added':'🍽 Add to Daily Plan'})};
 document.querySelectorAll('#mdl-b .chips').forEach(c=>c.querySelectorAll('button').forEach(b=>b.onclick=()=>{F[c.dataset.k]=b.dataset.v;c.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x==b));draw()}));
 draw()}

function foodView(pre){
 const MS=MEALS||[],names=[...new Set(MS.map(m=>m.food_name))].sort();
 $('#mdl-b').innerHTML=`<div class="card" style="padding:22px;max-width:560px;margin:auto"><label style="margin-top:0">Choose a food</label><select id="f-n">${popOpt(names)}</select>
 <label>Quantity (grams)</label><input id="f-q" type="number" value="${pre.grams||100}"><br><button class="btn full" id="f-go">Calculate Nutrition</button><div id="f-out"></div></div>`;
 if(pre.food&&names.includes(pre.food))$('#f-n').value=pre.food;
 const run=()=>{const m=MS.find(x=>x.food_name==$('#f-n').value),q=+$('#f-q').value;
  if(!m||!(q>0))return $('#f-out').innerHTML='<p style="margin-top:10px">Please choose a food and enter a quantity in grams.</p>';
  if(!m.serving_weight_g)return $('#f-out').innerHTML='<p style="margin-top:10px">A reliable serving weight is not available for this food. A gram-based calculation cannot be made.</p>';
  const k=q/m.serving_weight_g,v=x=>f1(m[x]*k);
  $('#f-out').innerHTML=`<div class="card meal" style="margin-top:14px"><div class="pic" style="height:190px">${pic(m)}</div></div><div class="res2"><div><b>${v('calories_kcal')} kcal</b>Calories</div><div><b>${v('protein_g')} g</b>Protein</div><div><b>${v('carbohydrates_g')} g</b>Carbs</div><div><b>${v('fat_g')} g</b>Fat</div></div><p style="font-size:11px;color:#6a7284;margin-top:6px">${q} g of ${esc(m.food_name)} · ${esc(m.nutrition_data_status)}</p>`};
 $('#f-go').onclick=run;if(pre.food)run()}

/* ---------- chatbot ---------- */
(function(){
 const WELCOME="Hello! Welcome to NutriCare 🥗\n\nI'm your personal nutrition consultant. Ask me anything about food and nutrition, or say “suggest something for dinner”, “weekly meal plan” or “give me a workout plan” – I'll ask a few quick questions first so my suggestions really suit you (you can skip any question).\n\nI can also open tools: “calculate my BMI” or “nutrition of 150 g paneer”.";
 const ld=k=>{try{return JSON.parse(sessionStorage[k]||'null')}catch(_){return null}};
 let hist=ld('nc_chat')||[{role:'assistant',content:WELCOME}];
 let prof=ld('nc_prof')||{};   /* what the chatbot has learnt about the user in this chat (diet, allergies, goal...) */
 let prov=sessionStorage.nc_prov||'Not used yet';
 const save=()=>{sessionStorage.nc_chat=JSON.stringify(hist);sessionStorage.nc_prov=prov;sessionStorage.nc_prof=JSON.stringify(prof)};
 const md=t=>esc(t).replace(/^#{1,6}\s*(.+)$/gm,'<b>$1</b>').replace(/\*\*(.+?)\*\*/g,'<b>$1</b>').replace(/^\s*[-*]\s+/gm,'• ').replace(/\n/g,'<br>');
 function draw(){const last=hist.length-1;
  $('#msgs').innerHTML=hist.map((m,i)=>`<div class="m ${m.role}">${md(m.content)}${m.action?`<br><button class="reopen" data-i="${i}">${TITLES[m.action.tool]} ↗</button>`:''}${i==last&&m.options?`<div class="qr">${m.options.map(o=>`<button data-o="${esc(o)}">${esc(o)}</button>`).join('')}</div>`:''}</div>`).join('');
  $('#msgs').querySelectorAll('.reopen').forEach(b=>b.onclick=()=>{const a=hist[+b.dataset.i].action;openTool(a.tool,a.prefill)});
  $('#msgs').querySelectorAll('.qr button').forEach(b=>b.onclick=()=>ask(b.dataset.o));
  $('#msgs').scrollTop=1e9;$('#prov').textContent='AI provider: '+prov}
 $('#cb-fab').onclick=()=>{$('#cb').classList.toggle('open');draw()};$('#cb-x').onclick=()=>$('#cb').classList.remove('open');
 $('#cb-new').onclick=()=>{hist=[{role:'assistant',content:'Hello! Welcome back to NutriCare 🥗 What would you like to know about nutrition today?'}];prof={};prov='Not used yet';save();draw()};
 async function ask(q){const prior=hist.slice(-8).map(m=>({role:m.role,content:m.content}));hist.forEach(m=>delete m.options);
  hist.push({role:'user',content:q});hist.push({role:'assistant',content:'NutriCare is preparing your answer...'});draw();let act=null,auto=true;
  try{const r=await(await fetch('/api/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,history:prior,profile:prof})})).json();
   const a=hist[hist.length-1];a.content=r.answer;prov=r.provider;prof=r.profile||prof;act=r.action||null;auto=r.auto!==false;
   if(act)a.action=act;if(r.options&&r.options.length)a.options=r.options}
  catch(_){hist[hist.length-1].content='Sorry, I could not reach the server. Please try again.'}
  save();draw();if(act&&auto)openTool(act.tool,act.prefill)}
 $('#cbf').onsubmit=e=>{e.preventDefault();const q=$('#q').value.trim();if(!q)return;$('#q').value='';ask(q)};
 document.querySelectorAll('.tools button').forEach(b=>b.onclick=()=>openTool(b.dataset.t));
 $('#mdl-x').onclick=closeTool;$('#mdl').onclick=e=>{if(e.target.id=='mdl')closeTool()};document.addEventListener('keydown',e=>{if(e.key=='Escape')closeTool()});
 draw();
})();
"""

BASE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>NutriCare - {{ title }}</title>
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&family=Newsreader:wght@600;700;800&display=swap" rel="stylesheet">
<style>{{ css|safe }}</style></head><body>
<div class="{{ 'dark' if dark else '' }}"><nav class="top"><a class="brand" href="/">NUTRICARE</a>
<div class="links">{% for p,l in [('home','Home'),('nutrition','Nutrition'),('bmi','BMI Calculator'),('meals','Food Recommendations')] %}
<a href="{{ '/' if p=='home' else '/'+p }}" class="{{ 'on' if active==p }}">{{ l }}</a>{% endfor %}</div><div class="avatar">👤</div></nav>
{% if dark %}{{ body|safe }}{% endif %}</div>{% if not dark %}{{ body|safe }}{% endif %}
<footer><div class="wrap"><span><b class="serif">NutriCare</b> &nbsp; Modern Indian Culinary Wellness</span><span>© 2026 NutriCare. All rights reserved.</span></div></footer>
<button id="cb-fab" aria-label="Chat"><svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/><path d="M9 11h.01M12 11h.01M15 11h.01"/></svg></button>
<div id="cb"><div class="cbh"><span style="font-size:24px">🥗</span><b>NutriCare Assistant<small>Your smart nutrition assistant</small></b><button id="cb-new">New chat</button><button id="cb-x">✕</button></div>
<div class="tools"><button data-t="bmi">⚖️ BMI</button><button data-t="daily">🔥 Daily Nutrition</button><button data-t="meals">🍽️ Meals</button><button data-t="food">🥑 Food Calculator</button></div>
<div id="msgs"></div>
<form class="cbf" id="cbf"><input id="q" placeholder="Type your nutrition question here..." autocomplete="off"><button>➤</button></form>
<div class="cap" id="prov"></div><div class="cap">General nutrition education. Not a substitute for professional medical advice.</div></div>
<div id='mdl'><div class='mbox'><div class='mh'><b id='mdl-t'></b><button id='mdl-x' aria-label='Close'>✕ Close</button></div><div id='mdl-b'></div></div></div>
<script>{{ js|safe }}</script>{{ extra|safe }}</body></html>"""

def page(active, title, body, dark=False, extra="", **ctx):
    return render_template_string(BASE, active=active, title=title, dark=dark, css=CSS, js=JS, extra=extra,
                                  body=render_template_string(body, img=img, local_img=local_img, nutrient_img=nutrient_img, **ctx))

# ------------------------------------------------------------------ PAGES
BANNERS = {
 1: ("fruit,colorful,citrus", "Antioxidant-Rich Harvest", "Vitamin C, Fiber & Phytonutrients"),
 2: ("indian,thali,food", "Wholesome Indian Thali", "Balanced carbs, protein & fats"),
 3: ("salad,vegetables,healthy", "Fresh Green Bowl", "Iron, Folate & Vitamin K"),
}
HOME = """
<section class="hero"><div class="wrap"><div><span class="pill">MODERN INDIAN CULINARY WELLNESS</span>
<h1>Nourish Your Body, <em>Transform Your Life</em></h1>
<p class="lead">Discover personalized nutrition rooted in wholesome ingredients, mindful balance, and everyday vitality. Built for your energy, immunity, and long-term well-being.</p>
<a class="btn" href="/nutrition">Explore Nutrition →</a> &nbsp; <a class="btn ghost" href="/bmi">🖩 Calculate BMI</a>
<div class="stats"><div><b>500+</b><span>Whole Foods</span></div><div><b>100%</b><span>Science Backed</span></div><div><b>24/7</b><span>AI Assistant</span></div></div></div>
<div><div class="banner" aria-label="NutriCare food image carousel">
<img class="banner-slide" src="/static/home/feature-1.jpg" alt="Fresh balanced nutrition bowl">
<img class="banner-slide" src="/static/home/feature-2.jpg" alt="Traditional Indian thali">
<img class="banner-slide" src="/static/home/feature-3.jpg" alt="Fresh healthy salad">
<div class="float"><div><b>Fresh &amp; Balanced Nutrition</b><small>Wholesome meals for everyday wellbeing</small></div></div>
</div></div></div></section>
<section class="sec" style="background:var(--cream);color:var(--ink)"><div class="wrap"><div class="head"><div><h2>Welcome to NutriCare</h2></div>
<p class="sub">Good nutrition is more than counting calories. It is the daily rhythm that fuels sustained energy, strengthens natural immunity, supports cell repair, and promotes lifelong vitality.</p></div>
<div class="g3">{% for ic,t,tag,p,k,v in cards %}<div class="card feat"><img class="fimg" src="{{ local_img('home', 'feature-' ~ (loop.index0+1), img(cimgs[loop.index0], loop.index0+60, 640, 320)) }}" alt="{{ t }}" loading="lazy" onerror="this.remove()"><div class="ic">{{ ic }}</div><small>{{ tag }}</small><h3>{{ t }}</h3><p>{{ p }}</p><div class="tag"><span>{{ k }}</span><span style="color:var(--or2)">{{ v }}</span></div></div>{% endfor %}</div></div></section>
<section class="sec" style="background:#fff;color:var(--ink)"><div class="wrap"><div class="head"><div><h2>Popular Indian Meals</h2></div>
<p class="sub">A taste of what you will find in our food recommendations: everyday regional dishes with their calories and protein.</p></div>
<div class="g3">{% for m in feat %}<a href="/meals" class="card meal"><div class="pic"><span class="em">{{ m.emoji }}</span><img src="{{ m.img }}" alt="{{ m.name }}" loading="lazy" onerror="this.remove()"><span class="t1">{{ '🟢 Veg' if m.veg else '🔴 Non-Veg' }}</span><span class="t2">{{ m.cat }}</span></div>
<div class="bd"><small class="rg">{{ m.region }}</small><h3>{{ m.name }}</h3><p>{{ m.serving }}</p><div class="ln"><b>{{ m.kcal }} kcal</b> &nbsp;·&nbsp; {{ m.protein }} g protein</div></div></a>{% endfor %}</div>
<p style="margin-top:26px"><a class="btn" href="/meals">See all food recommendations →</a></p></div></section>
<section class="sec" style="background:var(--cream);color:var(--ink)"><div class="wrap"><h2>Colourful Produce, Everyday Vitality</h2>
<p class="sub">Fruits and vegetables bring the vitamins, minerals and fibre that keep you energised.</p>
<div class="rb">
{% for e,name,nu in produce %}
<div class="rbi">
    <div class="pic">
        <span class="em" aria-label="{{ name }}">{{ e }}</span>
    </div>
    <b>{{ name }}</b>
    <span class="s">{{ nu.split(' · ')[0] }}</span>
</div>
{% endfor %}
</div></div></section>"""

NUTRITION = """
<section class="sec" style="padding-bottom:30px"><div class="wrap"><div class="head"><div><h2>Nourish Every Cell, Naturally</h2>
<p class="sub">Discover how everyday whole foods, mindful habits, and balanced Indian culinary traditions work together to fuel your immunity, energy, and long-term vitality.</p></div>
<div class="card" style="padding:12px 20px"><b class="serif" style="font-size:20px">{{ n|length }} Core Nutrients</b><br><small style="color:var(--mut)">DAILY SYNERGY</small></div></div>
<div class="g3">{% for i,(name,ty,what,foods) in enumerate(n) %}<div class="card nut"><div class="pic"><img src="{{ nutrient_img(name, img(foods[0][1]|lower|replace(' ',',')~',food', i+10, 600, 360)) }}" alt="{{ name }}" loading="lazy" onerror="this.style.display='none'"><span class="ty">{{ ty }}</span></div>
<div class="bd"><h3>{{ name }}</h3><p>{{ what }}</p><div class="fd"><b>Found in:</b> {% for e,f in foods %}{{ e }} {{ f }}{{ ' · ' if not loop.last }}{% endfor %}</div></div></div>{% endfor %}</div></div></section>
<section class="sec" style="padding-top:30px"><div class="wrap"><h2>Which Fruit or Vegetable Gives You What?</h2><p class="sub" style="margin-bottom:26px">Every item, one line: the key nutrients it is rich in.</p>
<div class="g4">
{% for i,(e,name,nu) in enumerate(fv) %}
<div class="card fv">
    <div class="fv-emoji" aria-label="{{ name }}">{{ e }}</div>
    <div>
        <b>{{ name }}</b>
        <span title="{{ nu }}">{{ nu }}</span>
    </div>
</div>
{% endfor %}
</div></div></section>"""

BMI = """
<section class="sec" style="padding-bottom:30px"><div class="wrap"><div class="head"><div><h2>BMI &amp; Calorie Planner</h2></div>
<p class="sub">Calibrate your daily energy and macronutrient targets around authentic, balanced Indian nutrition.</p></div>
<div class="bmi"><div class="card"><h3>Your Biometrics</h3><small style="color:var(--mut)">Enter your current measurements</small>
<div class="row"><div><label>Height (cm)</label><input id="h" type="number" value="172"></div><div><label>Weight (kg)</label><input id="w" type="number" value="66.3"></div></div>
<div class="row"><div><label>Age (yrs)</label><input id="a" type="number" value="28"></div><div><label>Gender</label><div class="seg" id="sx"><button class="on" data-v="male">Male</button><button data-v="female">Female</button></div></div></div>
<label>Activity level</label><select id="ac"><option value="sedentary">Sedentary (little or no exercise)</option><option value="light">Lightly Active (1-3 days/week)</option><option value="moderate" selected>Moderately Active (3-5 days/week)</option><option value="very">Very Active (6-7 days/week)</option><option value="extra">Extra Active (hard daily exercise)</option></select>
<label>Select your goal</label><div class="seg goals" id="gl"><button data-v="loss">Weight Loss</button><button class="on" data-v="maintain">Weight Maintain</button><button data-v="gain">Weight Gain</button></div>
<br><button class="btn full" id="calc">Calculate BMI &amp; Calories</button></div>
<div><div class="res"><small>BODY MASS INDEX</small> <span class="badge" id="cat" style="float:right"></span><div class="n" id="bv">--</div><div class="bar"><i id="pin" style="left:50%"></i></div><small>&lt;18.5 Under · 18.5-24.9 Normal · 25-29.9 Over · 30+ Obese</small><p id="adv" style="margin-top:12px;color:#d7dcea;font-size:14px"></p></div>
<div class="card" style="padding:20px;margin-top:18px"><div style="display:flex;gap:14px;align-items:center"><div class="ring" id="rg" style="--p:0"><span>kcal</span></div><div><small style="color:var(--mut)">DAILY TARGET</small><br><b class="serif" style="font-size:30px" id="tg">--</b> kcal<br><small id="gn" style="color:var(--mut)"></small></div></div>
<label>Calories for each goal (tap to choose)</label><div class="kc" id="kc"></div>
<label>Daily macronutrient targets</label><div id="mc"></div></div></div></div>
<div class="g3" id="ins" style="grid-template-columns:repeat(2,1fr);margin-top:22px"></div></div></section>"""

BMI_JS = """<script>
let sex='male',goal='maintain';const ADJ={loss:-500,maintain:0,gain:400},NAME={loss:'Weight Loss',maintain:'Weight Maintain',gain:'Weight Gain'};
document.querySelectorAll('#sx button').forEach(b=>b.onclick=()=>{sex=b.dataset.v;document.querySelectorAll('#sx button').forEach(x=>x.classList.toggle('on',x==b))});
document.querySelectorAll('#gl button').forEach(b=>b.onclick=()=>{goal=b.dataset.v;document.querySelectorAll('#gl button').forEach(x=>x.classList.toggle('on',x==b));if(window.done)run()});
async function run(){window.done=1;const w=+$('#w').value,h=+$('#h').value,a=+$('#a').value,ac=$('#ac').value,b=w/((h/100)**2);
 const kc={};for(const g in ADJ){kc[g]=Math.round(Math.max(calc(a,sex,w,h,ac,ADJ[g]),sex=='male'?1500:1200)/5)*5}
 $('#bv').textContent=b.toFixed(1);$('#cat').textContent=bmiCat(b);$('#pin').style.left=Math.min(97,Math.max(1,(b-15)/25*100))+'%';
 const rec=b<18.5?'gain':b>=25?'loss':'maintain';
 $('#adv').textContent=`For your BMI, the usual recommendation is: ${NAME[rec]}. Healthy range is 18.5 - 24.9.`;
 const t=kc[goal];$('#tg').textContent=t.toLocaleString();$('#gn').textContent=NAME[goal]+' - balanced energy for your goal.';$('#rg').style.setProperty('--p',100);localStorage.nc_target=t;
 $('#kc').innerHTML=Object.keys(kc).map(g=>`<div class="${g==goal?'on':''}" data-g="${g}"><small>${NAME[g]}</small><b>${kc[g].toLocaleString()}</b>kcal</div>`).join('');
 document.querySelectorAll('#kc div').forEach(d=>d.onclick=()=>{goal=d.dataset.g;document.querySelectorAll('#gl button').forEach(x=>x.classList.toggle('on',x.dataset.v==goal));run()});
 const M=[['Protein',t*.25/4,25],['Carbohydrates',t*.5/4,50],['Healthy Fats',t*.25/9,25]];
 $('#mc').innerHTML=M.map(m=>`<div class="mac"><div><span style="all:unset">${m[0]}</span><span style="all:unset">${Math.round(m[1])}g · ${m[2]}%</span></div><span><i style="width:${m[2]}%"></i></span></div>`).join('');
 const ms=await getMeals(),pool=ms.filter(m=>/lunch|dinner|breakfast/i.test(m.meal_category)&&m.calories_kcal>80);
 pool.sort((x,y)=>goal=='loss'?x.calories_kcal-y.calories_kcal:goal=='gain'?y.calories_kcal-x.calories_kcal:y.protein_g-x.protein_g);
 $('#ins').innerHTML=pool.slice(0,2).map(m=>`<div class="card meal"><div class="pic"><span class="em">${m.emoji}</span><img src="${m.img}" alt="${esc(m.food_name)}" loading="lazy" onerror="this.remove()"></div><div class="bd"><small class="rg">Meal inspiration · ${NAME[goal]}</small><h3>${esc(m.food_name)}</h3><p>${f1(m.protein_g)}g protein · ${Math.round(m.calories_kcal)} kcal per serving</p></div></div>`).join('')}
$('#calc').onclick=run;run();
</script>"""

MEALS = """
<section class="sec" style="padding-bottom:30px"><div class="wrap"><div class="head"><div><h2>Regional Indian Meal Recommendations</h2>
<p class="sub">Wholesome, nature-balanced dishes crafted from authentic regional kitchens, curated for sustained energy, gut health, and everyday vitality.</p></div>
<div class="card" style="padding:14px 20px;display:flex;gap:16px;align-items:center"><div><small style="color:var(--mut)">DAILY TARGET</small><br><b class="serif" style="font-size:26px" id="tg">2,050</b> kcal<br><small id="pl" style="color:var(--mut)">0 kcal planned</small></div><div class="ring" id="rg" style="--p:0"><span>0%</span></div></div></div>
<div class="card flt"><div><h4>DIETARY TYPE</h4><div class="chips" data-k="d"></div></div><div><h4>MEAL CATEGORY</h4><div class="chips" data-k="c"></div></div><div><h4>CUISINE REGION</h4><div class="chips" data-k="r"></div></div></div>
<p style="color:var(--mut);font-size:13px;margin-bottom:14px" id="cnt"></p><div class="g3" id="grid"></div></div></section>"""

MEALS_JS = """<script>
const F={d:'Any',c:'Any',r:'Any'},OPT={d:['Any','Vegetarian','Non-Vegetarian'],c:['Any','Breakfast','Lunch','Dinner','Snack','Fruit','Dairy'],r:['Any','South Indian','North Indian','West Indian','Other']};
let plan=JSON.parse(localStorage.nc_plan||'[]');const target=+localStorage.nc_target||2050;$('#tg').textContent=target.toLocaleString();
function ring(){const k=plan.reduce((s,m)=>s+m.calories_kcal,0),p=Math.min(100,Math.round(k/target*100));$('#pl').textContent=Math.round(k)+' kcal planned';$('#rg').style.setProperty('--p',p);$('#rg span').textContent=p+'%'}
document.querySelectorAll('.chips').forEach(c=>{const k=c.dataset.k;c.innerHTML=OPT[k].map(o=>`<button class="chip ${o=='Any'?'on':''}">${o=='Any'?'All':o}</button>`).join('');
 c.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>{F[k]=OPT[k][i];c.querySelectorAll('button').forEach(x=>x.classList.toggle('on',x==b));show()})});
async function show(){const ms=filt(await getMeals(),F.d,F.c,F.r);$('#cnt').textContent=`Showing ${ms.length} meals`;
 $('#grid').innerHTML=ms.map(m=>`<div class="card meal"><div class="pic"><span class="em">${m.emoji}</span><img src="${m.img}" alt="${esc(m.food_name)}" loading="lazy" onerror="this.remove()"><span class="t1">${isVeg(m)?'🟢 Veg':'🔴 Non-Veg'}</span><span class="t2">${esc(m.meal_category.split('/')[0])}</span></div>
 <div class="bd"><small class="rg">${esc(m.cuisine_region)}</small><h3>${esc(m.food_name)}</h3><p>${esc(m.serving_size)}</p>
 <div class="nv"><div><b>${Math.round(m.calories_kcal)}</b><small>Calories</small></div><div><b>${f1(m.protein_g)}g</b><small>Protein</small></div><div><b>${f1(m.carbohydrates_g)}g</b><small>Carbs</small></div><div><b>${f1(m.fat_g)}g</b><small>Fat</small></div></div>
 <button class="btn full add" data-id="${m.food_id}">${plan.some(p=>p.food_id==m.food_id)?'✓ Added':'🍽 Add to Daily Plan'}</button></div></div>`).join('');
 document.querySelectorAll('.add').forEach(b=>b.onclick=()=>{const m=MEALS.find(x=>x.food_id==b.dataset.id),i=plan.findIndex(p=>p.food_id==m.food_id);
  i<0?plan.push({food_id:m.food_id,calories_kcal:m.calories_kcal}):plan.splice(i,1);localStorage.nc_plan=JSON.stringify(plan);b.textContent=i<0?'✓ Added':'🍽 Add to Daily Plan';ring()})}
ring();show();
</script>"""

NUTRIENTS = [
 ("Protein","Macronutrient","Builds and repairs muscles, skin, enzymes and hormones, and keeps you full for longer.",[("🫛","Green peas"),("🥦","Broccoli"),("🍃","Spinach"),("🍈","Guava"),("🌽","Sweet corn")]),
 ("Carbohydrates","Macronutrient","The body's main fuel. Complex carbs release energy slowly for steady focus and stamina.",[("🍌","Banana"),("🥭","Mango"),("🍠","Sweet potato"),("🥔","Potato"),("🟣","Beetroot")]),
 ("Healthy Fats","Macronutrient","Support brain health, hormone balance and absorption of vitamins A, D, E and K.",[("🥑","Avocado"),("🥥","Coconut"),("🫒","Olives"),("🌰","Almonds")]),
 ("Dietary Fiber","Macronutrient","Keeps digestion regular, feeds gut bacteria and helps manage blood sugar and cholesterol.",[("🍈","Guava"),("🍎","Apple"),("🍐","Pear"),("🫛","Green peas"),("🥕","Carrot")]),
 ("Vitamin A","Micronutrient","Protects vision, skin and immunity. Plant sources provide beta-carotene, which the body converts.",[("🥕","Carrot"),("🥭","Mango"),("🍈","Papaya"),("🍠","Sweet potato"),("🍃","Spinach")]),
 ("Vitamin C","Micronutrient","An antioxidant that boosts immunity, builds collagen and helps absorb iron from plant foods.",[("🟢","Amla"),("🍈","Guava"),("🍊","Orange"),("🥝","Kiwi"),("🫑","Capsicum")]),
 ("Vitamin E","Micronutrient","A fat-soluble antioxidant that protects cells from damage and supports skin health.",[("🌰","Almonds"),("🥑","Avocado"),("🍃","Spinach"),("🥭","Mango")]),
 ("Vitamin K","Micronutrient","Essential for normal blood clotting and for building strong bones.",[("🍃","Spinach"),("🥦","Broccoli"),("🥬","Cabbage"),("🥬","Kale")]),
 ("Folate (B9)","Micronutrient","Needed for making DNA and red blood cells; especially important in early pregnancy.",[("🍃","Spinach"),("🟣","Beetroot"),("🥦","Broccoli"),("🍊","Orange"),("🥑","Avocado")]),
 ("Iron","Mineral","Forms haemoglobin that carries oxygen in blood. Pair with vitamin C for better absorption.",[("🍃","Spinach"),("🟣","Beetroot"),("🍎","Pomegranate"),("🌴","Dates"),("🥬","Amaranth leaves")]),
 ("Calcium","Mineral","Builds strong bones and teeth and supports muscle and nerve function.",[("🥬","Amaranth leaves"),("🍇","Figs"),("🥬","Okra"),("🥦","Broccoli"),("🥬","Kale")]),
 ("Potassium","Mineral","Balances body fluids, supports healthy blood pressure and normal muscle contraction.",[("🍌","Banana"),("🥥","Coconut water"),("🍠","Sweet potato"),("🍅","Tomato"),("🍃","Spinach")]),
 ("Magnesium","Mineral","Helps muscles relax, supports nerves, steady energy and healthy heart rhythm.",[("🍃","Spinach"),("🍌","Banana"),("🥑","Avocado"),("🎃","Pumpkin seeds"),("🌰","Almonds")]),
]
FV = [("🍊","Orange","Vitamin C · Folate · Fiber"),("🥭","Mango","Vitamin A · Vitamin C · Vitamin E"),("🍌","Banana","Potassium · Vitamin B6 · Carbs"),("🍈","Guava","Vitamin C · Fiber · Folate"),
 ("🍈","Papaya","Vitamin A · Vitamin C · Folate"),("🍎","Apple","Fiber · Vitamin C · Antioxidants"),("🍎","Pomegranate","Vitamin C · Vitamin K · Fiber"),("🥑","Avocado","Healthy Fats · Potassium · Vitamin E"),
 ("🍃","Spinach","Iron · Vitamin K · Vitamin A · Folate"),("🥕","Carrot","Vitamin A · Fiber · Vitamin K"),("🥦","Broccoli","Vitamin C · Vitamin K · Folate"),("🟣","Beetroot","Folate · Iron · Potassium"),
 ("🍠","Sweet potato","Vitamin A · Potassium · Fiber"),("🫛","Green peas","Protein · Fiber · Vitamin K"),("🍅","Tomato","Vitamin C · Potassium · Lycopene"),("🥥","Coconut","Healthy Fats · Fiber · Manganese")]
CARDS = [("⚡","Sustained Daily Energy","METABOLISM","Complex carbohydrates, healthy fats, and lean proteins work together to keep energy steady all day.","Glucose Stability","Steady"),
 ("🛡️","Immunity & Cellular Repair","DEFENSE","Micronutrient-dense fruits, spices, and whole grains deliver essential antioxidants that fortify your immune system.","Antioxidant Index","92%"),
 ("💛","Long-Term Vitality","LONGEVITY","Sustainable, culturally rooted meal habits support heart health, digestive harmony, and resilient well-being.","Vitality Score","High")]

@app.route("/")
def home():
    return page("home", "Home", HOME, dark=True, b=BANNERS[1], bn=1, cards=CARDS,
                cimgs=["oats,breakfast", "citrus,fruit", "indian,thali"], feat=featured_meals(),
                produce=[FV[i] for i in (0, 1, 3, 8, 9, 10, 11, 14)])

@app.route("/nutrition")
def nutrition():
    return page("nutrition", "Nutrition", NUTRITION, n=NUTRIENTS, fv=FV, enumerate=enumerate)

@app.route("/bmi")
def bmi():
    return page("bmi", "BMI Calculator", BMI, extra=BMI_JS)

@app.route("/meals")
def meals():
    return page("meals", "Food Recommendations", MEALS, extra=MEALS_JS)

if __name__ == "__main__":
    app.run(debug=True)