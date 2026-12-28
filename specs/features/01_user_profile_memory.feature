@memory
Feature: User Dietary Profile & Memory Persistence
  As a user managing my diet
  I want the agent to interview me about my goals and preferences and remember them
  So that future meal plans match my needs without repeating myself

  Background:
    Given the ADK meal planning agent is initialized
    And persistent user memory is enabled

  @e2e
  Scenario: Interview a new user and save dietary goals to memory
    Given the user has no saved dietary profile in memory
    When the user says "Help me plan my meals"
    Then the agent checks memory for an existing user profile
    And the agent asks the user about:
      | Topic            |
      | Calorie goal     |
      | Diet approach    |
      | Food preferences |
      | Planning cadence |
    When the user replies "I want 2000 kcal a day, high protein, 3 meals a day, I love chicken and oats, and I avoid peanuts"
    Then the agent saves the structured profile to persistent memory:
      | Field             | Value               |
      | daily_kcal_target | 2000                |
      | diet_type         | high protein        |
      | meals_per_day     | 3                   |
      | liked_foods       | ["chicken", "oats"] |
      | avoided_foods     | ["peanuts"]         |
    And the agent confirms the saved preferences back to the user

  @e2e
  Scenario: Update existing preferences without overwriting unrelated fields
    Given the user has a saved dietary profile in memory:
      | Field             | Value               |
      | daily_kcal_target | 2000                |
      | diet_type         | high protein        |
      | meals_per_day     | 3                   |
      | liked_foods       | ["chicken", "oats"] |
      | avoided_foods     | ["peanuts"]         |
    When the user says "Actually, change my goal to 1800 kcal and add dairy to my avoid list"
    Then the agent updates persistent memory to:
      | Field             | Value                  |
      | daily_kcal_target | 1800                   |
      | avoided_foods     | ["peanuts", "dairy"]   |
    And the saved "liked_foods" remain ["chicken", "oats"]
    And the saved "diet_type" remains "high protein"
    And the agent confirms the updated profile to the user

  @edge
  Scenario: Retrieve saved profile in a new session
    Given a previous session saved "daily_kcal_target = 1800" and "avoided_foods = ['peanuts', 'dairy']"
    When the user starts a new session and asks "What are my current diet goals?"
    Then the agent reads the profile from persistent memory
    And the agent responds with a daily target of 1800 kcal and avoided foods "peanuts" and "dairy"
