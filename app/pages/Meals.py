"""Meals page: log a food, see what to add to reach this meal's share of the day."""

import streamlit as st

from core.calculator import make_plan
from core.foods import FoodInputError, load_foods, parse_food_input, to_portion
from core.meals import load_pairings, meal_budget, suggest_sides
from core.profile import Profile

st.title("Meals")
st.caption(
    "Not medical advice. Nutrient values: USDA FoodData Central (SR Legacy). "
    "Amounts are approximate."
)

foods, pairings = load_foods(), load_pairings()

with st.sidebar:
    st.header("Profile")
    sex = st.selectbox("Sex", ["male", "female"])
    age = st.number_input("Age (years)", 18, 100, 30)
    height = st.number_input("Height (cm)", 120.0, 230.0, 180.0)
    weight = st.number_input("Weight (kg)", 35.0, 250.0, 80.0)
    activity = st.selectbox("Activity", ["sedentary", "active", "vigorous"], index=1)
    goal = st.selectbox("Goal", ["cut", "maintain", "bulk"])

plan = make_plan(Profile(sex, int(age), height, weight, activity), goal)
st.write(
    f"Daily target: **{plan.target_kcal:.0f} kcal**, **{plan.protein_g:.0f} g protein**."
)
for flag in plan.flags:
    st.warning(flag.message)

c1, c2, c3 = st.columns(3)
logged_kcal = c1.number_input("Already eaten today (kcal)", 0.0, 10000.0, 0.0, step=50.0)
logged_protein = c2.number_input("Already eaten today (g protein)", 0.0, 500.0, 0.0, step=5.0)
meals_left = c3.number_input("Meals left incl. this one", 1, 10, 3)

text = st.text_input("What are you eating?", placeholder="200g beef cooked")
if not text:
    st.stop()

try:
    parsed = parse_food_input(text, foods)
    state = None
    if parsed.needs_state:
        state = st.radio(
            f"Was the {parsed.key.replace('_', ' ')} weighed raw or cooked? "
            "It changes the calories a lot.",
            [s.value for s in parsed.state_options],
            index=None,
            horizontal=True,
        )
        if state is None:
            st.stop()
    item = to_portion(parsed, foods, state)
except FoodInputError as err:
    st.error(str(err))
    st.stop()

budget = meal_budget(plan.target_kcal, plan.protein_g, logged_kcal, logged_protein, meals_left)
result = suggest_sides(item, budget, foods, pairings)

st.subheader("Suggestions")
st.write(result.note)
for i, option in enumerate(result.options, 1):
    st.markdown(f"**Option {i}.** {option.reason}")
st.caption(f"Source for {item.food.name}: USDA FDC {item.food.fdc_id}, {item.food.description}.")
