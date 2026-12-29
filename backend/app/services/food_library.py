"""Starter foods with a recipe and rough calories for one ordinary serving (FOOD.md §4).

Shown as chips in onboarding and Settings; a chosen one is copied into food.md, where it can
be edited like any other food.
"""

from app.storage.food import FoodIn


def _food(name: str, meals: str, calories: int, ingredients: str, steps: str) -> FoodIn:
    return FoodIn(
        name=name,
        meals=meals.split(),
        calories=calories,
        ingredients=[i.strip() for i in ingredients.split(";")],
        steps=[s.strip() for s in steps.split(";")],
    )


LIBRARY: list[FoodIn] = [
    # --- breakfast ---
    _food(
        "Oatmeal with berries", "breakfast", 350,
        "Rolled oats, 1 dl; Milk, 2.5 dl; Berries, a handful; Honey, 1 tsp; Salt, a pinch",
        "Bring the milk and salt to a boil; Stir in the oats and simmer for 3-4 minutes, "
        "stirring; Top with the berries and the honey",
    ),
    _food(
        "Boiled eggs and toast", "breakfast", 380,
        "Eggs, 2; Wholegrain bread, 2 slices; Butter, 1 tsp; Tomato or cucumber, a few slices",
        "Boil the eggs for 7 minutes and cool them in cold water; Toast the bread and butter "
        "it; Serve the eggs with the toast and vegetables",
    ),
    _food(
        "Yoghurt with granola", "breakfast", 330,
        "Greek or Turkish yoghurt, 2 dl; Granola, 0.5 dl; Banana or apple, half",
        "Spoon the yoghurt into a bowl; Slice the fruit on top; Sprinkle with the granola",
    ),
    _food(
        "Cheese and cucumber sandwich", "breakfast lunch", 320,
        "Crispbread or wholegrain bread, 2 slices; Butter, 1 tsp; Cheese, 2 slices; "
        "Cucumber, a few slices; Bell pepper, a few strips",
        "Butter the bread; Add the cheese, cucumber and pepper",
    ),
    _food(
        "Paratha with omelette", "breakfast", 560,
        "Frozen or homemade paratha, 1; Eggs, 2; Onion, a quarter; Green chilli, 1; "
        "Fresh coriander, a little; Salt; Oil, 1 tsp",
        "Chop the onion, chilli and coriander and beat them with the eggs and salt; Fry the "
        "omelette in the oil on medium heat and fold it; Cook the paratha in a dry pan until "
        "golden on both sides; Serve together, with tea",
    ),
    _food(
        "Banana smoothie", "breakfast", 290,
        "Banana, 1; Milk or oat milk, 2 dl; Plain yoghurt, 1 dl; Rolled oats, 2 tbsp; "
        "Cinnamon, a pinch",
        "Put everything in a blender; Blend until smooth and drink straight away",
    ),
    _food(
        "Pancakes with jam", "breakfast", 450,
        "Flour, 1 dl; Milk, 2 dl; Egg, 1; Salt, a pinch; Butter for frying; Jam, 2 tbsp",
        "Whisk the flour with half the milk until smooth, then whisk in the rest and the egg "
        "and salt; Fry thin pancakes in a little butter, about a minute per side; Serve with "
        "the jam",
    ),
    # --- lunch ---
    _food(
        "Chicken wrap", "lunch", 520,
        "Tortilla, 1 large; Cooked chicken, 100 g; Lettuce, a handful; Tomato, half; "
        "Cucumber, a few slices; Yoghurt or garlic sauce, 2 tbsp",
        "Warm the tortilla in a dry pan; Spread the sauce over it; Add the chicken and "
        "vegetables; Roll it up tightly and cut it in half",
    ),
    _food(
        "Tuna sandwich", "lunch", 430,
        "Wholegrain bread, 2 slices; Tuna in water, 1 small can; Mayonnaise or yoghurt, "
        "1 tbsp; Red onion, a little; Lettuce, a few leaves",
        "Drain the tuna and mix it with the mayonnaise and chopped onion; Spread it on the "
        "bread with the lettuce and close the sandwich",
    ),
    _food(
        "Chicken salad", "lunch dinner", 420,
        "Cooked chicken, 120 g; Mixed salad, 2 handfuls; Cherry tomatoes, 6; Cucumber, half; "
        "Feta cheese, 30 g; Olive oil, 1 tbsp; Lemon juice, 1 tbsp",
        "Slice the chicken and the vegetables; Mix the oil, lemon juice, salt and pepper; "
        "Toss everything together and crumble the feta on top",
    ),
    _food(
        "Pasta salad", "lunch", 480,
        "Pasta, 75 g dry; Cherry tomatoes, 6; Cucumber, a quarter; Sweetcorn, 2 tbsp; "
        "Ham or chicken, 50 g; Pesto or olive oil, 1 tbsp",
        "Cook the pasta, rinse it in cold water and drain; Chop the vegetables and the ham; "
        "Mix everything with the pesto and season",
    ),
    _food(
        "Vegetable soup with bread", "lunch", 350,
        "Carrot, 1; Potato, 1; Leek, a piece; Vegetable stock, 4 dl; Crème fraîche, 1 tbsp; "
        "Bread, 1 slice",
        "Chop the vegetables and fry them for a few minutes; Add the stock and simmer for "
        "15 minutes; Blend until smooth and stir in the crème fraîche; Serve with the bread",
    ),
    _food(
        "Daal and rice", "lunch dinner", 550,
        "Red lentils, 1 dl; Rice, 0.75 dl; Onion, half; Garlic, 1 clove; Tomato, 1; "
        "Turmeric, chilli and cumin, a little each; Oil, 1 tbsp",
        "Boil the lentils with the turmeric and salt in 4 dl water for 15 minutes; Cook the "
        "rice; Fry the onion, garlic and cumin in the oil, add the tomato and chilli; Stir "
        "this into the lentils and serve with the rice",
    ),
    _food(
        "Lentil soup", "lunch dinner", 380,
        "Red lentils, 1 dl; Onion, half; Carrot, 1; Garlic, 1 clove; Vegetable stock, 4 dl; "
        "Cumin, 1 tsp; Lemon, a wedge",
        "Fry the onion, carrot and garlic for a few minutes; Add the lentils, cumin and stock "
        "and simmer for 20 minutes; Blend part of the soup and serve with lemon",
    ),
    # --- dinner ---
    _food(
        "Chicken biryani", "dinner", 650,
        "Basmati rice, 1 dl; Chicken thigh, 150 g; Onion, 1; Yoghurt, 2 tbsp; Biryani "
        "masala, 1 tbsp; Tomato, 1; Fresh mint and coriander; Oil, 1 tbsp",
        "Marinate the chicken in the yoghurt and masala for 30 minutes; Fry the sliced onion "
        "golden, then cook the chicken and tomato until done; Parboil the rice for 6 minutes "
        "and drain; Layer the rice over the chicken with the herbs, cover tightly and cook on "
        "low heat for 15 minutes",
    ),
    _food(
        "Chicken karahi with naan", "dinner", 720,
        "Chicken, 150 g; Tomatoes, 2; Ginger and garlic, 1 tsp each; Green chilli, 1; "
        "Karahi masala, 1 tbsp; Oil, 1 tbsp; Naan, 1",
        "Fry the chicken in the oil until it changes colour; Add the ginger, garlic and "
        "chopped tomatoes and cook until the tomatoes break down; Add the masala and chilli "
        "and cook until the oil separates; Serve hot with the naan",
    ),
    _food(
        "Chicken curry with rice", "dinner", 620,
        "Chicken, 150 g; Onion, 1; Tomato, 1; Yoghurt, 2 tbsp; Curry powder, 1 tbsp; "
        "Garlic and ginger, 1 tsp each; Rice, 0.75 dl; Oil, 1 tbsp",
        "Fry the onion until soft, add the garlic, ginger and curry powder; Add the chicken "
        "and tomato and cook for 10 minutes; Stir in the yoghurt and simmer for 10 more "
        "minutes; Serve with the rice",
    ),
    _food(
        "Salmon with potatoes", "dinner", 600,
        "Salmon fillet, 125 g; Potatoes, 3 small; Broccoli, a handful; Lemon, a wedge; "
        "Butter, 1 tsp; Dill",
        "Boil the potatoes for 15-20 minutes; Bake the salmon at 200 °C for 12-15 minutes; "
        "Steam the broccoli for 4 minutes; Serve with the butter, dill and lemon",
    ),
    _food(
        "Meatballs with potatoes", "dinner", 680,
        "Meatballs, 8; Potatoes, 3 small; Cream sauce, 1 dl; Lingonberry jam, 1 tbsp; "
        "Pickled cucumber",
        "Boil the potatoes for 15-20 minutes; Brown the meatballs in a pan; Pour in the "
        "sauce and warm through; Serve with the jam and pickled cucumber",
    ),
    _food(
        "Spaghetti bolognese", "dinner", 650,
        "Spaghetti, 90 g; Minced beef, 100 g; Onion, half; Garlic, 1 clove; Crushed "
        "tomatoes, 2 dl; Oregano; Parmesan, 1 tbsp",
        "Fry the onion and garlic, then brown the mince; Add the tomatoes and oregano and "
        "simmer for 15 minutes; Cook the spaghetti; Serve the sauce on the spaghetti with "
        "the parmesan",
    ),
    _food(
        "Friday tacos", "dinner", 620,
        "Taco shells or tortillas, 3; Minced meat or chicken, 100 g; Taco spice, 1 tbsp; "
        "Lettuce, tomato, cucumber and sweetcorn; Grated cheese, 2 tbsp; Salsa, 2 tbsp",
        "Brown the mince with the taco spice and a little water; Warm the shells; Chop the "
        "vegetables; Fill the shells at the table with the mince, vegetables, cheese and salsa",
    ),
    _food(
        "Vegetable stir-fry with rice", "dinner", 500,
        "Mixed vegetables, 250 g; Tofu or chicken, 100 g; Soy sauce, 2 tbsp; Garlic and "
        "ginger, 1 tsp each; Rice, 0.75 dl; Oil, 1 tbsp",
        "Cook the rice; Fry the tofu or chicken in the oil on high heat; Add the garlic, "
        "ginger and vegetables and stir-fry for 4-5 minutes; Add the soy sauce and serve "
        "with the rice",
    ),
    _food(
        "Fish with rice and vegetables", "dinner", 520,
        "White fish fillet, 125 g; Rice, 0.75 dl; Carrots and peas, a handful each; Lemon, "
        "a wedge; Butter, 1 tsp",
        "Cook the rice; Fry the fish in the butter for 3-4 minutes per side; Boil the "
        "vegetables for 4 minutes; Serve with the lemon",
    ),
    _food(
        "Chickpea curry", "lunch dinner", 520,
        "Chickpeas, 1 can; Onion, 1; Crushed tomatoes, 2 dl; Coconut milk, 1 dl; Garam "
        "masala, 1 tbsp; Spinach, a handful; Rice or bread",
        "Fry the onion with the garam masala; Add the chickpeas, tomatoes and coconut milk "
        "and simmer for 15 minutes; Stir in the spinach until it wilts; Serve with rice or "
        "bread",
    ),
]  # fmt: skip


def find(name: str) -> FoodIn | None:
    key = name.casefold().strip()
    return next((f for f in LIBRARY if f.name.casefold() == key), None)
