"""Food lookup and free-text food input ("200g beef cooked").

Nutrient values come from a committed USDA FoodData Central SR Legacy snapshot
(``core/data/usda_foods.csv``, built by ``scripts/fetch_usda_foods.py``). Nothing here
guesses a nutrient value: unknown foods and ambiguous raw/cooked inputs are reported back
to the caller instead.
"""

from __future__ import annotations

import csv
import re
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

DATA_DIR = Path(__file__).parent / "data"
FOODS_CSV = DATA_DIR / "usda_foods.csv"

GRAMS_PER_KG = 1000.0  # unit conversion, not a physiological constant


class Category(StrEnum):
    PROTEIN = "protein"
    CARB = "carb"
    VEG = "veg"


class State(StrEnum):
    RAW = "raw"
    COOKED = "cooked"
    READY = "ready"  # foods eaten in one form only (bread, salad, tofu)


# Words a person might type, mapped to food keys in the snapshot.
ALIASES: dict[str, str] = {
    "ground beef": "beef",
    "chicken breast": "chicken",
    "eggs": "egg",
    "potatoes": "potato",
    "spaghetti": "pasta",
    "oatmeal": "oats",
    "lettuce": "salad",
    "green beans": "green_beans",
    "green bean": "green_beans",
    "carrot": "carrots",
}

# Words that say which form the food was weighed in.
STATE_WORDS: dict[str, State] = {
    "raw": State.RAW,
    "uncooked": State.RAW,
    "dry": State.RAW,
    "cooked": State.COOKED,
    "boiled": State.COOKED,
    "roasted": State.COOKED,
    "grilled": State.COOKED,
    "baked": State.COOKED,
}

_AMOUNT = re.compile(r"(\d+(?:[.,]\d+)?)\s*(g|gr|gram|grams|kg)\b", re.IGNORECASE)


@dataclass(frozen=True)
class Food:
    """One USDA food in a given form. Nutrients are per 100 g of that form.

    Attributes:
        key: Short name, e.g. ``"rice"``.
        state: Form the nutrients refer to (raw, cooked or ready).
        category: protein, carb or veg.
        fdc_id: USDA FoodData Central id, for traceability.
        description: USDA description.
        kcal_per_100g, protein_g_per_100g, carb_g_per_100g, fat_g_per_100g: per 100 g.
        portion_label: USDA household measure, e.g. ``"1 cup"`` ("" if none).
        portion_g: Weight of that household measure in grams (None if none).
    """

    key: str
    state: State
    category: Category
    fdc_id: int
    description: str
    kcal_per_100g: float
    protein_g_per_100g: float
    carb_g_per_100g: float
    fat_g_per_100g: float
    portion_label: str = ""
    portion_g: float | None = None

    @property
    def name(self) -> str:
        """Readable name, e.g. ``"green beans"``."""
        return self.key.replace("_", " ")


@dataclass(frozen=True)
class Portion:
    """An amount of a food, in grams of the food's stated form."""

    food: Food
    grams: float

    @property
    def kcal(self) -> float:
        """Energy, kcal."""
        return self.food.kcal_per_100g * self.grams / 100

    @property
    def protein_g(self) -> float:
        """Protein, g."""
        return self.food.protein_g_per_100g * self.grams / 100

    @property
    def carb_g(self) -> float:
        """Carbohydrate, g."""
        return self.food.carb_g_per_100g * self.grams / 100

    @property
    def fat_g(self) -> float:
        """Fat, g."""
        return self.food.fat_g_per_100g * self.grams / 100


FoodTable = dict[tuple[str, State], Food]


def load_foods(path: Path = FOODS_CSV) -> FoodTable:
    """Load the USDA snapshot, keyed by ``(key, state)``."""
    table: FoodTable = {}
    with path.open(newline="", encoding="utf-8") as fh:
        for r in csv.DictReader(fh):
            food = Food(
                key=r["key"],
                state=State(r["state"]),
                category=Category(r["category"]),
                fdc_id=int(r["fdc_id"]),
                description=r["description"],
                kcal_per_100g=float(r["kcal_per_100g"]),
                protein_g_per_100g=float(r["protein_g_per_100g"]),
                carb_g_per_100g=float(r["carb_g_per_100g"]),
                fat_g_per_100g=float(r["fat_g_per_100g"]),
                portion_label=r["portion_label"],
                portion_g=float(r["portion_g"]) if r["portion_g"] else None,
            )
            table[(food.key, food.state)] = food
    return table


