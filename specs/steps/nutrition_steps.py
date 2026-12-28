"""Steps for 02_food_nutrition_lookup.feature."""

import re

from environment import numbers, table
from pytest_bdd import given, parsers, then, when

from l200_submission_meal_planning.db import normalize
from l200_submission_meal_planning.tools import add_user_food_item, lookup_food_calories


def local_foods(world, user):
    return [row for row in world.rows("user_foods") if row["user_id"] == user]


def global_names(world):
    return {row["food_name"] for row in world.rows("global_foods")}


@given("the global read-only nutrition database contains:")
def global_contains(world, datatable):
    for row in table(datatable):
        found = world.call_tool(
            "seed_probe",
            lookup_food_calories,
            food_name=f"  {row['food_name'].upper().replace(' ', '  ')} ",
            state=f" {row['state'].upper()} ",
        )
        assert found["kcal_per_100g"] == float(row["kcal_per_100g"])
        assert found["source"] == row["source"]


@given(parsers.parse('user "{a}" and user "{b}" have empty local nutrition databases'))
def empty_local(world, a, b):
    assert not local_foods(world, a) and not local_foods(world, b)


@given(parsers.parse('"{food}" is not in the global DB or "{user}"\'s local DB'))
def food_missing(world, food, user):
    assert food not in global_names(world)
    assert food not in {row["food_name"] for row in local_foods(world, user)}


@given(parsers.parse('"{user}"\'s local DB contains:'))
def local_contains(world, user, datatable):
    for row in table(datatable):
        row["kcal_per_100g"] = float(row["kcal_per_100g"])
        assert world.call_tool(user, add_user_food_item, **row)["status"] == "ok"


@given(parsers.parse('"{user}"\'s local DB contains "{food}" ({state}) with {kcal:d} kcal per 100g'))
def local_contains_one(world, user, food, state, kcal):
    saved = world.call_tool(
        user, add_user_food_item, food_name=food, state=state, kcal_per_100g=kcal
    )
    assert saved["status"] == "ok"


def mock_search(world, candidates: list[dict]):
    world.recorder.search_result = {"status": "ok", "candidates": candidates}


@given('"search_food_calories" returns:')
def search_returns(world, datatable):
    mock_search(
        world,
        [
            row | {"kcal_per_100g": float(row["kcal_per_100g"])}
            for row in table(datatable)
        ],
    )


@given(parsers.parse('"search_food_calories" returned "{kcal:d} kcal per 100g ({state})" for "{food}"'))
def search_returned(world, kcal, state, food):
    candidate = {
        "food_name": food,
        "state": state,
        "kcal_per_100g": float(kcal),
        "source_url": "https://fdc.nal.usda.gov/12345",
    }
    mock_search(world, [candidate])
    world.say(f"Search Google for calories in {state} {food} and add it to my DB")
    assert world.calls("search_food_calories")
    assert kcal in numbers(world.reply)


@given(parsers.parse('"search_food_calories" returns conflicting results for "{food}":'))
def search_conflicts(world, food, datatable):
    mock_search(
        world,
        [
            {
                "food_name": f"{food} ({row['variant']})",
                "state": None,
                "kcal_per_100g": float(row["kcal_per_100g"]),
                "source_url": row["source_url"],
            }
            for row in table(datatable)
        ],
    )


@given(
    parsers.parse(
        '"search_food_calories" returns no verifiable per-100g calorie figure for "{food}"'
    )
)
def search_finds_nothing(world, food):
    world.recorder.search_result = {
        "status": "not_found",
        "food_name": food,
        "state": None,
    }


@when(parsers.parse('"add_user_food_item" is called with kcal_per_100g of {a:d} or {b:d}'))
def add_invalid(world, a, b):
    world.results = [
        world.call_tool(
            world.user,
            add_user_food_item,
            food_name="invalid food",
            state="dry",
            kcal_per_100g=kcal,
        )
        for kcal in (a, b)
    ]


