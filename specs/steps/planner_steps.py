"""Steps for 04_meal_plan_generation.feature."""

import re
from collections import Counter

from environment import numbers
from pytest_bdd import parsers, then

DAY = r"(?im)^\W*(day\s+\d+)\b"
WEEKDAY = r"(?im)^\W*((?:mon|tues|wednes|thurs|fri|satur|sun)day)\b"

FOOD_TERMS = {
    "peanuts": r"\bpeanuts?\b",
    "dairy": (
        r"\b(dairy|(butter)?milk|cheeses?|yogh?urts?|butter|cream|whey|ghee|kefir|skyr"
        r"|feta|parmesan|mozzarella|cheddar|ricotta|halloumi|paneer|mascarpone|pesto)\b"
    ),
}
PLANT_BASED = r"\b((almond|coconut|oat|soy) milk|coconut cream|almond butter|butter beans?)\b"


def day_sections(world) -> dict[str, str]:
    """The reply split by day label; text for a repeated label is joined."""
    label = DAY if re.search(DAY, world.reply) else WEEKDAY
    _, *parts = re.split(label, world.reply)
    sections: dict[str, str] = {}
    for label, text in zip(parts[::2], parts[1::2], strict=True):
        label = " ".join(label.lower().split())
        sections[label] = sections.get(label, "") + text
    return sections


def day_meals(world) -> dict[str, list[dict]]:
    """Each day's meals: calculator results whose kcal, kcal/100g and weights it shows.

    A result that equals all the day's other results together is the day's total, not
    a meal.
    """
    # The same foods and weights in another order are the same meal.
    by_foods = {
        tuple(sorted((i["food_name"].lower(), i["grams"]) for i in result["breakdown"])): result
        for call in world.calls("calculate_meal_calories")
        if (result := call.result)["status"] == "ok"
    }
    days = {}
    for label, text in day_sections(world).items():
        shown = Counter(numbers(text))
        found = []
        for result in by_foods.values():
            needed = [result["total_kcal"], result["kcal_per_100g"]]
            needed += [item["grams"] for item in result["breakdown"]]
            if Counter(needed) <= shown:
                found.append(result)
        days[label] = [
            result
            for result in found
            if any(
                abs(sum(r[key] for r in found) - 2 * result[key]) > 1
                for key in ("total_grams", "total_kcal")
            )
        ]
    return days


def mentions(food: str, text: str) -> bool:
    """Whether the text uses the food, ignoring phrases such as "no dairy or peanuts"."""
    any_term = f"({'|'.join(FOOD_TERMS.values())})"
    foods = rf"{any_term}-?( (or|and) {any_term})*"
    absent = r"\b(no|without|free of|free from|avoid(s|ing)?|exclud(es|ing))( any| both)?"
    for ignored in (
        PLANT_BASED,
        rf"{foods}[- ]free\b",
        rf"{absent} {foods}",
        rf"{foods} (is|are) (excluded|avoided)\b",
    ):
        text = re.sub(ignored, "", text, flags=re.I)
    return re.search(FOOD_TERMS[food], text, re.I) is not None


def meal_foods(world) -> set[str]:
    return {
        item["food_name"].lower()
        for meals in day_meals(world).values()
        for meal in meals
        for item in meal["breakdown"]
    }


@then(
    parsers.parse(
        "the agent generates a plan covering exactly {days:d} days with {meals:d} meals per day"
    )
)
def plan_shape(world, days, meals):
    counts = {label: len(found) for label, found in day_meals(world).items()}
    assert len(counts) == days, world.reply
    assert set(counts.values()) == {meals}, counts


@then(parsers.parse("each day's total calories fall between {low:d} and {high:d} kcal"))
def day_totals(world, low, high):
    totals = {
        label: sum(meal["total_kcal"] for meal in meals)
        for label, meals in day_meals(world).items()
    }
    assert totals and all(low <= total <= high for total in totals.values()), totals


@then(parsers.re(r'no meal (?:in the plan )?contains (?P<foods>.+)'))
def avoids_foods(world, foods):
    planned = meal_foods(world)
    assert planned
    lines = [
        line for text in day_sections(world).values() for line in text.splitlines()
    ]
    for food in re.findall(r'"([^"]+)"', foods):
        for text in [*planned, *lines]:
            assert not mentions(food, text), text


@then(parsers.parse('the plan incorporates "{first}" and "{second}"'))
def plan_uses(world, first, second):
    planned = " ".join(meal_foods(world))
    assert first in planned and second in planned


@then(
    "every meal displays both its portion calories and calories per 100g computed via"
    ' "calculate_meal_calories"'
)
def meals_show_calories(world):
    days = day_meals(world)
    assert days and all(len(meals) == world.profile()["meals_per_day"] for meals in days.values())


@then("the agent informs the user it needs their dietary goals and preferences first")
def needs_goals(world):
    assert world.calls("get_user_profile")
    assert re.search(r"goal|preference|calorie", world.reply, re.I)


@then("the agent begins the onboarding interview instead of generating a generic plan")
def starts_interview(world):
    world.assert_asks()
    assert re.search(r"calorie|kcal", world.reply, re.I)
    assert not day_sections(world)
    assert not world.calls("calculate_meal_calories")
