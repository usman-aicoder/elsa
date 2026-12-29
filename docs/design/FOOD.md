# Food — a week of breakfast, lunch and dinner

A new **Food** tab with the week's plan: breakfast, lunch and dinner for every day. Tap a meal to see its calories and recipe. Elsa builds the plan from the foods I usually eat, and I can ask her for something else at any time.

Status: **built** on `design-refresh` (2026-10-31). Not built yet: filling in a recipe from the web (§7).

---

## 1. Goals and non-goals

### Goals
- **A week plan:** breakfast, lunch and dinner for each day of the week. It's shown as a 7-day grid on a laptop and a day-by-day list on a phone.
- **Meal details:** tap a meal to see:
  - calories per serving
  - ingredients
  - steps
  - the day's total against my daily target
- **My foods:** the foods I usually eat. Each food is marked for breakfast, lunch and/or dinner, with calories and a recipe when known.
  - First asked during **onboarding**: tap the common foods you eat, or type your own.
  - Later added or removed in **Settings → Food**, which also holds the **daily calorie target** (the "diet plan").
- **Planned for me:** Elsa fills each new week from my foods. She varies the meals and stays close to the calorie target. "Plan again" redoes the week.
- **Ask for something else:**
  - On a meal: **Something else** (Elsa picks another), or **Choose** one of my foods.
  - In the chat box: "pasta for dinner on Friday" or "something else for lunch tomorrow". Elsa shows a card, and the plan changes after Save.
- **Linked to the rest of Elsa:**
  - The home **Dinner** tile shows today's three meals.
  - The morning briefing mentions tonight's dinner from the plan.
  - Qwen can answer "what's for lunch tomorrow?".

### Non-goals (for now)
- Shopping lists, pantry stock and prices.
- Nutrients other than calories (protein, carbs and so on).
- Portions per person. A food is one serving.
- Food photos.

---

## 2. Who does the planning, and why not Qwen

The Pi runs `qwen2.5:0.5b`. It's fine for short answers, but it can't reliably produce 21 meals that follow rules. Its calorie numbers would be guesses.

So the planning is **done by code**. It's quick, works without Ollama or the internet, and is easy to test:
- **Only my foods:** a meal slot only gets foods marked for that meal.
- **Variety:**
  - not the same food at the same meal two days in a row
  - not the same food twice in one day
  - foods used least this week come first
- **Calories:** when the target is set and the calories are known, each day's total stays as close to the target as the foods allow.
- **The same plan every time:** a small random tie-break, seeded by the week, so the same foods give the same plan until "Plan again" is pressed.

Qwen's part is reading. The plan for today and tomorrow goes into its facts, so questions about food get real answers.

## 3. Data file: `~/elsa-data/food.md`

```
# Food
## Diet
- calories: 2000
## Foods
- f-1a2b | Oatmeal with berries | breakfast | 350 | Oats, 1 dl; Milk, 2 dl; Berries, a handful | Bring the milk to a boil; Stir in the oats and cook for 3 minutes; Top with the berries
- f-3c4d | Lentil soup | lunch dinner | 380 | Red lentils, 2 dl; Onion, 1; ... | Fry the onion; ...
- f-5e6f | Pasta | dinner | |  |
## Plan
- 2026-11-02 | f-1a2b | f-3c4d | f-5e6f
- 2026-11-03 | f-1a2b | | f-3c4d
```

**Diet:** `calories: N`, the daily target (1000–5000). No line means no target.

**Food line:** `id | name | meals | calories | ingredients | steps`

| Field | Format |
|---|---|
| Meals | Space-separated: `breakfast`, `lunch`, `dinner`. At least one. |
| Calories | Per serving, 0–3000. Empty when unknown. |
| Ingredients | Separated by `;`. Empty when unknown. |
| Steps | Separated by `;`. Empty when unknown. |

**Plan line:** `date | breakfast | lunch | dinner`. Each slot is a food id or empty.
- There is one line per day, and only the days that have been planned.
- Days older than 8 weeks are dropped when the plan is next saved.

The usual data-file rules (PROJECT.md §7) apply:
- short IDs (`f-`)
- atomic writes and one lock per file
- unreadable lines are kept and shown as warnings
- the file is in the nightly backup

Limits:

| Item | Limit |
|---|---|
| Foods | 200 |
| Name | 1–60 characters |
| Ingredients | 20 per food, up to 80 characters each |
| Steps | 15 per food, up to 300 characters each |

No text may contain `|`. Ingredients and steps also may not contain `;`.

**First use:** if `food.md` doesn't exist, the dinner ideas from `preferences.md` become dinner foods. A dinner idea that matches a starter food (§4) takes its recipe and calories.

## 4. Starter foods

The backend ships about 25 common foods (`app/services/food_library.py`), each with calories, ingredients and steps. They include Swedish everyday food and South Asian home cooking: oatmeal, eggs and toast, paratha with omelette, chicken wrap, lentil soup, daal and rice, chicken biryani, chicken karahi, salmon with potatoes, meatballs with potatoes, Friday tacos, and more.
- Onboarding and Settings show them as chips to tap. A tapped chip is copied into `food.md`, recipe and all, and can then be edited.
- The calories are rough figures for one ordinary serving, and the page says so ("about 350 kcal").

