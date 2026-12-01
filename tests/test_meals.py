import pytest

from core import guidelines as g
from core.foods import Category, State, load_foods, parse_food_input, to_portion
from core.meals import MealBudget, load_pairings, meal_budget, suggest_sides

FOODS = load_foods()
PAIRINGS = load_pairings()


def portion(text):
    return to_portion(parse_food_input(text, FOODS), FOODS)


# --- Budget -----------------------------------------------------------------------------


def test_meal_budget_splits_remaining_over_meals_left():
    # (2200 - 900) / 2 = 650 kcal; (160 - 70) / 2 = 45 g
    assert meal_budget(2200, 160, 900, 70, meals_left=2) == MealBudget(650, 45)


def test_meal_budget_can_go_negative_when_day_is_used():
    assert meal_budget(2000, 150, 2300, 160, meals_left=1).kcal == pytest.approx(-300)


@pytest.mark.parametrize("kwargs", [{"meals_left": 0}, {"logged_kcal": -1}])
def test_meal_budget_rejects_bad_input(kwargs):
    args = {"day_kcal": 2000, "day_protein_g": 150, "logged_kcal": 0, "logged_protein_g": 0}
    with pytest.raises(ValueError):
        meal_budget(**(args | kwargs))


# --- Pairings ---------------------------------------------------------------------------


def test_pairings_reference_known_foods_and_work_both_ways():
    keys = {k for k, _ in FOODS}
    for food, sides in PAIRINGS.items():
        assert food in keys
        assert set(sides) <= keys
    assert "beef" in PAIRINGS["rice"]


# --- Suggestions ------------------------------------------------------------------------


def test_beef_gets_carb_plus_veg_options_closest_first():
    item = portion("200g beef cooked")
    budget = MealBudget(650, 45)
    s = suggest_sides(item, budget, FOODS, PAIRINGS)

    assert s.kcal_left == pytest.approx(650 - item.kcal)
    assert 1 <= len(s.options) <= 3
    gaps = [abs(item.kcal + o.kcal - budget.kcal) for o in s.options]
    assert gaps == sorted(gaps)
    assert gaps[0] < s.kcal_left  # the best option is closer than eating the beef alone
    for o in s.options:
        cats = [p.food.category for p in o.sides]
        assert cats == [Category.CARB, Category.VEG]
        assert all(p.food.key in PAIRINGS["beef"] for p in o.sides)
        assert all(p.food.state in (State.COOKED, State.READY) for p in o.sides)
        assert "kcal" in o.reason and "protein" in o.reason


def test_side_portions_are_half_steps_within_cap():
    s = suggest_sides(portion("100g chicken cooked"), MealBudget(900, 60), FOODS, PAIRINGS)
    for o in s.options:
        main = o.sides[0]
        n = main.grams / main.food.portion_g
        assert n <= g.SIDE_MAX_PORTIONS
        assert (n / g.SIDE_PORTION_STEP) == pytest.approx(round(n / g.SIDE_PORTION_STEP))


def test_cap_is_explained():
    s = suggest_sides(portion("50g chicken cooked"), MealBudget(2000, 60), FOODS, PAIRINGS)
    assert all("capped" in o.reason for o in s.options)


def test_over_budget_offers_vegetables_only_and_says_why():
    s = suggest_sides(portion("400g beef cooked"), MealBudget(700, 60), FOODS, PAIRINGS)
    assert s.kcal_left < 0
    assert "already uses" in s.note
    assert s.options
    assert all(p.food.category is Category.VEG for o in s.options for p in o.sides)


def test_small_remainder_offers_vegetables_only():
    item = portion("200g beef cooked")  # ~460 kcal
    s = suggest_sides(item, MealBudget(item.kcal + 40, 45), FOODS, PAIRINGS)
    assert "only vegetables" in s.note
    assert all(p.food.category is Category.VEG for o in s.options for p in o.sides)


def test_carb_item_gets_protein_sides():
    s = suggest_sides(portion("150g rice cooked"), MealBudget(650, 45), FOODS, PAIRINGS)
    assert s.options
    assert all(o.sides[0].food.category is Category.PROTEIN for o in s.options)


def test_unpaired_food_returns_note_not_error():
    s = suggest_sides(portion("100g oats cooked"), MealBudget(650, 45), FOODS, {})
    assert s.options == []
    assert "No paired" in s.note
