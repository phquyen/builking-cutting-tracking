"""Meal suggestions, first version: "I'm having 200 g beef, what should I add?"

Steps: work out this meal's share of what is left of the day's target, subtract the logged
item, then offer side dishes in practical USDA household portions (e.g. 1 cup rice) that
bring the meal close to that share. Every suggestion carries a plain-language reason.

There is no optimiser here on purpose: portions are rounded to half-portion steps
(``guidelines.SIDE_PORTION_STEP``) because logged amounts are rarely more precise than that.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

from core import guidelines as g
from core.foods import DATA_DIR, Category, Food, FoodTable, Portion, as_eaten

PAIRINGS_CSV = DATA_DIR / "pairings.csv"

Pairings = dict[str, tuple[str, ...]]


@dataclass(frozen=True)
class MealBudget:
    """Energy and protein for one meal.

    Attributes:
        kcal: Energy for this meal, kcal. Can be <= 0 if the day's target is already used.
        protein_g: Protein for this meal, g.
    """

    kcal: float
    protein_g: float


@dataclass(frozen=True)
class MealOption:
    """One way to complete the meal: the side portions plus why they were chosen."""

    sides: tuple[Portion, ...]
    reason: str

    @property
    def kcal(self) -> float:
        """Energy of the sides, kcal."""
        return sum(p.kcal for p in self.sides)

    @property
    def protein_g(self) -> float:
        """Protein of the sides, g."""
        return sum(p.protein_g for p in self.sides)


@dataclass(frozen=True)
class MealSuggestion:
    """Suggestions for one logged item.

    Attributes:
        item: What the user is eating.
        budget: This meal's budget.
        kcal_left: Budget left after the item, kcal (negative if over).
        options: Alternative ways to complete the meal (may be empty).
        note: Overall message, neutral in tone, explaining the situation.
    """

    item: Portion
    budget: MealBudget
    kcal_left: float
    options: list[MealOption] = field(default_factory=list)
    note: str = ""


def meal_budget(
    day_kcal: float,
    day_protein_g: float,
    logged_kcal: float,
    logged_protein_g: float,
    meals_left: int = g.DEFAULT_MEALS_PER_DAY,
) -> MealBudget:
    """Split what is left of the day evenly over the meals still to eat (this one included).

    Args:
        day_kcal: Daily calorie target, kcal/day.
        day_protein_g: Daily protein target, g/day.
        logged_kcal: Energy already logged today, kcal.
        logged_protein_g: Protein already logged today, g.
        meals_left: Meals still to eat today including this one (>= 1).

    Example:
        >>> meal_budget(2200, 160, 900, 70, meals_left=2)
        MealBudget(kcal=650.0, protein_g=45.0)
    """
    if meals_left < 1:
        raise ValueError("meals_left must be at least 1 (it includes the current meal).")
    for name, value in [("day_kcal", day_kcal), ("day_protein_g", day_protein_g),
                        ("logged_kcal", logged_kcal), ("logged_protein_g", logged_protein_g)]:
        if value < 0:
            raise ValueError(f"{name} must not be negative.")
    return MealBudget(
        kcal=(day_kcal - logged_kcal) / meals_left,
        protein_g=(day_protein_g - logged_protein_g) / meals_left,
    )


def load_pairings(path: Path = PAIRINGS_CSV) -> Pairings:
    """Load the curated food -> side table; pairs work both ways, file order is preference."""
    pairs: dict[str, list[str]] = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            for a, b in ((r["food"], r["side"]), (r["side"], r["food"])):
                if b not in pairs.setdefault(a, []):
                    pairs[a].append(b)
    return {k: tuple(v) for k, v in pairs.items()}


def _servings(food: Food, n: float) -> Portion:
    assert food.portion_g is not None
    return Portion(food, n * food.portion_g)


def _round_servings(target: float) -> float:
    step = g.SIDE_PORTION_STEP
    return min(g.SIDE_MAX_PORTIONS, max(step, round(target / step) * step))


def _describe(p: Portion, n: float) -> str:
    return f"{p.food.name} ~{p.grams:.0f} g ({n:g} x {p.food.portion_label}, ~{p.kcal:.0f} kcal)"


def suggest_sides(
    item: Portion,
    budget: MealBudget,
    foods: FoodTable,
    pairings: Pairings,
    max_options: int = 3,
) -> MealSuggestion:
    """Suggest side dishes that bring a meal close to its budget.

    Each option is one "filler" (a carb if the item is a protein, otherwise a protein),
    scaled in half-portion steps to fill the remaining energy, plus one portion of a paired
    vegetable. If little or no energy is left, only vegetables are offered and ``note`` says
    why. Sides come from ``pairings`` in file order and must have a USDA household portion.

    Args:
        item: What the user is eating.
        budget: This meal's budget (see ``meal_budget``).
        foods: USDA food table (see ``foods.load_foods``).
        pairings: Food -> paired sides (see ``load_pairings``).
        max_options: Maximum number of alternatives returned.

    Returns:
        A MealSuggestion; quantities in grams and kcal.
    """
    kcal_left = budget.kcal - item.kcal
    partners = [
        f for f in (as_eaten(foods, k) for k in pairings.get(item.food.key, ()))
        if f.portion_g is not None and f.category is not item.food.category
    ]
    vegs = [f for f in partners if f.category is Category.VEG]
    filler_cat = Category.CARB if item.food.category is Category.PROTEIN else Category.PROTEIN
    fillers = [f for f in partners if f.category is filler_cat]

    head = (f"This meal's budget is ~{budget.kcal:.0f} kcal; {item.grams:.0f} g {item.food.name} "
            f"({item.food.state}) is ~{item.kcal:.0f} kcal")

    if kcal_left <= 0:
        note = (f"{head}, which already uses the whole meal budget. No sides are needed to reach "
                "it; if you want more food on the plate, vegetables add the fewest calories.")
        return MealSuggestion(item, budget, kcal_left, _veg_only(vegs, max_options), note)

    smallest_filler = min((_servings(f, g.SIDE_PORTION_STEP).kcal for f in fillers), default=0.0)
    smallest_veg = min((_servings(f, 1).kcal for f in vegs), default=0.0)
    if fillers and kcal_left < smallest_filler + smallest_veg:
        note = (f"{head}, leaving ~{kcal_left:.0f} kcal. That is less than half a portion of "
                f"any {filler_cat.value} side plus vegetables, so only vegetables are suggested.")
        return MealSuggestion(item, budget, kcal_left, _veg_only(vegs, max_options), note)

    options = []
    for i, filler in enumerate(fillers[:max_options]):
        veg = _servings(vegs[i % len(vegs)], 1) if vegs else None
        room = kcal_left - (veg.kcal if veg else 0.0)
        per_portion = _servings(filler, 1).kcal
        n = _round_servings(room / per_portion)
        main = _servings(filler, n)
        sides = (main, veg) if veg else (main,)
        total = item.kcal + sum(p.kcal for p in sides)
        protein = item.protein_g + sum(p.protein_g for p in sides)
        parts = [f"{_describe(main, n)} uses the remaining energy"]
        if n == g.SIDE_MAX_PORTIONS and room / per_portion > n:
            parts[0] += f" (capped at {n:g} portions)"
        if veg:
            parts.append(f"{_describe(veg, 1)} adds volume and fibre for few calories")
        reason = (
            "; ".join(parts)
            + f". Meal total ~{total:.0f} of ~{budget.kcal:.0f} kcal, "
            f"~{protein:.0f} of ~{budget.protein_g:.0f} g protein."
        )
        options.append(MealOption(sides, reason))
    # Closest to the meal budget first; ties keep the pairing-file order.
    options.sort(key=lambda o: abs(item.kcal + o.kcal - budget.kcal))

    note = f"{head}, leaving ~{kcal_left:.0f} kcal for sides."
    if not options:
        note += f" No paired {filler_cat.value} sides are listed for {item.food.name}."
    return MealSuggestion(item, budget, kcal_left, options, note)


def _veg_only(vegs: list[Food], max_options: int) -> list[MealOption]:
    return [
        MealOption(
            (p := _servings(v, 1),),
            f"{_describe(p, 1)}: vegetables add volume for few calories.",
        )
        for v in vegs[:max_options]
    ]
