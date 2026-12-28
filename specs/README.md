# ADK Meal Planning Agent — BDD Specification

## 1. Purpose & Scope
An ADK meal planning assistant that:
1. Interviews users about their dietary goals, preferences, and restrictions, saving them to persistent memory.
2. Looks up per-100g food calories across a **user-local DB** first, then a **read-only global seed DB**.
3. Searches the web via Google Search when requested or when a food is missing, asking for confirmation before saving locally.
4. Allows users to add/update custom products strictly inside their **own user-local DB** (never globally).
5. Calculates exact meal calories for both the **total portion** and **weighted per 100g**.
6. Generates tailored meal plans for a week or any custom period grounded in saved memory and tool-calculated calories.

> **Rule for coding agents:** Treat `specs/features/*.feature` as **read-only acceptance criteria**. Do not modify or weaken feature assertions to make tests pass.

---

## 2. Directory Structure

```text
specs/
├── README.md                              # Architecture, contracts, rules (this file)
├── features/
│   ├── 01_user_profile_memory.feature     # Onboarding interview & memory persistence
│   ├── 02_food_nutrition_lookup.feature   # Global/local lookup, web search & user-local writes
│   ├── 03_meal_calorie_calc.feature       # Portion & weighted per-100g math
│   └── 04_meal_plan_generation.feature    # End-to-end multi-day meal planning
├── fixtures/
│   └── seed_foods.json                    # Shared global_v1 seed food table
├── steps/
│   ├── profile_steps.py
│   ├── nutrition_steps.py
│   ├── calculation_steps.py
│   └── planner_steps.py
└── environment.py                         # Shared ADK runner, mocks & state/DB reset
```

---

## 3. Architecture & Storage Defaults

| Component | Default Implementation | Notes |
|---|---|---|
| **Global Nutrition DB** | Read-only SQLite table `global_foods` loaded from `specs/fixtures/seed_foods.json` | Never written to by any tool (`source = "global_v1"`). |
| **User-Local Nutrition DB** | SQLite table `user_foods` in `data/nutrition.db` | Keyed by `(user_id, normalized_food_name, state)`. Strictly isolated per user. |
| **User Identity (`user_id`)** | Injected from ADK `ToolContext.state["user_id"]` | **Never** accept `user_id` as an LLM-provided tool argument. |
| **User Profile Memory** | ADK `MemoryService` (`InMemoryMemoryService` for local dev/tests) | Swappable for persistent backend without changing tool contracts. |
| **Google Search Lookup** | Dedicated sub-agent using ADK built-in `google_search`, exposed via `AgentTool` | Keeps built-in search grounding isolated from custom `FunctionTool`s. |
| **Test Runner** | `pytest-bdd` | `@tool` suite runs on every commit; `@e2e` runs separately. Most scenarios use live Gemini (section 6). |

---

## 4. Tool & Memory Contracts

All normalization rules apply on both read and write: lowercase, strip extra whitespace, and normalize `state` (e.g., `"dry"`, `"cooked"`, `"raw"`).

### Standard Return Shapes
- **Success:** `{"status": "ok", ...}`
- **Not Found:** `{"status": "not_found", "food_name": "<normalized>", "state": "<state|null>"}`
- **Validation Error:** `{"status": "error", "message": "<clear reason>"}`

### Tools

#### `lookup_food_calories(food_name: str, state: str | None = None) -> dict`
- Reads `user_id` from `ToolContext.state["user_id"]`.
- **Precedence:** Checks `user_foods` for `user_id` first; falls back to `global_foods`.
- **Returns on single match:**
  ```json
  {
    "status": "ok",
    "food_name": "rolled oats",
    "state": "dry",
    "kcal_per_100g": 389.0,
    "source": "global_v1",
    "source_url": null
  }
  ```
- **Returns on multiple state matches (e.g., dry vs. cooked):** `{"status": "ambiguous", "food_name": "white rice", "matches": [...]}`.
- **Valid `source` values:** `"user_local"`, `"google_search"`, `"global_v1"`.

#### `search_food_calories(food_name: str, state: str | None = None) -> dict`
- Read-only `AgentTool` wrapping a `google_search` sub-agent. **Never writes to the DB.**
- **Returns candidate list:**
  ```json
  {
    "status": "ok",
    "candidates": [
      {
        "food_name": "edamame beans",
        "state": "cooked",
        "kcal_per_100g": 121.0,
        "source_url": "https://fdc.nal.usda.gov/12345"
      }
    ]
  }
  ```
- Only normalize per-serving values to per-100g when the serving's exact gram weight is explicitly stated in the source; otherwise return `"not_found"`.