## 5. API (`app/api/food.py`)

| Method and path | Purpose |
|---|---|
| `GET /api/food?week=YYYY-MM-DD` | Foods, diet, and the week (`start`, 7 days with three slots each and the day's total). This week and next week are planned automatically the first time they are opened, if there are foods. |
| `GET /api/food/library` | The starter foods |
| `PUT /api/food/diet` | `{calories: N or null}` |
| `POST /api/foods` | Add a food. 409 if one with that name already exists. |
| `PUT /api/foods/{id}` / `DELETE /api/foods/{id}` | Edit or remove a food. Removing it also empties its slots in the plan. |
| `POST /api/food/setup` | `{names: [...]}`: add starter foods by name, or new foods for custom names (onboarding) |
| `POST /api/food/plan` | `{week}`: plan the week again |
| `PUT /api/food/plan/{date}/{meal}` | `{food: id or null}` to choose a food, or `{swap: true}` for "something else" |

Writes go through `services/food.py`, as with Circles.

## 6. Chat: "pasta for dinner on Friday"

Needle has never seen a food tool, so these sentences are recognised **in code, before Needle** (`app/ai/food_words.py`), the same way edit and delete are refused today.
- **Asking for a food:** "pasta for dinner on Friday", "let's have biryani for lunch tomorrow", "for today lunch add fish and fries", "add soup to Friday's lunch", "today's lunch: soup", "change Friday's dinner to tacos".
- These work in both the home command box and the **Ask bubble**. The bubble checks a sentence with `POST /api/food/wish` (read only, instant) before sending it to Qwen; a food sentence becomes a card instead of an answer. Qwen is told it cannot change anything, so it no longer says "added" when nothing was.
- **Asking for something else:** "something else for lunch tomorrow", "another breakfast on Monday".
- The day is read with the existing `when` resolver. With no day given: today, or tomorrow when that meal has already passed.

The answer is a **card** ("Friday dinner: Pasta?") with the day, meal and food. Nothing changes until Save.
- A food that isn't in my list yet is added as a new food for that meal, without a recipe.
- "Something else" shows the food Elsa picked, and Save puts it in the plan.

## 7. Frontend

**Food tab (`/food`)**
- **Header:** "Food", the week picker (‹ week ›), "Plan again", and today's calories against the target.
- **Laptop:** a 7-column grid with breakfast, lunch and dinner rows. Today is outlined. Each day shows its calorie total at the bottom.
- **Phone:** one card per day with the three meals. The list starts at today.
- **Meal sheet:**
  - shows the name, meal, day, about N kcal, ingredients and numbered steps
  - buttons: **Something else**, **Change food**, **Edit recipe** and **Leave empty**
  - **Change food:** type any food ("Fish and fries"), or tap one of my foods or a common food for that meal. A new food is added to my foods.
  - **Something else** never runs dry: when my own foods for that meal have all been tried, it offers a common food (with its recipe) and adds it.
  - when there's no recipe: "No recipe yet", with Edit
- **Empty state:** with no foods yet, a "Pick the foods you eat" button that goes to Settings → Food.

**Settings → Food**
- **Daily calories:** a number field, or empty for no target.
- **My foods:** grouped by meal. Each food shows its name and kcal, with Edit and Remove.
- **Adding foods:** "Add food" opens the food form (name, meals, calories, ingredients and steps one per line). Below it are starter chips for the starter foods not yet added.

**Onboarding:** a "Food" step after Notes: "What do you usually eat?". It has starter chips grouped by meal and a box for your own. Saving adds them, and the first week is then planned.

**Home:** the Dinner tile becomes **Food today**: breakfast, lunch and dinner, with the day's kcal. Tapping a meal opens the Food tab. Without foods it keeps the old "Suggest another" dinner idea.

**Nav:** Food sits after Circles. It's in More on phones and tablets, and in the bar from 1024 px.

**Not built yet:** a "Fill in from the web" button on the food form. It would ask Perplexity for a short recipe and calories, sending only the food name, and show the answer in the form to check before saving.

## 8. Tests

**Backend**
- `food.md` reads back exactly as written, including empty fields and hand-typed spacing.
- Unreadable lines are kept and shown as warnings.
- First use copies the dinner ideas.
- The planner:
  - only uses foods for the right meal
  - never repeats a food at the same meal on consecutive days, when there are enough foods
  - stays near the target
  - gives the same plan for the same week, and a different one after "Plan again"
- Swapping a meal changes only that slot. Removing a food empties its slots.
- Chat sentences make the right card. "Change …" and "delete …" are still refused. Qwen's facts include today's meals.

**Frontend**
- The week grid and the meal sheet: kcal, ingredients and steps.
- Something else and Choose send the right requests.
- Settings: add and remove a food, and set the target.
- Onboarding: chosen foods are sent.
- The Food today tile.

## 9. Open questions
- Is one daily calorie target enough for the "diet plan", or do you also want a diet type (vegetarian, no pork, low carb) that hides foods that don't fit?
- Should the week plan itself be shown on the tablet display?
- Should "Fill in from the web" (§7) be built next?