def states_for(foods: FoodTable, key: str) -> tuple[State, ...]:
    """Forms available for a food key, e.g. ``(raw, cooked)``."""
    return tuple(s for (k, s) in foods if k == key)


def as_eaten(foods: FoodTable, key: str) -> Food:
    """The form a side dish is served in: cooked if listed, else the single listed form."""
    states = states_for(foods, key)
    if not states:
        raise KeyError(key)
    return foods[(key, State.COOKED if State.COOKED in states else states[0])]


class FoodInputError(ValueError):
    """The text could not be turned into an amount of a known food."""


@dataclass(frozen=True)
class ParsedFood:
    """Result of parsing a food entry.

    Attributes:
        grams: Amount in grams.
        key: Matched food key.
        state: Form given by the user, or None if they did not say and it matters.
        state_options: Forms available for this food; ask the user when ``state`` is None.
    """

    grams: float
    key: str
    state: State | None
    state_options: tuple[State, ...]

    @property
    def needs_state(self) -> bool:
        """True if the user must say raw or cooked before nutrients can be looked up."""
        return self.state is None


def parse_food_input(text: str, foods: FoodTable) -> ParsedFood:
    """Parse entries like ``"200g beef cooked"``, ``"cooked rice 150 g"`` or ``"0.2kg salmon raw"``.

    Raw vs cooked changes energy per gram a lot (USDA: rice 365 vs 130 kcal/100 g), so if a
    food has both forms and the text names neither, ``state`` is None and the caller must
    ask. Foods with one form (bread, salad, tofu) need no state.

    Raises:
        FoodInputError: no gram amount, a non-positive amount, or an unknown food.

    Example:
        >>> p = parse_food_input("200g beef cooked", load_foods())
        >>> (p.grams, p.key, p.state.value)
        (200.0, 'beef', 'cooked')
    """
    m = _AMOUNT.search(text)
    if not m:
        raise FoodInputError(f"No amount in grams found in {text!r}; try e.g. '200g beef cooked'.")
    grams = float(m.group(1).replace(",", "."))
    if m.group(2).lower() == "kg":
        grams *= GRAMS_PER_KG
    if grams <= 0:
        raise FoodInputError("The amount must be more than 0 g.")

    words = re.findall(r"[a-z]+", (text[: m.start()] + " " + text[m.end() :]).lower())
    given = {STATE_WORDS[w] for w in words if w in STATE_WORDS}
    if len(given) > 1:
        raise FoodInputError(f"{text!r} says both raw and cooked; please pick one.")
    name = " ".join(w for w in words if w not in STATE_WORDS)
    key = ALIASES.get(name, name.replace(" ", "_"))

    options = states_for(foods, key)
    if not options:
        known = sorted({k.replace("_", " ") for k, _ in foods})
        raise FoodInputError(f"Unknown food {name!r}. Known foods: {', '.join(known)}.")

    # Single-form foods ignore a raw/cooked word ("raw salad" is fine). Every multi-form
    # food in the snapshot has both raw and cooked, so a given word always matches.
    if len(options) == 1:
        state: State | None = options[0]
    else:
        state = given.pop() if given else None
    return ParsedFood(grams=grams, key=key, state=state, state_options=options)


def to_portion(parsed: ParsedFood, foods: FoodTable, state: State | str | None = None) -> Portion:
    """Turn a parsed entry into a Portion, using ``state`` if the user was just asked for it.

    Raises:
        FoodInputError: if the form is still unknown or not available for this food.
    """
    chosen = State(state) if state is not None else parsed.state
    if chosen is None:
        opts = " or ".join(parsed.state_options)
        raise FoodInputError(f"Was the {parsed.key.replace('_', ' ')} weighed {opts}?")
    if chosen not in parsed.state_options:
        raise FoodInputError(f"{parsed.key} is not listed as {chosen}.")
    return Portion(foods[(parsed.key, chosen)], parsed.grams)
