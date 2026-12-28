"""Deterministic nutrition tools exposed to the agent."""

import math

from google.adk.tools import ToolContext

from . import db


def _error(message: str, **extra) -> dict:
    return {"status": "error", "message": message, **extra}


def _is_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def lookup_food_calories(
    food_name: str, tool_context: ToolContext, state: str | None = None
) -> dict:
    """Looks up calories per 100g in the user's own foods, then the global database.

    Args:
        food_name: Name of the food, e.g. "white rice".
        state: Preparation state, e.g. "dry", "cooked" or "raw". Omit if unknown.

    Returns:
        status "ok" with kcal_per_100g and source; "ambiguous" with a list of
        matches when several states exist; or "not_found".
    """
    food_name = db.normalize(food_name)
    state = db.normalize(state or "") or None
    matches = db.find_foods(tool_context.state["user_id"], food_name, state)
    if not matches:
        return {"status": "not_found", "food_name": food_name, "state": state}
    if len(matches) > 1:
        return {"status": "ambiguous", "food_name": food_name, "matches": matches}
    return {"status": "ok", **matches[0]}


def add_user_food_item(
    food_name: str,
    state: str,
    kcal_per_100g: float,
    tool_context: ToolContext,
    source: str = "user_local",
    source_url: str | None = None,
    overwrite: bool = False,
) -> dict:
    """Saves a food to the current user's personal food list.

    Args:
        food_name: Name of the food.
        state: Preparation state, e.g. "dry", "cooked" or "raw".
        kcal_per_100g: Calories per 100g, between 0 and 900.
        source: "user_local" for values given by the user, "google_search" for
            values found on the web.
        source_url: Web page the value came from, if any.
        overwrite: Replace an existing entry. Only set to true after the user has
            confirmed the change.

    Returns:
        status "ok" with the saved entry, or "error" with a message, plus the
        existing entry when overwrite is needed.
    """
    food_name, state = db.normalize(food_name), db.normalize(state)
    if not food_name or not state:
        return _error("food_name and state must not be empty")
    if not _is_number(kcal_per_100g) or not 0 <= kcal_per_100g <= 900:
        return _error("calories must be between 0 and 900 kcal per 100g")
    if source not in ("user_local", "google_search"):
        return _error('source must be "user_local" or "google_search"')

    food = {
        "food_name": food_name,
        "state": state,
        "kcal_per_100g": float(kcal_per_100g),
        "source": source,
        "source_url": source_url,
    }
    existing = db.save_user_food(tool_context.state["user_id"], food, overwrite)
    if existing:
        return _error(
            f"{food_name} ({state}) is already saved with"
            f" {existing['kcal_per_100g']:g} kcal per 100g; ask the user to confirm"
            " before overwriting",
            existing=existing,
        )
    return {"status": "ok", **food}


def calculate_meal_calories(ingredients: list[dict]) -> dict:
    """Calculates a meal's total calories and its weighted calories per 100g.

    Args:
        ingredients: One item per ingredient, each with the keys "food_name"
            (str), "grams" (float) and "kcal_per_100g" (float).

    Returns:
        status "ok" with total_grams, total_kcal, kcal_per_100g and a
        per-ingredient breakdown, or "error" with a message.
    """
    for item in ingredients:
        if not item.get("food_name"):
            return _error("every ingredient needs a food_name")
        for key in ("grams", "kcal_per_100g"):
            if not _is_number(item.get(key)) or item[key] < 0:
                return _error(f"{item['food_name']}: {key} must be a non-negative number")

    total_grams = round(sum(item["grams"] for item in ingredients), 1)
    if total_grams <= 0:
        return _error("total weight must be greater than 0 grams")

    breakdown = [
        {
            "food_name": item["food_name"],
            "grams": float(item["grams"]),
            "kcal": round((item["grams"] / 100.0) * item["kcal_per_100g"], 1),
        }
        for item in ingredients
    ]
    total_kcal = round(sum(item["kcal"] for item in breakdown), 1)
    return {
        "status": "ok",
        "total_grams": float(total_grams),
        "total_kcal": float(total_kcal),
        "kcal_per_100g": round((total_kcal / total_grams) * 100.0, 1),
        "breakdown": breakdown,
    }
