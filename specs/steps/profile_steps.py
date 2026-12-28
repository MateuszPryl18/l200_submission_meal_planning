"""Steps for 01_user_profile_memory.feature and the saved profiles in 04."""

import ast
import json
import re

from environment import numbers, table
from pytest_bdd import given, parsers, then, when

from l200_submission_meal_planning.profile_memory import update_user_profile

TOPICS = {
    "Calorie goal": r"calorie|kcal",
    "Diet approach": r"\bdiet\b|high[- ]protein|balanced",
    "Food preferences": r"avoid|allerg|dislike|foods? you (like|love|enjoy)|favou?rite",
    "Planning cadence": r"meals (per|a|each) day|how many (meals|days)|days at a time",
}


def fields(datatable) -> dict:
    return {
        row["Field"]: json.loads(row["Value"])
        if row["Value"].startswith("[") or row["Value"].isdigit()
        else row["Value"]
        for row in table(datatable)
    }


def assert_profile_in_reply(world):
    reply = world.reply.lower()
    profile = world.profile()
    assert profile["daily_kcal_target"] in numbers(reply)
    for food in profile["avoided_foods"]:
        assert food.removesuffix("s") in reply


@given("the user has no saved dietary profile in memory")
def no_profile(world):
    assert world.profile() == {}


@given("the user has a saved dietary profile in memory:")
def saved_profile(world, datatable):
    saved = world.call_tool(world.user, update_user_profile, **fields(datatable))
    assert saved["profile"] == fields(datatable)


@given(parsers.re(r'a previous session saved "(?P<first>.+?)" and "(?P<second>.+?)"'))
def previous_session(world, first, second):
    for assignment in (first, second):
        field, value = assignment.split(" = ")
        value = ast.literal_eval(value)
        # Lists go in one item at a time, so the saved list has to grow by merging.
        for part in [[item] for item in value] if isinstance(value, list) else [value]:
            saved = world.call_tool(world.user, update_user_profile, **{field: part})
            assert saved["status"] == "ok"


@when(parsers.re(r'the user starts a new session and asks "(?P<text>.*)"'))
def new_session(world, text):
    world.say(text, new_session=True)


@then("the agent checks memory for an existing user profile")
@then("the agent reads the profile from persistent memory")
@then("the agent retrieves the user profile from memory")
def reads_profile(world):
    assert world.calls("get_user_profile")
    assert world.calls("get_user_profile")[0].user_id == world.user


@then("the agent asks the user about:")
def asks_topics(world, datatable):
    world.assert_asks()
    for row in table(datatable):
        assert re.search(TOPICS[row["Topic"]], world.reply, re.I), row["Topic"]


@then("the agent saves the structured profile to persistent memory:")
@then("the agent updates persistent memory to:")
def memory_contains(world, datatable):
    profile = world.profile()
    expected = fields(datatable)
    assert {field: profile.get(field) for field in expected} == expected


@then(parsers.re(r'the saved "(?P<field>\w+)" remains? (?P<value>.+)'))
def field_unchanged(world, field, value):
    assert world.profile()[field] == json.loads(value)


@then("the agent confirms the saved preferences back to the user")
@then("the agent confirms the updated profile to the user")
def confirms_profile(world):
    assert_profile_in_reply(world)


@then(
    parsers.parse(
        'the agent responds with a daily target of {kcal:d} kcal and avoided foods "{first}" and "{second}"'
    )
)
def responds_with_goals(world, kcal, first, second):
    assert kcal in numbers(world.reply)
    assert first in world.reply.lower() and second in world.reply.lower()