#### `add_user_food_item(food_name: str, state: str, kcal_per_100g: float, source: str = "user_local", source_url: str | None = None, overwrite: bool = False) -> dict`
- Reads `user_id` from `ToolContext.state["user_id"]`.
- Writes **strictly** to `user_foods` for that `user_id` (never to `global_foods`).
- **Validation:** Rejects values outside `0 <= kcal_per_100g <= 900` with `status: "error"`.
- **Overwrite protection:** If `(user_id, normalized_food_name, state)` already exists and `overwrite=False`, returns `status: "error"` with existing value so the agent confirms with the user before retrying with `overwrite=True`.

#### `calculate_meal_calories(ingredients: list[dict]) -> dict`
- Input item: `{"food_name": str, "grams": float, "kcal_per_100g": float}`.
- **Validation:** Rejects negative ingredient weights or `total_grams <= 0` with `status: "error"` (no division by zero).
- **Deterministic formulas:**
  - `ingredient_kcal = round((grams / 100.0) * kcal_per_100g, 1)`
  - `total_grams = round(sum(grams), 1)`
  - `total_kcal = round(sum(ingredient_kcal), 1)`
  - `kcal_per_100g = round((total_kcal / total_grams) * 100.0, 1)`
- **Returns:**
  ```json
  {
    "status": "ok",
    "total_grams": 360.0,
    "total_kcal": 595.9,
    "kcal_per_100g": 165.5,
    "breakdown": [
      {"food_name": "cooked chicken breast", "grams": 150.0, "kcal": 247.5},
      {"food_name": "cooked white rice", "grams": 200.0, "kcal": 260.0},
      {"food_name": "olive oil", "grams": 10.0, "kcal": 88.4}
    ]
  }
  ```

### User Profile Schema (Persistent Memory)
| Field | Type | Example |
|---|---|---|
| `daily_kcal_target` | `int` | `2000` |
| `diet_type` | `str` | `"high protein"` |
| `meals_per_day` | `int` | `3` |
| `liked_foods` | `list[str]` | `["chicken", "oats"]` |
| `avoided_foods` | `list[str]` | `["peanuts", "dairy"]` |

Updates must **merge** fields so changing `daily_kcal_target` or appending to `avoided_foods` never overwrites unrelated saved preferences.

---

## 5. Behavioral Rules & Guardrails
- **Tool-only math:** All calorie arithmetic happens inside deterministic tools, never in the LLM prompt.
- **Lookup before search:** Always call `lookup_food_calories` before invoking `search_food_calories`.
- **Human-in-the-loop writes:** Always present found `kcal_per_100g`, `state`, and `source_url` from `search_food_calories` (or existing value on overwrite) and wait for explicit user confirmation before calling `add_user_food_item`.
- **No guessed weights:** Ask the user for portion weights/serving sizes before calling `calculate_meal_calories`.
- **Ambiguity check:** Clarify raw/dry vs. cooked states and conflicting search variants before saving or finalizing totals.
- **Meal plan tolerance:** Every generated day must fall within **±5%** of `daily_kcal_target`, exclude all `avoided_foods`, and report both portion calories and kcal/100g per meal.

---

## 6. Test Tags & Commands

| Tag | Meaning | Run Frequency |
|---|---|---|
| `@tool` | Nutrition lookup, saving and calorie scenarios with mocked search / local SQLite; most use live Gemini | Every commit |
| `@memory` | Profile read/write/merge & cross-user DB isolation | Every commit / PR |
| `@e2e` | Full multi-turn ADK agent loop & structural plan checks | Pre-merge / CI |
| `@edge` | Unknown foods, conflicting search results, invalid values, cold starts | Every commit / PR |

Scenarios where the user talks to the agent call live Gemini. They make **paid calls** once `GOOGLE_CLOUD_PROJECT` is set in `.env`, and are skipped while it is blank. Only the two scenarios that call a tool directly (invalid calories, invalid weights) run without Gemini.

```bash
# Offline and free: runs the two tool-only scenarios, skips the rest
GOOGLE_CLOUD_PROJECT= uv run pytest

# Nutrition and calorie checks (mostly live Gemini)
pytest -m "tool and not e2e"

# Memory & isolation checks (live Gemini)
pytest -m memory

# Full end-to-end ADK evaluations (live Gemini)
pytest -m e2e
```

---

## 7. Feature Files
1. `features/01_user_profile_memory.feature` — Onboarding interview, partial updates, cross-session retrieval.
2. `features/02_food_nutrition_lookup.feature` — Global/local lookup, Google Search with confirmation, user-local writes & isolation.
3. `features/03_meal_calorie_calc.feature` — Portion totals, weighted kcal/100g, missing/invalid weight guards.
4. `features/04_meal_plan_generation.feature` — 7-day & custom-period plans, ±5% calorie target, cold-start interview.