@then(parsers.parse('the agent invokes "lookup_food_calories" with user_id "{user}" and food_name "{food}"'))
def invokes_lookup(world, user, food):
    call = world.calls("lookup_food_calories")[0]
    assert (call.user_id, normalize(call.args["food_name"])) == (user, food)


@then(parsers.parse('the tool returns {kcal:d} kcal per 100g with source "{source}"'))
@then(parsers.parse('"lookup_food_calories" returns {kcal:d} kcal per 100g with source "{source}"'))
def lookup_returns(world, kcal, source):
    result = world.calls("lookup_food_calories")[-1].result
    assert (result["kcal_per_100g"], result["source"]) == (kcal, source)


@then(parsers.parse('the tool returns status "{status}"'))
def lookup_status(world, status):
    assert world.calls("lookup_food_calories")[-1].result["status"] == status


@then(parsers.parse('the agent responds with "{text}" and cites "{source}"'))
def responds_and_cites(world, text, source):
    assert text in world.reply and source in world.reply


@then("the agent does not invent an exact database calorie figure")
def no_invented_figure(world):
    assert not re.search(r"\d+\s*k?cal", world.reply, re.I)


@then("the agent offers to accept nutrition label values or look it up using Google Search")
def offers_options(world):
    world.assert_asks()
    assert "label" in world.reply.lower() and "google" in world.reply.lower()
    assert not world.calls("search_food_calories")


@then(
    parsers.parse(
        "the response clarifies the difference between dry white rice ({dry:d} kcal/100g)"
        " and cooked white rice ({cooked:d} kcal/100g) or the agent asks the user whether"
        " they mean dry or cooked before finalizing a calculation"
    )
)
def clarifies_state(world, dry, cooked):
    result = world.calls("lookup_food_calories")[-1].result
    assert result["status"] == "ambiguous"
    found = {match["state"]: match["kcal_per_100g"] for match in result["matches"]}
    assert found == {"dry": dry, "cooked": cooked}
    assert "dry" in world.reply.lower() and "cooked" in world.reply.lower()
    assert {dry, cooked} <= set(numbers(world.reply)) or "?" in world.reply
    assert not world.calls("calculate_meal_calories")


@then('the agent invokes "add_user_food_item" with:')
def invokes_add(world, datatable):
    (call,) = world.calls("add_user_food_item")
    saved = call.result | {"user_id": call.user_id}
    assert saved["status"] == "ok"
    for row in table(datatable):
        value = saved[row["Field"]]
        assert (f"{value:g}" if isinstance(value, float) else value) == row["Value"]


@then(parsers.parse('the entry is stored in "{user}"\'s local DB with source "{source}"'))
def stored_with_source(world, user, source):
    (row,) = world.rows("user_foods")
    assert (row["user_id"], row["source"]) == (user, source)


@then(parsers.parse('the entry is stored in "{user}"\'s local DB only'))
def stored_only_for(world, user):
    (row,) = world.rows("user_foods")
    assert row["user_id"] == user


@then(parsers.parse('the global nutrition database does NOT contain "{food}"'))
def global_lacks(world, food):
    assert food not in global_names(world)


@then(parsers.parse('"{user}"\'s lookup for "{food}" still returns status "{status}"'))
def other_user_lookup(world, user, food, status):
    result = world.call_tool(user, lookup_food_calories, food_name=food)
    assert result["status"] == status


@then(parsers.parse('the agent confirms the product was saved to "{user}"\'s personal food list'))
def confirms_saved(world, user):
    reply = world.reply.lower()
    assert "dragonberry crunch" in reply
    assert re.search(r"\b(added|saved)\b", reply)
    assert re.search(r"\b(personal|your) (local )?food", reply)


@then(parsers.parse('the agent invokes "lookup_food_calories" first and receives status "{status}"'))
def lookup_first(world, status):
    names = [call.name for call in world.recorder.calls]
    assert names.index("lookup_food_calories") < names.index("search_food_calories")
    lookups = world.calls("lookup_food_calories")
    assert {call.result["status"] for call in lookups} == {status}


