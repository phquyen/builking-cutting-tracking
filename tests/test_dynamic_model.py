import pytest

from core import guidelines as g
from core.calculator import maintenance_estimate, make_plan
from core.dynamic_model import (
    BodyComposition,
    energy_expenditure,
    energy_per_kg_change,
    init_params,
    lean_fraction,
    lean_share_of_weight_change,
    simulate,
    stored_energy_kcal,
)
from core.profile import Profile

MALE = Profile("male", 30, 180, 80, "active", body_fat_pct=20)  # F = 16 kg, L = 64 kg
LEAN_MALE = Profile("male", 30, 180, 80, "active", body_fat_pct=10)
DAYS = 84  # 12 weeks


def run(profile, intake, days=DAYS, **kw):
    params = init_params(profile, **kw)
    return simulate(BodyComposition.from_profile(profile), [intake] * days, params)


# --- Parts 1-3: components, stored energy, deficit split --------------------------------


def test_body_from_profile_splits_weight():
    body = BodyComposition.from_profile(MALE)
    assert (body.fat_kg, body.lean_kg, body.weight_kg) == pytest.approx((16, 64, 80))


def test_body_fat_is_required():
    with pytest.raises(ValueError, match="body_fat_pct"):
        BodyComposition.from_profile(Profile("male", 30, 180, 80, "active"))


def test_lean_fraction_hand_calculated():
    # C = 10.4 * 1800 / 9400 = 1.9915; p(F=10) = 1.9915 / 11.9915 = 0.1661
    assert lean_fraction(10.0) == pytest.approx(0.1661, abs=1e-4)


def test_leaner_people_lose_a_bigger_lean_share():
    assert lean_fraction(8) > lean_fraction(16) > lean_fraction(30)


def test_energy_per_kg_between_lean_and_fat_and_rises_with_fat():
    assert g.LEAN_ENERGY_KCAL_PER_KG < energy_per_kg_change(16) < g.FAT_ENERGY_KCAL_PER_KG
    assert energy_per_kg_change(8) < energy_per_kg_change(16) < energy_per_kg_change(30)


def test_energy_per_kg_hand_calculated():
    # p(16) = 1.9915 / 17.9915 = 0.11069
    # 1 / (0.88931/9400 + 0.11069/1800) = 1 / (9.4607e-5 + 6.1494e-5) = 6406
    assert energy_per_kg_change(16) == pytest.approx(6406, abs=1)


@pytest.mark.parametrize("fat_kg", [8.0, 16.0, 30.0])
def test_lean_share_by_mass_equals_forbes_slope(fat_kg):
    assert lean_share_of_weight_change(fat_kg) == pytest.approx(
        g.FORBES_CONSTANT_KG / (g.FORBES_CONSTANT_KG + fat_kg)
    )


def test_simulated_loss_matches_energy_per_kg():
    # One day's weight change equals the balance divided by energy per kg.
    df = run(MALE, 2600, days=1)
    assert df.weight_kg[1] - df.weight_kg[0] == pytest.approx(
        df.balance_kcal[0] / energy_per_kg_change(16), rel=1e-9
    )


# --- Part 4: energy burned --------------------------------------------------------------


def test_day0_expenditure_matches_step1_maintenance():
    params = init_params(MALE)
    body = BodyComposition.from_profile(MALE)
    maintenance = maintenance_estimate(MALE)
    assert energy_expenditure(body, maintenance, params) == pytest.approx(maintenance)


def test_calibrates_to_a_learned_maintenance():
    params = init_params(MALE, maintenance_kcal=3000)
    body = BodyComposition.from_profile(MALE)
    assert energy_expenditure(body, 3000, params) == pytest.approx(3000)


def test_eating_less_lowers_expenditure_on_day_one():
    # TEF and adaptive thermogenesis fall with intake.
    params = init_params(MALE)
    body = BodyComposition.from_profile(MALE)
    m = maintenance_estimate(MALE)
    assert energy_expenditure(body, m - 500, params) < m


def test_negative_intake_rejected():
    params = init_params(MALE)
    with pytest.raises(ValueError):
        energy_expenditure(BodyComposition.from_profile(MALE), -1, params)


# --- Part 5: daily update ---------------------------------------------------------------


def test_eating_maintenance_keeps_weight_stable():
    df = run(MALE, maintenance_estimate(MALE), days=365)
    assert df.weight_kg.iloc[-1] == pytest.approx(80, abs=1e-6)


def test_energy_is_conserved():
    # Change in stored energy equals the summed daily balance (exact for Euler steps).
    df = run(MALE, 2600)
    start = BodyComposition(df.fat_kg.iloc[0], df.lean_kg.iloc[0])
    end = BodyComposition(df.fat_kg.iloc[-1], df.lean_kg.iloc[-1])
    assert stored_energy_kcal(end) - stored_energy_kcal(start) == pytest.approx(
        df.balance_kcal.sum(), rel=1e-9
    )


def test_loss_slows_at_fixed_intake():
    df = run(MALE, make_plan(MALE, "cut").target_kcal)
    w = df.weight_kg
    first_week, last_week = w[0] - w[7], w[DAYS - 7] - w[DAYS]
    assert first_week > last_week > 0


def test_model_loses_less_than_static_7700_rule():
    # The static rule keeps the day-0 deficit forever; the model's deficit shrinks.
    target = make_plan(MALE, "cut").target_kcal
    static_loss = (maintenance_estimate(MALE) - target) * DAYS / g.KCAL_PER_KG_BODY_WEIGHT
    model_loss = 80 - run(MALE, target).weight_kg.iloc[-1]
    assert 0 < model_loss < static_loss


def test_leaner_person_loses_more_lean_mass():
    lean_share = {}
    for name, prof in [("lean", LEAN_MALE), ("avg", MALE)]:
        df = run(prof, maintenance_estimate(prof) - 600)
        lean_share[name] = (df.lean_kg[0] - df.lean_kg.iloc[-1]) / (
            df.weight_kg[0] - df.weight_kg.iloc[-1]
        )
    assert lean_share["lean"] > lean_share["avg"] > 0


def test_adaptive_thermogenesis_reduces_loss():
    target = make_plan(MALE, "cut").target_kcal
    with_at = 80 - run(MALE, target).weight_kg.iloc[-1]
    without_at = 80 - run(MALE, target, adaptive_thermogenesis=False).weight_kg.iloc[-1]
    assert 0 < with_at < without_at


def test_surplus_gains_weight():
    df = run(MALE, make_plan(MALE, "bulk").target_kcal)
    assert df.weight_kg.iloc[-1] > 80
    assert df.fat_kg.iloc[-1] > 16 and df.lean_kg.iloc[-1] > 64


def test_simulate_output_shape():
    df = run(MALE, 2600, days=10)
    assert len(df) == 11
    assert list(df.columns) == [
        "day", "fat_kg", "lean_kg", "weight_kg", "intake_kcal", "ee_kcal", "balance_kcal"
    ]
    assert df.intake_kcal.isna().iloc[-1]
