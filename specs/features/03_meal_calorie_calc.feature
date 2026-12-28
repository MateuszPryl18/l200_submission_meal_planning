@tool
Feature: Meal Calorie Calculation (Portion & Per 100g)
  As a user tracking what I eat
  I want exact calorie calculations for both my full meal portion and per 100g
  So that I can log meals accurately and compare calorie density

  Background:
    Given the food nutrition database contains:
      | food_name             | kcal_per_100g |
      | cooked chicken breast | 165           |
      | cooked white rice     | 130           |
      | olive oil             | 884           |
    And the calculator tool "calculate_meal_calories" is available

  Scenario: Calculate total portion calories and weighted calories per 100g
    When the user asks "Calculate the calories for 150g cooked chicken breast, 200g cooked white rice, and 10g olive oil"
    Then the agent invokes "lookup_food_calories" for each ingredient
    And the agent invokes "calculate_meal_calories" with:
      | food_name             | grams | kcal_per_100g |
      | cooked chicken breast | 150   | 165           |
      | cooked white rice     | 200   | 130           |
      | olive oil             | 10    | 884           |
    And the tool output matches:
      | metric            | value |
      | total_grams       | 360   |
      | total_kcal        | 595.9 |
      | kcal_per_100g     | 165.5 |
    And the agent response includes the portion total, the per-100g value, and the per-ingredient breakdown:
      | food_name             | kcal  |
      | cooked chicken breast | 247.5 |
      | cooked white rice     | 260.0 |
      | olive oil             | 88.4  |

  @edge
  Scenario: Request missing portion weights before calculating
    When the user says "How many calories are in my chicken and rice bowl?"
    Then the agent asks for the weight or serving size of each ingredient
    And the agent does not call "calculate_meal_calories" with guessed weights

  @edge
  Scenario: Reject invalid or non-positive ingredient weights
    When "calculate_meal_calories" is called with a negative or zero total weight
    Then the tool returns a validation error
    And it does not divide by zero when computing kcal_per_100g
