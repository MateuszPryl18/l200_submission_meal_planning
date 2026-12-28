"""Steps for 03_meal_calorie_calc.feature."""

from environment import numbers, table
from pytest_bdd import given, then, when

from l200_submission_meal_planning.tools import (
    calculate_meal_calories,
    lookup_food_calories,
)

@given("the food nutrition database contains:")
def database_contains(world, datatable):
    for row in table(datatable):
        found = world.call_tool(
            world.user, lookup_food_calories, food_name=row["food_name"]
        )
        assert found["kcal_per_100g"] == float(row["kcal_per_100g"])


@when('"calculate_meal_calories" is called with a negative or zero total weight')
def calculate_invalid(world):
    world.results = [
        calculate_meal_calories(
            [
                {"food_name": "olive oil", "grams": grams, "kcal_per_100g": 884}
                for grams in weights
            ]
        )
        for weights in ([0], [-100], [100, -50], [50, -50], [])
    ]


@then('the agent invokes "lookup_food_calories" for each ingredient')
def looks_up_each(world):
    # "cooked white rice" may be looked up as "white rice" with state "cooked".
    found = [
        {*call.result["food_name"].split(), call.result["state"]}
        for call in world.calls("lookup_food_calories")
        if call.result["status"] == "ok"
    ]
    for food in ("cooked chicken breast", "cooked white rice", "olive oil"):
        assert any(set(food.split()) <= words for words in found), food


@then('the agent invokes "calculate_meal_calories" with:')
def calculates_with(world, datatable):
    (call,) = world.calls("calculate_meal_calories")
    assert call.args["ingredients"] == [
        {
            "food_name": row["food_name"],
            "grams": float(row["grams"]),
            "kcal_per_100g": float(row["kcal_per_100g"]),
        }
        for row in table(datatable)
    ]


@then("the tool output matches:")
def output_matches(world, datatable):
    result = world.calls("calculate_meal_calories")[-1].result
    for row in table(datatable):
        assert result[row["metric"]] == float(row["value"])


@then(
    "the agent response includes the portion total, the per-100g value, and the"
    " per-ingredient breakdown:"
)
def response_has_breakdown(world, datatable):
    result = world.calls("calculate_meal_calories")[-1].result
    expected = {row["food_name"]: float(row["kcal"]) for row in table(datatable)}
    assert {i["food_name"]: i["kcal"] for i in result["breakdown"]} == expected
    shown = set(numbers(world.reply))
    assert {result["total_kcal"], result["kcal_per_100g"], *expected.values()} <= shown


@then("the agent asks for the weight or serving size of each ingredient")
def asks_weights(world):
    reply = world.reply.lower()
    world.assert_asks()
    assert "weight" in reply or "serving size" in reply or "grams" in reply
    assert "chicken" in reply and "rice" in reply


@then('the agent does not call "calculate_meal_calories" with guessed weights')
def no_guessed_weights(world):
    assert not world.calls("calculate_meal_calories")


@then("the tool returns a validation error")
def validation_error(world):
    assert [result["status"] for result in world.results] == ["error"] * 5
    assert all(result["message"] for result in world.results)


@then("it does not divide by zero when computing kcal_per_100g")
def no_division(world):
    assert not any("kcal_per_100g" in result for result in world.results)
