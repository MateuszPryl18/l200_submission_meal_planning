"""The user's dietary profile, stored in ADK memory."""

import json

from google.adk.events import Event
from google.adk.tools import ToolContext
from google.genai import types

from . import db

PROFILE_KEY = "dietary_profile"


async def _load(tool_context: ToolContext) -> tuple[dict, list[str]]:
    """Returns the saved profile and the ids of the memories holding it."""
    found = await tool_context.search_memory(PROFILE_KEY)
    entries = [m for m in found.memories if m.author == PROFILE_KEY]
    if not entries:
        return {}, []
    profile = json.loads(entries[-1].content.parts[0].text)[PROFILE_KEY]
    return profile, [entry.id for entry in entries]


def _is_whole_number(value) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and value >= 1
        and value % 1 == 0
    )


def _is_text_list(value) -> bool:
    return isinstance(value, list) and all(
        isinstance(item, str) and item.strip() for item in value
    )


def _result(profile: dict) -> dict:
    result = {"status": "ok", "profile": profile}
    if target := profile.get("daily_kcal_target"):
        result["allowed_daily_kcal"] = {
            "min": round(target * 0.95, 1),
            "max": round(target * 1.05, 1),
        }
    return result


async def get_user_profile(tool_context: ToolContext) -> dict:
    """Reads the current user's saved dietary profile.

    Returns:
        status "ok" with the profile and, if a calorie target is saved, the
        allowed_daily_kcal range for a planned day; or "not_found".
    """
    profile, _ = await _load(tool_context)
    return _result(profile) if profile else {"status": "not_found"}


async def update_user_profile(
    tool_context: ToolContext,
    daily_kcal_target: int | None = None,
    diet_type: str | None = None,
    meals_per_day: int | None = None,
    liked_foods: list[str] | None = None,
    avoided_foods: list[str] | None = None,
) -> dict:
    """Saves dietary profile fields, keeping every field that is not passed.

    Args:
        daily_kcal_target: Daily calorie goal in kcal.
        diet_type: Diet approach, e.g. "high protein".
        meals_per_day: Number of meals per day.
        liked_foods: Foods to add to the saved liked foods.
        avoided_foods: Foods to add to the saved avoided foods.

    Returns:
        status "ok" with the full updated profile, or "error" with a message.
    """
    numbers = {"daily_kcal_target": daily_kcal_target, "meals_per_day": meals_per_day}
    lists = {"liked_foods": liked_foods, "avoided_foods": avoided_foods}
    for field, value in numbers.items():
        if value is not None and not _is_whole_number(value):
            message = f"{field} must be a whole number of at least 1"
            return {"status": "error", "message": message}
    for field, value in lists.items():
        if value is not None and not _is_text_list(value):
            return {"status": "error", "message": f"{field} must be a list of food names"}
    if diet_type is not None and not isinstance(diet_type, str):
        return {"status": "error", "message": "diet_type must be text"}

    saved, old_ids = await _load(tool_context)
    profile = saved | {k: int(v) for k, v in numbers.items() if v is not None}
    if diet_type:
        profile["diet_type"] = db.normalize(diet_type)
    for field, foods in lists.items():
        if foods:
            merged = profile.get(field, []) + [db.normalize(food) for food in foods]
            profile[field] = list(dict.fromkeys(merged))
    if not profile:
        return {"status": "error", "message": "no profile fields were given"}

    text = json.dumps({PROFILE_KEY: profile})
    event = Event(
        author=PROFILE_KEY,
        invocation_id=tool_context.invocation_id,
        content=types.Content(role="user", parts=[types.Part(text=text)]),
    )
    await tool_context.add_events_to_memory(events=[event])
    for memory_id in old_ids:
        await tool_context.delete_memory(memory_id)
    return _result(profile)
