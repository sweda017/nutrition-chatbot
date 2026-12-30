# NutriCare Chatbot
Nutrition and meal website with a chatbot.

**Tools:** Python, Flask, pandas, Groq / OpenRouter AI

## Run
    pip install -r requirements.txt
    copy .env.example .env      (add your own keys)
    python chatbot.py

Open http://127.0.0.1:5000

## Data
- `nutricare_food_database_58_items.csv`: used by the chatbot
- `nutrition.py`: builds the 800-food file from IFCT 2017 and USDA FoodData Central data
- `fetch_meal_images.py`: optional, downloads dish photos from Wikipedia (keep attribution)

## Screenshots
Add screenshots here.
