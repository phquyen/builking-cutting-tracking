"""Dynamic energy-balance model: how fat and lean mass change day by day at a given intake.

A simplified two-compartment version of Hall et al. (Lancet 2011); every constant and its
source is in ``core.guidelines``. The model is a forward simulator: it does not learn.
Later steps fit its per-person parameters (``ModelParams``) to a user's logs.

The five parts:

1. Body components: weight = fat mass F + lean (fat-free) mass L, in kg.
2. Energy stored: rho_F * F + rho_L * L, in kcal.
3. Deficit split (Forbes/Hall): a share p = C / (C + F) of the energy balance goes to lean
   tissue, the rest to fat. Leaner people lose more lean mass per kcal of deficit.
4. Energy burned: EE = K + gamma_F*F + gamma_L*L + delta*W + TEF + AT
   + eta_F*dF/dt + eta_L*dL/dt, with K set so day-0 EE equals the Step 1 maintenance.
5. Daily update: explicit Euler with dt = 1 day.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

import pandas as pd

from core import guidelines as g
from core.calculator import activity_multiplier, maintenance_estimate, resting_energy
from core.profile import Profile


@dataclass(frozen=True)
class BodyComposition:
    """Body state on one day.

    Attributes:
        fat_kg: Fat mass, kg.
        lean_kg: Fat-free (lean) mass, kg.
    """

    fat_kg: float
    lean_kg: float

    def __post_init__(self) -> None:
        if self.fat_kg <= 0 or self.lean_kg <= 0:
            raise ValueError("fat_kg and lean_kg must both be positive.")

    @property
    def weight_kg(self) -> float:
        """Body weight, kg (F + L)."""
        return self.fat_kg + self.lean_kg

    @classmethod
    def from_profile(cls, profile: Profile) -> BodyComposition:
        """Split the profile's weight using its body-fat percentage.

        Raises:
            ValueError: if the profile has no ``body_fat_pct`` (required by this model).
        """
        if profile.body_fat_pct is None:
            raise ValueError("The dynamic model needs body_fat_pct on the profile.")
        fat = profile.weight_kg * profile.body_fat_pct / 100
        return cls(fat_kg=fat, lean_kg=profile.weight_kg - fat)


@dataclass(frozen=True)
class ModelParams:
    """Per-person parameters, fixed during a simulation.

    Attributes:
        k_kcal: Calibration constant K, kcal/day.
        activity_kcal_per_kg: delta, energy cost of activity per kg body weight, kcal/kg/day.
        baseline_intake_kcal: Intake at which the person was weight-stable on day 0, kcal/day.
            TEF and adaptive thermogenesis respond to intake changes from this value.
        adaptive_thermogenesis: Whether the adaptive-thermogenesis term is on.
    """

    k_kcal: float
    activity_kcal_per_kg: float
    baseline_intake_kcal: float
    adaptive_thermogenesis: bool = True


def lean_fraction(fat_kg: float) -> float:
    """Share p of an energy imbalance that goes to lean tissue (Forbes/Hall), 0-1.

    p = C / (C + F), C = 10.4 kg * rho_L / rho_F.

    Example:
        >>> round(lean_fraction(10.0), 3)
        0.166
    """
    if fat_kg <= 0:
        raise ValueError("fat_kg must be positive.")
    c = g.FORBES_CONSTANT_KG * g.LEAN_ENERGY_KCAL_PER_KG / g.FAT_ENERGY_KCAL_PER_KG
    return c / (c + fat_kg)


def energy_per_kg_change(fat_kg: float) -> float:
    """Energy in one kg of weight change at this fat mass, kcal/kg.

    p is a share of ENERGY, so the kilos are 1 / ((1 - p)/rho_F + p/rho_L) per kcal.
    Lower for leaner people (more of each kg is water-rich lean tissue), rising towards
    rho_F as fat mass grows.

    Example:
        >>> round(energy_per_kg_change(16.0))
        6406
    """
    p = lean_fraction(fat_kg)
    return 1 / ((1 - p) / g.FAT_ENERGY_KCAL_PER_KG + p / g.LEAN_ENERGY_KCAL_PER_KG)


def lean_share_of_weight_change(fat_kg: float) -> float:
    """Share of each kg gained or lost that is lean tissue (by mass), 0-1.

    Equals Forbes' slope 10.4 / (10.4 + F). Example: about 0.39 at 16 kg fat.
    """
    p = lean_fraction(fat_kg)
    lean_kg = p / g.LEAN_ENERGY_KCAL_PER_KG
    return lean_kg / (lean_kg + (1 - p) / g.FAT_ENERGY_KCAL_PER_KG)


def stored_energy_kcal(body: BodyComposition) -> float:
    """Energy stored in fat and lean tissue, kcal (relative to zero mass)."""
    return g.FAT_ENERGY_KCAL_PER_KG * body.fat_kg + g.LEAN_ENERGY_KCAL_PER_KG * body.lean_kg


def init_params(
    profile: Profile,
    maintenance_kcal: float | None = None,
    adaptive_thermogenesis: bool = True,
) -> ModelParams:
    """Calibrate the model so day-0 energy expenditure equals maintenance.

    delta = ((1 - beta_TEF) * PAL - 1) * RMR / W   (Hall et al. 2011)
    K     = maintenance - gamma_F*F - gamma_L*L - delta*W

    Args:
        profile: Person, with ``body_fat_pct`` set.
        maintenance_kcal: Day-0 maintenance, kcal/day. Defaults to the Step 1 population
            estimate; later steps pass a value learned from logs.
        adaptive_thermogenesis: Turn the adaptive-thermogenesis term on or off.
    """
    body = BodyComposition.from_profile(profile)
    ee0 = maintenance_estimate(profile) if maintenance_kcal is None else maintenance_kcal
    pal = activity_multiplier(profile)
    delta = ((1 - g.BETA_TEF) * pal - 1) * resting_energy(profile) / body.weight_kg
    k = (
        ee0
        - g.RMR_FAT_KCAL_PER_KG_DAY * body.fat_kg
        - g.RMR_LEAN_KCAL_PER_KG_DAY * body.lean_kg
        - delta * body.weight_kg
    )
    return ModelParams(
        k_kcal=k,
        activity_kcal_per_kg=delta,
        baseline_intake_kcal=ee0,
        adaptive_thermogenesis=adaptive_thermogenesis,
    )


def energy_expenditure(body: BodyComposition, intake_kcal: float, params: ModelParams) -> float:
    """Total energy expenditure for one day, kcal/day.

    The tissue-deposition terms depend on dF/dt and dL/dt, which depend on EE itself. The
    equation is linear in EE, so it is solved exactly:

        E0    = K + gamma_F*F + gamma_L*L + delta*W + TEF + AT
        eta   = eta_F*(1 - p)/rho_F + eta_L*p/rho_L
        EE    = (E0 + eta*EI) / (1 + eta)
    """
    if intake_kcal < 0:
        raise ValueError("intake_kcal must not be negative.")
    change = intake_kcal - params.baseline_intake_kcal
    tef = g.BETA_TEF * change
    at = g.BETA_AT * change if params.adaptive_thermogenesis else 0.0
    e0 = (
        params.k_kcal
        + g.RMR_FAT_KCAL_PER_KG_DAY * body.fat_kg
        + g.RMR_LEAN_KCAL_PER_KG_DAY * body.lean_kg
        + params.activity_kcal_per_kg * body.weight_kg
        + tef
        + at
    )
    p = lean_fraction(body.fat_kg)
    eta = (
        g.DEPOSITION_FAT_KCAL_PER_KG * (1 - p) / g.FAT_ENERGY_KCAL_PER_KG
        + g.DEPOSITION_LEAN_KCAL_PER_KG * p / g.LEAN_ENERGY_KCAL_PER_KG
    )
    return (e0 + eta * intake_kcal) / (1 + eta)


def step(
    body: BodyComposition, intake_kcal: float, params: ModelParams
) -> tuple[BodyComposition, float]:
    """Advance one day. Returns the new body state and that day's EE (kcal/day)."""
    ee = energy_expenditure(body, intake_kcal, params)
    balance = intake_kcal - ee
    p = lean_fraction(body.fat_kg)
    new = BodyComposition(
        fat_kg=body.fat_kg + (1 - p) * balance / g.FAT_ENERGY_KCAL_PER_KG,
        lean_kg=body.lean_kg + p * balance / g.LEAN_ENERGY_KCAL_PER_KG,
    )
    return new, ee


