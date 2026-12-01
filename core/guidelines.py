"""Every number the models rely on, in one place, each with a source.

Rule: no physiological constant or safety limit may appear anywhere else in ``core/`` or
``app/``. If a value is needed, add it here with a citation.

Each value is tagged ``TODO(Quinn): verify`` until Quinn has checked it against the cited
source. Remove the tag once verified.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Units and conversions
# ---------------------------------------------------------------------------

DAYS_PER_WEEK = 7

# Atwater general factors, kcal per gram.
# Source: Merrill AL, Watt BK. Energy Value of Foods: Basis and Derivation.
#   USDA Agriculture Handbook No. 74, 1955 (rev. 1973).
# TODO(Quinn): verify against Merrill & Watt 1973.
KCAL_PER_G_PROTEIN = 4.0
KCAL_PER_G_CARB = 4.0
KCAL_PER_G_FAT = 9.0

# Energy content of body weight change, kcal per kg.
# Classic "3500 kcal per lb" rule ≈ 7700 kcal/kg.
# Source: Wishnofsky M. Caloric equivalents of gained or lost weight.
#   Am J Clin Nutr. 1958;6(5):542-546. doi:10.1093/ajcn/6.5.542
# Caveat: Hall KD. What is the required energy deficit per unit weight loss?
#   Int J Obes. 2008;32(3):573-576. doi:10.1038/sj.ijo.0803720 shows the true value
#   varies with body composition and time. Used here only for the static calculator;
#   the dynamic model (Step 2) replaces it.
# TODO(Quinn): verify against Wishnofsky 1958 and Hall 2008.
KCAL_PER_KG_BODY_WEIGHT = 7700.0

# ---------------------------------------------------------------------------
# Resting energy: Mifflin-St Jeor equation
# REE (kcal/day) = 10*weight_kg + 6.25*height_cm - 5*age_y + s,  s = +5 male, -161 female
# Source: Mifflin MD, St Jeor ST, Hill LA, Scott BJ, Daugherty SA, Koh YO.
#   A new predictive equation for resting energy expenditure in healthy individuals.
#   Am J Clin Nutr. 1990;51(2):241-247. doi:10.1093/ajcn/51.2.241
# TODO(Quinn): verify coefficients against Mifflin et al. 1990.
# ---------------------------------------------------------------------------

MSJ_WEIGHT_COEF = 10.0  # kcal/day per kg
MSJ_HEIGHT_COEF = 6.25  # kcal/day per cm
MSJ_AGE_COEF = -5.0  # kcal/day per year
MSJ_SEX_OFFSET = {"male": 5.0, "female": -161.0}  # kcal/day

# The equation was derived on adults aged 19-78 (Mifflin et al. 1990). This tool is
# for adults only; outside this range the equation is extrapolating.
# TODO(Quinn): verify age range in Mifflin et al. 1990 methods.
MSJ_STUDY_AGE_MIN = 19
MSJ_STUDY_AGE_MAX = 78

# ---------------------------------------------------------------------------
# Activity: physical activity level (PAL) = total energy / basal energy
# Source: FAO/WHO/UNU. Human energy requirements. Report of a Joint FAO/WHO/UNU
#   Expert Consultation. FAO Food and Nutrition Technical Report Series 1, 2004. Table 4.
#   Bands: sedentary/light 1.40-1.69, active/moderate 1.70-1.99, vigorous 2.00-2.40.
# We use the midpoint of each band as the default multiplier.
# TODO(Quinn): verify bands against FAO/WHO/UNU 2004, Table 4.
# ---------------------------------------------------------------------------

PAL_BANDS = {
    "sedentary": (1.40, 1.69),
    "active": (1.70, 1.99),
    "vigorous": (2.00, 2.40),
}

# ---------------------------------------------------------------------------
# Rate of weight change, as % of body weight per week (positive magnitudes)
# ---------------------------------------------------------------------------

# Cut: 0.5-1.0% of body weight per week to limit lean-mass loss.
# Source: Helms ER, Aragon AA, Fitschen PJ. Evidence-based recommendations for natural
#   bodybuilding contest preparation: nutrition and supplementation.
#   J Int Soc Sports Nutr. 2014;11:20. doi:10.1186/1550-2783-11-20
# TODO(Quinn): verify against Helms et al. 2014.
CUT_RATE_PCT_PER_WEEK = (0.5, 1.0)

# Bulk: 0.25-0.5% of body weight per week to limit fat gain.
# Source: Iraki J, Fitschen P, Espinar S, Helms E. Nutrition recommendations for
#   bodybuilders in the off-season: a narrative review. Sports. 2019;7(7):154.
#   doi:10.3390/sports7070154
# TODO(Quinn): verify against Iraki et al. 2019.
BULK_RATE_PCT_PER_WEEK = (0.25, 0.5)

# ---------------------------------------------------------------------------
# Macronutrients
# ---------------------------------------------------------------------------

# Protein, g per kg body weight per day. Benefit plateaus near 1.6 g/kg; 2.2 g/kg is the
# upper end of the 95% CI. We use the upper end during a cut (higher needs in a deficit).
# Source: Morton RW, Murphy KT, McKellar SR, et al. A systematic review, meta-analysis
#   and meta-regression of the effect of protein supplementation on resistance
#   training-induced gains in muscle mass and strength in healthy adults.
#   Br J Sports Med. 2018;52(6):376-384. doi:10.1136/bjsports-2017-097608
# TODO(Quinn): verify against Morton et al. 2018.
PROTEIN_G_PER_KG = (1.6, 2.2)

# Fat as a fraction of total energy. Acceptable Macronutrient Distribution Range for
# adults: 20-35%.
# Source: Institute of Medicine. Dietary Reference Intakes for Energy, Carbohydrate,
#   Fiber, Fat, Fatty Acids, Cholesterol, Protein, and Amino Acids. National Academies
#   Press; 2005. doi:10.17226/10490
# TODO(Quinn): verify AMDR against IOM 2005.
FAT_ENERGY_FRACTION_RANGE = (0.20, 0.35)
# Design choice (not a physiological claim): default fat share inside the AMDR.
FAT_ENERGY_FRACTION_DEFAULT = 0.25

# ---------------------------------------------------------------------------
# Calorie floors, kcal/day: the plan never goes below these without a warning.
# Source: NHLBI. Clinical Guidelines on the Identification, Evaluation, and Treatment of
#   Overweight and Obesity in Adults. NIH Publication No. 98-4083, 1998. The report gives
#   1000-1200 kcal/day (women) and 1200-1500 kcal/day (men) as low-calorie diets; we
#   use the upper end of each as a conservative floor for an unsupervised tool.
# TODO(Quinn): verify against NHLBI 1998. This is the least certain value here.
#   Confirm the wording supports using these as floors.
# ---------------------------------------------------------------------------

CALORIE_FLOOR_KCAL = {"male": 1500.0, "female": 1200.0}

# ---------------------------------------------------------------------------
# Input sanity bounds. These are data-entry checks, NOT physiological claims.
# They reject typos (e.g. height entered in metres) before any maths runs.
# ---------------------------------------------------------------------------

ADULT_MIN_AGE = 18  # tool is for adults only
INPUT_AGE_MAX = 100
INPUT_HEIGHT_CM = (120.0, 230.0)
INPUT_WEIGHT_KG = (35.0, 250.0)
INPUT_BODY_FAT_PCT = (3.0, 60.0)

# ---------------------------------------------------------------------------
# Meal suggestions. Design choices (NOT physiological claims): they shape how side
# dishes are proposed, not what is safe. Nutrient values and household portion weights
# come from USDA FoodData Central SR Legacy (2018), stored in core/data/usda_foods.csv
# and rebuilt by scripts/fetch_usda_foods.py.
# ---------------------------------------------------------------------------

DEFAULT_MEALS_PER_DAY = 3
# Side portions are suggested in steps of half a USDA household portion (e.g. 0.5 cup rice)
# so amounts stay practical rather than falsely precise.
SIDE_PORTION_STEP = 0.5
# Never suggest more than this many household portions of one side in a meal.
SIDE_MAX_PORTIONS = 2.0

# ---------------------------------------------------------------------------
# Dynamic model: two-compartment energy balance (fat mass F, fat-free mass L), Step 2.
# Simplified from: Hall KD, Sacks G, Chandramohan D, et al. Quantification of the effect
#   of energy imbalance on bodyweight. Lancet. 2011;378(9793):826-837.
#   doi:10.1016/S0140-6736(11)60812-X  (and its web appendix, which lists the constants).
# Glycogen, extracellular water and the time lag on adaptive thermogenesis are left out.
# ---------------------------------------------------------------------------

# Energy density of body tissue, kcal per kg.
# Source: Hall KD. What is the required energy deficit per unit weight loss?
#   Int J Obes. 2008;32(3):573-576. doi:10.1038/sj.ijo.0803720
# TODO(Quinn): verify 9400 / 1800 against Hall 2008.
FAT_ENERGY_KCAL_PER_KG = 9400.0
LEAN_ENERGY_KCAL_PER_KG = 1800.0

# Forbes body-composition constant, kg. Forbes' curve L = 10.4*ln(F) + c gives the share of
# an energy imbalance going to lean tissue: p = C / (C + F), C = 10.4 * rho_L / rho_F.
# Sources: Forbes GB. Lean body mass-body fat interrelationships in humans.
#   Nutr Rev. 1987;45(8):225-231. doi:10.1111/j.1753-4887.1987.tb02684.x
#   Hall KD. Body fat and fat-free mass inter-relationships: Forbes's theory revisited.
#   Br J Nutr. 2007;97(6):1059-1063. doi:10.1017/S0007114507691946
# TODO(Quinn): verify 10.4 kg and the p = C/(C+F) form against Hall 2007, and the Forbes
#   1987 journal/DOI details (Claude was unsure of them).
FORBES_CONSTANT_KG = 10.4

# Resting metabolic cost of tissue, kcal per kg per day. Source: Hall et al. 2011 appendix.
# TODO(Quinn): verify 3.2 / 22 against Hall et al. 2011 web appendix.
RMR_FAT_KCAL_PER_KG_DAY = 3.2
RMR_LEAN_KCAL_PER_KG_DAY = 22.0

# Energy cost of depositing / mobilising tissue, kcal per kg. Source: Hall et al. 2011 appendix.
# TODO(Quinn): verify 180 / 230 against Hall et al. 2011 web appendix.
DEPOSITION_FAT_KCAL_PER_KG = 180.0
DEPOSITION_LEAN_KCAL_PER_KG = 230.0

# Thermic effect of food and adaptive thermogenesis, each a fraction of the change in
# intake from baseline (dimensionless). Source: Hall et al. 2011.
# TODO(Quinn): verify 0.10 / 0.14 against Hall et al. 2011.
BETA_TEF = 0.10
BETA_AT = 0.14
