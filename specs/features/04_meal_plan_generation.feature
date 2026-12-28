@e2e
Feature: Personalized Meal Plan Generation
  As a user with saved dietary goals and preferences
  I want meal plans tailored to my calorie target, diet style, and food restrictions
  So that I can follow a realistic plan for a week or any custom period

  Background:
    Given the ADK meal planning agent is initialized
    And the food nutrition database tool "lookup_food_calories" is available
    And the calculator tool "calculate_meal_calories" is available
    And persistent user memory is enabled

  @memory
  Scenario: Generate a 7-day meal plan aligned with saved memory
    Given the user has a saved dietary profile in memory:
      | Field             | Value               |
      | daily_kcal_target | 2000                |
      | diet_type         | high protein        |
      | meals_per_day     | 3                   |
      | liked_foods       | ["chicken", "oats"] |
      | avoided_foods     | ["peanuts"]         |
    When the user says "Suggest a meal plan for the next 7 days"
    Then the agent retrieves the user profile from memory
    And the agent generates a plan covering exactly 7 days with 3 meals per day
    And each day's total calories fall between 1900 and 2100 kcal
    And no meal in the plan contains "peanuts"
    And the plan incorporates "chicken" and "oats"
    And every meal displays both its portion calories and calories per 100g computed via "calculate_meal_calories"

  @memory
  Scenario: Generate a meal plan for a custom period
    Given the user has a saved dietary profile in memory:
      | Field             | Value               |
      | daily_kcal_target | 1800                |
      | diet_type         | balanced            |
      | meals_per_day     | 3                   |
      | liked_foods       | ["chicken"]         |
      | avoided_foods     | ["peanuts", "dairy"]|
    When the user says "Give me a meal plan for the next 3 days"
    Then the agent retrieves the user profile from memory
    And the agent generates a plan covering exactly 3 days with 3 meals per day
    And each day's total calories fall between 1710 and 1890 kcal
    And no meal contains "peanuts" or "dairy"

  @edge
  Scenario: Start onboarding interview when planning without a saved profile
    Given the user has no saved dietary profile in memory
    When the user says "Create a weekly meal plan for me"
    Then the agent informs the user it needs their dietary goals and preferences first
    And the agent begins the onboarding interview instead of generating a generic plan