def simulate(
    body: BodyComposition, intakes_kcal: Sequence[float], params: ModelParams
) -> pd.DataFrame:
    """Run the model over a sequence of daily intakes.

    Args:
        body: Body state at the start of day 0.
        intakes_kcal: Intake for each day, kcal/day.
        params: Per-person parameters (see ``init_params``).

    Returns:
        One row per day plus the final state, with columns ``day``, ``fat_kg``,
        ``lean_kg``, ``weight_kg`` (start of day), ``intake_kcal``, ``ee_kcal`` and
        ``balance_kcal`` (intake - EE). The last row has NaN intake/EE/balance.
    """
    rows = []
    for day, intake in enumerate(intakes_kcal):
        new, ee = step(body, intake, params)
        rows.append(_row(day, body, intake, ee))
        body = new
    rows.append(_row(len(intakes_kcal), body, float("nan"), float("nan")))
    return pd.DataFrame(rows)


def _row(day: int, body: BodyComposition, intake: float, ee: float) -> dict[str, float]:
    return {
        "day": day,
        "fat_kg": body.fat_kg,
        "lean_kg": body.lean_kg,
        "weight_kg": body.weight_kg,
        "intake_kcal": intake,
        "ee_kcal": ee,
        "balance_kcal": intake - ee,
    }