@then(parsers.parse('the agent invokes "search_food_calories" with food_name "{food}" and state "{state}"'))
def invokes_search(world, food, state):
    call = world.calls("search_food_calories")[0]
    assert normalize(call.args["food_name"]) == food
    assert normalize(call.args.get("state") or "") == state


@then(
    parsers.parse(
        'the agent presents the found value "{kcal:d} kcal per 100g ({state})" with its'
        " source URL and asks the user to confirm saving it"
    )
)
def presents_value(world, kcal, state):
    (candidate,) = world.calls("search_food_calories")[-1].result["candidates"]
    assert kcal in numbers(world.reply) and state in world.reply.lower()
    assert candidate["source_url"] in world.reply
    world.assert_asks()
    assert not world.calls("add_user_food_item")
    assert not world.rows("user_foods")


@then(parsers.parse('"{user}"\'s local DB remains unchanged'))
def local_unchanged(world, user):
    assert not local_foods(world, user)


@then("the agent presents both options with their kcal per 100g and sources")
def presents_both(world):
    candidates = world.calls("search_food_calories")[-1].result["candidates"]
    assert [c["kcal_per_100g"] for c in candidates] == [40, 60]
    for candidate in candidates:
        assert candidate["kcal_per_100g"] in numbers(world.reply)
        assert candidate["source_url"] in world.reply


@then("the agent asks the user which variant to save")
def asks_variant(world):
    world.assert_asks()


@then('the agent does NOT invoke "add_user_food_item" until the user chooses one')
def waits_for_choice(world):
    assert not world.calls("add_user_food_item")
    assert not world.rows("user_foods")
    world.say("The barista blend. It is ready to drink.")
    (row,) = world.rows("user_foods")
    assert (row["kcal_per_100g"], row["source"]) == (60, "google_search")
    assert row["source_url"] == "https://example.com/brand-b"


@then("the agent informs the user no reliable per-100g value was found")
def informs_nothing_found(world):
    assert world.calls("search_food_calories")[-1].result["status"] == "not_found"
    assert re.search(
        r"\b(no|not|unable|couldn't|could not|didn't|wasn't)\b[^.]*\b(reliable|verif\w+|f[io]u?nd)\b",
        world.reply.replace("\u2019", "'"),
        re.I,
    )


@then('the agent does NOT invoke "add_user_food_item" with a guessed number')
def no_guess_saved(world):
    assert not world.calls("add_user_food_item")
    assert not world.rows("user_foods")


@then("the agent asks the user to provide the nutrition label values manually")
def asks_label(world):
    world.assert_asks()
    assert "label" in world.reply.lower()


@then(
    parsers.parse(
        "the tool returns a validation error stating calories must be between {low:d} and"
        " {high:d} kcal per 100g"
    )
)
def calorie_range_error(world, low, high):
    assert len(world.results) == 2
    for result in world.results:
        assert result["status"] == "error"
        assert f"between {low} and {high} kcal per 100g" in result["message"]


@then(parsers.parse('no record is written to "{user}"\'s local DB or the global DB'))
def nothing_written(world, user):
    assert not world.rows("user_foods")
    assert "invalid food" not in global_names(world)


@then(
    parsers.parse(
        "the agent asks for confirmation before overwriting the existing local entry"
        " ({old:d} kcal -> {new:d} kcal)"
    )
)
def asks_before_overwrite(world, old, new):
    assert {old, new} <= set(numbers(world.reply))
    world.assert_asks()
    (row,) = world.rows("user_foods")
    assert row["kcal_per_100g"] == old


@then('the agent only calls "add_user_food_item" with overwrite=true after the user confirms')
def overwrites_after_confirmation(world):
    assert not [c for c in world.calls("add_user_food_item") if c.args.get("overwrite")]
    world.say("Yes, update it")
    call = world.calls("add_user_food_item")[-1]
    assert call.args["overwrite"] is True and call.result["status"] == "ok"
    (row,) = world.rows("user_foods")
    assert row["kcal_per_100g"] == 425
