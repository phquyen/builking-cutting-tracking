# CLAUDE.md — bulking-cutting-tracking

Read this at the start of every session.

## What this project is
A tool that plans, tracks and forecasts a cut, bulk or maintenance phase. It starts from
population formulas, then learns the individual from their logs. Models are validated on
simulated people where the true answer is known.

Version 1 scope: Python `core/` package + Streamlit `app/`, **simulated data only**.

## Roles
- Quinn decides scope, reviews every change, runs the app, approves commits and owns the writing.
- Claude writes code, tests, notebooks and first drafts.
- Before each step, propose a short plan and wait for approval. Ask when something is unclear.

## Hard rules
1. **No magic numbers outside `core/guidelines.py`.** Every safety limit or physiological
   constant lives there with a citation (author, year, title/DOI) in a comment.
2. **Never invent a number.** If you're not sure of a value or its source, add
   `# TODO(Quinn): verify against <cited source>` and say so in your reply.
3. **No modelling logic in `app/`.** Streamlit pages only call functions from `core/`.
4. **No personal data in the repo.** Demo and test data are synthetic and seeded.
5. Every new function in `core/` has a docstring (with units) and at least one test.
6. Run `ruff check .` and `pytest` before saying a step is done; fix any failures.
7. Make small commits with clear messages, and only after Quinn approves them. Never push without being asked.
8. Recommendations and alerts use neutral wording and always say why.
   The app shows a "not medical advice" note.

## Layout
```
core/        guidelines.py, profile.py, calculator.py, dynamic_model.py, simulator.py,
             trend.py, maintenance.py, forecast.py, evaluation.py, recommend.py
app/         Streamlit pages: Profile, My Plan, Log & Track, My Analysis
tests/       pytest, mirrors core/
notebooks/   exploration, evaluation figures
data/demo/   seeded synthetic dataset only
```

## Conventions
- Python 3.11+, type hints, dataclasses for domain objects.
- Units: kg, cm, years, kcal/day. Put the units in names or docstrings.
- Randomness always takes an explicit `seed` / `np.random.Generator`.

## Interview notes
When a change involves a method worth explaining (Kalman filter, Bayesian update,
calibration, safety limits), end the reply with a **🎯 Interview note**: 2–4 sentences
Quinn can say out loud, plus one likely follow-up question.
