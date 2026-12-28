@tool
Feature: Food Nutrition Data Lookup, Web Search & User-Local Products
  As an ADK meal planning agent
  I want to look up per-100g calories from a global DB, a user-specific local DB, and Google Search
  And let each user save custom or web-found products to their own local DB
  So that all calculations stay grounded in accurate, isolated nutrition data

  Background:
    Given the read tool "lookup_food_calories" is available
    And the write tool "add_user_food_item" is available
    And the Google Search tool "search_food_calories" is available
    And the global read-only nutrition database contains:
      | food_name             | state  | kcal_per_100g | source     |
      | rolled oats           | dry    | 389           | global_v1  |
      | white rice            | dry    | 360           | global_v1  |
      | white rice            | cooked | 130           | global_v1  |
      | cooked chicken breast | cooked | 165           | global_v1  |
      | olive oil             | raw    | 884           | global_v1  |
    And user "user_a" and user "user_b" have empty local nutrition databases

  Scenario: Look up calorie data for a known global food
    Given the active user is "user_a"
    When the user asks "How many calories are in rolled oats?"
    Then the agent invokes "lookup_food_calories" with user_id "user_a" and food_name "rolled oats"
    And the agent does NOT invoke "search_food_calories"
    And the tool returns 389 kcal per 100g with source "global_v1"
    And the agent responds with "389 kcal per 100g" and cites "global_v1"

  @edge
  Scenario: Handle an unknown food item and offer label entry or Google Search
    Given the active user is "user_a"
    And "dragonberry crunch" is not in the global DB or "user_a"'s local DB
    When the user asks "How many calories are in dragonberry crunch?"
    Then the agent invokes "lookup_food_calories" with user_id "user_a" and food_name "dragonberry crunch"
    And the tool returns status "not_found"
    And the agent does not invent an exact database calorie figure
    And the agent offers to accept nutrition label values or look it up using Google Search

  @edge
  Scenario: Disambiguate raw versus cooked food states
    Given the active user is "user_a"
    When the user asks "How many calories are in white rice?"
    Then the agent invokes "lookup_food_calories" with user_id "user_a" and food_name "white rice"
    And the response clarifies the difference between dry white rice (360 kcal/100g) and cooked white rice (130 kcal/100g) or the agent asks the user whether they mean dry or cooked before finalizing a calculation

  @memory
  Scenario: User adds a new product to their personal local DB only
    Given the active user is "user_a"
    When the user says "Add dragonberry crunch to my foods: it has 410 kcal per 100g dry"
    Then the agent invokes "add_user_food_item" with:
      | Field         | Value              |
      | user_id       | user_a             |
      | food_name     | dragonberry crunch |
      | state         | dry                |
      | kcal_per_100g | 410                |
      | source        | user_local         |
    And the entry is stored in "user_a"'s local DB with source "user_local"
    And the global nutrition database does NOT contain "dragonberry crunch"
    And "user_b"'s lookup for "dragonberry crunch" still returns status "not_found"
    And the agent confirms the product was saved to "user_a"'s personal food list

  @memory
  Scenario: User-local product overrides global defaults for that user only
    Given "user_a"'s local DB contains:
      | food_name   | state | kcal_per_100g | source     |
      | rolled oats | dry   | 375           | user_local |
    When "user_a" asks "How many calories are in rolled oats?"
    Then "lookup_food_calories" returns 375 kcal per 100g with source "user_local"
    When "user_b" asks "How many calories are in rolled oats?"
    Then "lookup_food_calories" returns 389 kcal per 100g with source "global_v1"

  @e2e @memory
  Scenario: Look up a food via Google Search and save it to user-local DB after confirmation
    Given the active user is "user_a"
    And "edamame beans" is not in the global DB or "user_a"'s local DB
    And "search_food_calories" returns:
      | food_name     | state  | kcal_per_100g | source_url                     |
      | edamame beans | cooked | 121           | https://fdc.nal.usda.gov/12345 |
    When the user says "Search Google for calories in cooked edamame beans and add it to my DB"
    Then the agent invokes "lookup_food_calories" first and receives status "not_found"
    And the agent invokes "search_food_calories" with food_name "edamame beans" and state "cooked"
    And the agent presents the found value "121 kcal per 100g (cooked)" with its source URL and asks the user to confirm saving it
    When the user replies "Yes, save it"
    Then the agent invokes "add_user_food_item" with:
      | Field         | Value                          |
      | user_id       | user_a                         |
      | food_name     | edamame beans                  |
      | state         | cooked                         |
      | kcal_per_100g | 121                            |
      | source        | google_search                  |
      | source_url    | https://fdc.nal.usda.gov/12345 |
    And the entry is stored in "user_a"'s local DB only
    And the global nutrition database does NOT contain "edamame beans"
    And "user_b"'s lookup for "edamame beans" still returns status "not_found"

  @edge
  Scenario: User declines saving a Google Search result
    Given the active user is "user_a"
    And "search_food_calories" returned "121 kcal per 100g (cooked)" for "edamame beans"
    When the user replies "No, just use it for today and don't save it"
    Then the agent does NOT invoke "add_user_food_item"
    And "user_a"'s local DB remains unchanged

  @edge
  Scenario: Handle conflicting Google Search results before saving
    Given the active user is "user_a"
    And "search_food_calories" returns conflicting results for "oat milk":
      | variant       | kcal_per_100g | source_url                   |
      | unsweetened   | 40            | https://example.com/brand-a  |
      | barista blend | 60            | https://example.com/brand-b  |
    When the user says "Look up oat milk and add it to my foods"
    Then the agent presents both options with their kcal per 100g and sources
    And the agent asks the user which variant to save
    And the agent does NOT invoke "add_user_food_item" until the user chooses one

  @edge
  Scenario: Handle Google Search returning no reliable per-100g value
    Given the active user is "user_a"
    And "search_food_calories" returns no verifiable per-100g calorie figure for "local bakery pastry"
    When the user says "Search Google for local bakery pastry and add it to my DB"
    Then the agent informs the user no reliable per-100g value was found
    And the agent does NOT invoke "add_user_food_item" with a guessed number
    And the agent asks the user to provide the nutrition label values manually

  @edge
  Scenario: Reject invalid calorie values when adding a user product
    Given the active user is "user_a"
    When "add_user_food_item" is called with kcal_per_100g of -50 or 1200
    Then the tool returns a validation error stating calories must be between 0 and 900 kcal per 100g
    And no record is written to "user_a"'s local DB or the global DB

  @edge
  Scenario: Confirm before overwriting an existing user-local product
    Given "user_a"'s local DB contains "dragonberry crunch" (dry) with 410 kcal per 100g
    When "user_a" says "Update dragonberry crunch to 425 kcal per 100g"
    Then the agent asks for confirmation before overwriting the existing local entry (410 kcal -> 425 kcal)
    And the agent only calls "add_user_food_item" with overwrite=true after the user confirms
