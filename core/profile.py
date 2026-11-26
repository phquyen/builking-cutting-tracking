"""User profile: the inputs every model starts from."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from core import guidelines as g


class Sex(StrEnum):
    MALE = "male"
    FEMALE = "female"


class Activity(StrEnum):
    """Activity bands from FAO/WHO/UNU 2004 (see ``guidelines.PAL_BANDS``)."""

    SEDENTARY = "sedentary"
    ACTIVE = "active"
    VIGOROUS = "vigorous"


@dataclass(frozen=True)
class Profile:
    """A person's baseline measurements.

    Attributes:
        sex: Biological sex, used by the resting-energy equation.
        age_years: Age in whole years (adults only).
        height_cm: Height in centimetres.
        weight_kg: Current body weight in kilograms.
        activity: Typical activity band.
        body_fat_pct: Optional body-fat percentage (0-100). Stored for later models.

    Raises:
        ValueError: if any field is outside the sanity bounds in ``guidelines``.
    """

    sex: Sex
    age_years: int
    height_cm: float
    weight_kg: float
    activity: Activity
    body_fat_pct: float | None = None

    def __post_init__(self) -> None:
        # Accept plain strings ("male", "active") and coerce to enums.
        object.__setattr__(self, "sex", Sex(self.sex))
        object.__setattr__(self, "activity", Activity(self.activity))

        if not g.ADULT_MIN_AGE <= self.age_years <= g.INPUT_AGE_MAX:
            raise ValueError(
                f"age_years={self.age_years} outside {g.ADULT_MIN_AGE}-{g.INPUT_AGE_MAX}; "
                "this tool is for adults only."
            )
        _check_range("height_cm", self.height_cm, g.INPUT_HEIGHT_CM)
        _check_range("weight_kg", self.weight_kg, g.INPUT_WEIGHT_KG)
        if self.body_fat_pct is not None:
            _check_range("body_fat_pct", self.body_fat_pct, g.INPUT_BODY_FAT_PCT)


def _check_range(name: str, value: float, bounds: tuple[float, float]) -> None:
    lo, hi = bounds
    if not lo <= value <= hi:
        raise ValueError(f"{name}={value} outside plausible range {lo}-{hi}.")
