import pytest

from core.foods import (
    Category,
    FoodInputError,
    State,
    as_eaten,
    load_foods,
    parse_food_input,
    states_for,
    to_portion,
)

FOODS = load_foods()


# --- Snapshot integrity -----------------------------------------------------------------


def test_snapshot_loads_all_foods():
    assert len(FOODS) == 27
    assert len({f.fdc_id for f in FOODS.values()}) == 27


def test_every_food_has_a_served_form_with_a_household_portion():
    for key in {k for k, _ in FOODS}:
        food = as_eaten(FOODS, key)
        assert food.portion_g and food.portion_g > 0, key
        assert food.portion_label, key


def test_cooked_beef_matches_usda_snapshot():
    # USDA FDC 171794: ground beef 90/10, crumbles, pan-browned.
    beef = FOODS[("beef", State.COOKED)]
    assert beef.fdc_id == 171794
    assert beef.kcal_per_100g == pytest.approx(230)
    assert beef.category is Category.PROTEIN


def test_raw_and_cooked_differ():
    # The reason the parser insists on raw vs cooked.
    raw, cooked = FOODS[("rice", State.RAW)], FOODS[("rice", State.COOKED)]
    assert raw.kcal_per_100g > 2 * cooked.kcal_per_100g


# --- Parsing ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, grams, key, state",
    [
        ("200g beef cooked", 200, "beef", State.COOKED),
        ("cooked rice 150 g", 150, "rice", State.COOKED),
        ("0.2kg salmon raw", 200, "salmon", State.RAW),
        ("200 gr ground beef raw", 200, "beef", State.RAW),
        ("100 grams Green Beans boiled", 100, "green_beans", State.COOKED),
        ("80g dry pasta", 80, "pasta", State.RAW),
        ("64g bread", 64, "bread", State.READY),  # single form: no state needed
        ("100g salad raw", 100, "salad", State.READY),  # state word ignored for single form
    ],
)
def test_parse_valid(text, grams, key, state):
    p = parse_food_input(text, FOODS)
    assert (p.grams, p.key, p.state) == (pytest.approx(grams), key, state)
    assert not p.needs_state


def test_parse_without_state_asks_instead_of_guessing():
    p = parse_food_input("200g beef", FOODS)
    assert p.needs_state
    assert set(p.state_options) == {State.RAW, State.COOKED}
    with pytest.raises(FoodInputError, match="raw or cooked"):
        to_portion(p, FOODS)
    assert to_portion(p, FOODS, "cooked").kcal == pytest.approx(460)  # 230 kcal/100 g * 2


@pytest.mark.parametrize(
    "text, match",
    [
        ("beef cooked", "No amount"),
        ("0g beef cooked", "more than 0"),
        ("200g unicorn", "Unknown food"),
        ("200g beef raw cooked", "both raw and cooked"),
    ],
)
def test_parse_errors(text, match):
    with pytest.raises(FoodInputError, match=match):
        parse_food_input(text, FOODS)


def test_portion_macros_scale_with_grams():
    p = to_portion(parse_food_input("50g chicken cooked", FOODS), FOODS)
    food = FOODS[("chicken", State.COOKED)]
    assert p.protein_g == pytest.approx(food.protein_g_per_100g / 2)
    assert p.fat_g == pytest.approx(food.fat_g_per_100g / 2)
    assert p.carb_g == pytest.approx(0)


def test_states_for_unknown_key_is_empty():
    assert states_for(FOODS, "unicorn") == ()
