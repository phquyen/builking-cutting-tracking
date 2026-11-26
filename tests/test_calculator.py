import pytest

from core import guidelines as g
from core.calculator import Goal, maintenance_estimate, make_plan, resting_energy
from core.profile import Profile

# Three example profiles from the Step 1 checklist.
MALE_CUT = Profile("male", 30, 180, 80, "active")
FEMALE_BULK = Profile("female", 25, 165, 60, "sedentary")
MALE_MAINTAIN = Profile("male", 45, 175, 90, "vigorous")


def codes(plan):
    return {f.code for f in plan.flags}


# --- Resting energy (hand-calculated from Mifflin-St Jeor) ---------------------------


def test_resting_energy_male():
    # 10*80 + 6.25*180 - 5*30 + 5 = 1780
    assert resting_energy(MALE_CUT) == pytest.approx(1780.0)


def test_resting_energy_female():
    # 10*60 + 6.25*165 - 5*25 - 161 = 1345.25
    assert resting_energy(FEMALE_BULK) == pytest.approx(1345.25)


def test_maintenance_uses_pal_midpoint():
    # active band 1.70-1.99 -> 1.845; 1780 * 1.845 = 3284.1
    assert maintenance_estimate(MALE_CUT) == pytest.approx(3284.1)


# --- Example plans --------------------------------------------------------------------


def test_cut_plan():
    plan = make_plan(MALE_CUT, "cut", 0.75)
    assert plan.goal is Goal.CUT
    assert plan.weekly_change_kg == pytest.approx(-0.6)  # 0.75% of 80 kg
    # 0.6 kg * 7700 / 7 = 660 kcal/day deficit
    assert plan.target_kcal == pytest.approx(3284.1 - 660)
    assert plan.protein_g == pytest.approx(2.2 * 80)  # upper protein in a deficit
    assert plan.flags == []


def test_bulk_plan_defaults_to_midpoint_rate():
    plan = make_plan(FEMALE_BULK, "bulk")
    assert plan.rate_pct_per_week == pytest.approx(0.375)
    assert plan.weekly_change_kg == pytest.approx(0.225)
    assert plan.target_kcal > plan.maintenance_kcal
    assert plan.protein_g == pytest.approx(1.6 * 60)


def test_maintain_plan_has_no_change():
    plan = make_plan(MALE_MAINTAIN, "maintain", 2.0)  # rate ignored
    assert plan.weekly_change_kg == 0
    assert plan.target_kcal == pytest.approx(plan.maintenance_kcal)


@pytest.mark.parametrize("profile", [MALE_CUT, FEMALE_BULK, MALE_MAINTAIN])
@pytest.mark.parametrize("goal", list(Goal))
def test_macros_add_up_to_target(profile, goal):
    plan = make_plan(profile, goal)
    kcal = (
        plan.protein_g * g.KCAL_PER_G_PROTEIN
        + plan.fat_g * g.KCAL_PER_G_FAT
        + plan.carb_g * g.KCAL_PER_G_CARB
    )
    assert kcal == pytest.approx(plan.target_kcal)


# --- Safety ---------------------------------------------------------------------------


def test_aggressive_cut_is_clamped_and_explained():
    plan = make_plan(MALE_CUT, "cut", 2.0)
    assert plan.rate_pct_per_week == pytest.approx(g.CUT_RATE_PCT_PER_WEEK[1])
    assert "rate_clamped" in codes(plan)
    assert "muscle" in plan.flags[0].message  # says why


def test_aggressive_bulk_is_clamped():
    plan = make_plan(FEMALE_BULK, "bulk", 1.0)
    assert plan.rate_pct_per_week == pytest.approx(g.BULK_RATE_PCT_PER_WEEK[1])
    assert "rate_clamped" in codes(plan)


def test_slower_than_guideline_is_allowed():
    plan = make_plan(MALE_CUT, "cut", 0.25)
    assert plan.rate_pct_per_week == pytest.approx(0.25)
    assert plan.flags == []


def test_calorie_floor_raises_target():
    # REE = 450 + 937.5 - 300 - 161 = 926.5; maintenance ~1431; 1% cut -> ~936 < 1200
    small = Profile("female", 60, 150, 45, "sedentary")
    plan = make_plan(small, "cut", 1.0)
    assert plan.target_kcal == pytest.approx(g.CALORIE_FLOOR_KCAL["female"])
    assert "calorie_floor" in codes(plan)
    # Expected rate is recomputed from the floored target, so it's slower than asked.
    assert plan.rate_pct_per_week < 1.0


def test_low_carb_room_flagged_and_carbs_never_negative():
    # Very heavy: protein by total body weight eats the whole budget.
    heavy = Profile("male", 100, 120, 250, "sedentary")
    plan = make_plan(heavy, "cut", 1.0)
    assert "low_carb_room" in codes(plan)
    assert plan.carb_g >= 0


def test_age_outside_equation_range_flagged():
    plan = make_plan(Profile("male", 85, 175, 75, "sedentary"), "maintain")
    assert "age_outside_equation" in codes(plan)


def test_non_positive_rate_rejected():
    with pytest.raises(ValueError):
        make_plan(MALE_CUT, "cut", -0.5)
