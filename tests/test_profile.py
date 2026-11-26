import pytest

from core.profile import Activity, Profile, Sex


def test_strings_are_coerced_to_enums():
    p = Profile("female", 25, 165, 60, "sedentary")
    assert p.sex is Sex.FEMALE
    assert p.activity is Activity.SEDENTARY


@pytest.mark.parametrize(
    "kwargs",
    [
        {"age_years": 16},  # minor
        {"height_cm": 1.8},  # metres instead of cm
        {"weight_kg": 400},  # typo
        {"body_fat_pct": 0.2},  # fraction instead of percent
    ],
)
def test_invalid_inputs_rejected(kwargs):
    base = dict(sex="male", age_years=30, height_cm=180, weight_kg=80, activity="active")
    base.update(kwargs)
    with pytest.raises(ValueError):
        Profile(**base)


def test_unknown_sex_or_activity_rejected():
    with pytest.raises(ValueError):
        Profile("other", 30, 180, 80, "active")
    with pytest.raises(ValueError):
        Profile("male", 30, 180, 80, "couch")
