"""Static population-formula calculator: the starting estimate before any logs exist.

Later steps replace the maintenance estimate with one learned from the user's own logs.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

from core import guidelines as g
from core.profile import Profile


class Goal(StrEnum):
    CUT = "cut"
    MAINTAIN = "maintain"
    BULK = "bulk"


@dataclass(frozen=True)
class Flag:
    """A safety or caveat message attached to a plan. Always says why."""

    code: str
    message: str


@dataclass(frozen=True)
class Plan:
    """Daily targets for a phase.

    Attributes:
        goal: Phase type.
        maintenance_kcal: Estimated maintenance energy, kcal/day.
        target_kcal: Daily calorie target, kcal/day.
        rate_pct_per_week: Planned weight-change magnitude, % body weight per week
            (0 for maintenance). Reflects any clamping.
        weekly_change_kg: Expected weekly change in kg (negative for a cut).
        protein_g, fat_g, carb_g: Daily macronutrient targets in grams.
        flags: Safety and caveat messages.
    """

    goal: Goal
    maintenance_kcal: float
    target_kcal: float
    rate_pct_per_week: float
    weekly_change_kg: float
    protein_g: float
    fat_g: float
    carb_g: float
    flags: list[Flag] = field(default_factory=list)


def resting_energy(profile: Profile) -> float:
    """Resting energy expenditure via Mifflin-St Jeor (1990), kcal/day.

    Example:
        Male, 30 y, 180 cm, 80 kg -> 10*80 + 6.25*180 - 5*30 + 5 = 1780 kcal/day.
    """
    return (
        g.MSJ_WEIGHT_COEF * profile.weight_kg
        + g.MSJ_HEIGHT_COEF * profile.height_cm
        + g.MSJ_AGE_COEF * profile.age_years
        + g.MSJ_SEX_OFFSET[profile.sex.value]
    )


def activity_multiplier(profile: Profile) -> float:
    """Midpoint of the FAO/WHO/UNU 2004 PAL band for the profile's activity."""
    lo, hi = g.PAL_BANDS[profile.activity.value]
    return (lo + hi) / 2


def maintenance_estimate(profile: Profile) -> float:
    """Population estimate of maintenance energy, kcal/day: REE x PAL."""
    return resting_energy(profile) * activity_multiplier(profile)


def make_plan(profile: Profile, goal: Goal | str, rate_pct_per_week: float | None = None) -> Plan:
    """Build daily calorie and macro targets for a cut, bulk or maintenance phase.

    Args:
        profile: The person's baseline measurements.
        goal: "cut", "maintain" or "bulk".
        rate_pct_per_week: Desired weight-change magnitude as % of body weight per week
            (always positive; direction comes from ``goal``). Defaults to the midpoint of
            the guideline range. Rates faster than the guideline maximum are clamped.
            Ignored for maintenance.

    Returns:
        A ``Plan`` with targets and any safety flags.

    Example:
        >>> p = Profile("male", 30, 180, 80, "active")
        >>> make_plan(p, "cut", 0.75).weekly_change_kg
        -0.6
    """
    goal = Goal(goal)
    flags: list[Flag] = []

    flags.extend(_age_caveat(profile))

    rate = _resolve_rate(goal, rate_pct_per_week, flags)
    sign = {Goal.CUT: -1, Goal.MAINTAIN: 0, Goal.BULK: 1}[goal]
    weekly_change_kg = sign * profile.weight_kg * rate / 100

    maintenance = maintenance_estimate(profile)
    daily_delta = weekly_change_kg * g.KCAL_PER_KG_BODY_WEIGHT / g.DAYS_PER_WEEK
    target = maintenance + daily_delta

    floor = g.CALORIE_FLOOR_KCAL[profile.sex.value]
    if target < floor:
        flags.append(
            Flag(
                "calorie_floor",
                f"Target {target:.0f} kcal/day is below the {floor:.0f} kcal/day floor for "
                "an unsupervised plan, so it was raised to the floor. Expected loss will be "
                "slower than requested.",
            )
        )
        target = floor
        weekly_change_kg = (target - maintenance) * g.DAYS_PER_WEEK / g.KCAL_PER_KG_BODY_WEIGHT
        rate = abs(weekly_change_kg) / profile.weight_kg * 100

    protein_lo, protein_hi = g.PROTEIN_G_PER_KG
    protein_per_kg = protein_hi if goal is Goal.CUT else protein_lo
    protein_g = protein_per_kg * profile.weight_kg
    fat_g = target * g.FAT_ENERGY_FRACTION_DEFAULT / g.KCAL_PER_G_FAT
    carb_kcal = target - protein_g * g.KCAL_PER_G_PROTEIN - fat_g * g.KCAL_PER_G_FAT

    if carb_kcal < 0:
        # Protein + fat already exceed target; trim fat to the AMDR minimum first.
        fat_g = target * g.FAT_ENERGY_FRACTION_RANGE[0] / g.KCAL_PER_G_FAT
        carb_kcal = max(0.0, target - protein_g * g.KCAL_PER_G_PROTEIN - fat_g * g.KCAL_PER_G_FAT)
        flags.append(
            Flag(
                "low_carb_room",
                "Protein and fat targets use almost all of the calorie budget, so fat was "
                "set to the minimum recommended share and carbohydrate is very low.",
            )
        )

    return Plan(
        goal=goal,
        maintenance_kcal=maintenance,
        target_kcal=target,
        rate_pct_per_week=rate,
        weekly_change_kg=weekly_change_kg,
        protein_g=protein_g,
        fat_g=fat_g,
        carb_g=carb_kcal / g.KCAL_PER_G_CARB,
        flags=flags,
    )


def _resolve_rate(goal: Goal, requested: float | None, flags: list[Flag]) -> float:
    """Pick the rate (% body weight / week), clamping to the guideline maximum."""
    if goal is Goal.MAINTAIN:
        return 0.0

    lo, hi = g.CUT_RATE_PCT_PER_WEEK if goal is Goal.CUT else g.BULK_RATE_PCT_PER_WEEK
    if requested is None:
        return (lo + hi) / 2
    if requested <= 0:
        raise ValueError("rate_pct_per_week must be positive; the goal sets the direction.")
    if requested > hi:
        why = (
            "losing faster raises the risk of losing muscle along with fat"
            if goal is Goal.CUT
            else "gaining faster mostly adds fat rather than muscle"
        )
        flags.append(
            Flag(
                "rate_clamped",
                f"Requested {requested:.2f}%/week is above the {hi:.2f}%/week guideline "
                f"maximum for a {goal.value}, so it was reduced: {why}.",
            )
        )
        return hi
    return requested


def _age_caveat(profile: Profile) -> list[Flag]:
    if not g.MSJ_STUDY_AGE_MIN <= profile.age_years <= g.MSJ_STUDY_AGE_MAX:
        return [
            Flag(
                "age_outside_equation",
                f"The resting-energy equation was built on adults aged {g.MSJ_STUDY_AGE_MIN}"
                f"-{g.MSJ_STUDY_AGE_MAX}, so this estimate is less reliable at age "
                f"{profile.age_years}.",
            )
        ]
    return []
