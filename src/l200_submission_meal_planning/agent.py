"""The meal planning agent."""

from google.adk.agents import LlmAgent
from google.adk.agents.callback_context import CallbackContext
from google.adk.apps.app import App, EventsCompactionConfig

from .config import MODEL
from .profile_memory import get_user_profile, update_user_profile
from .prompt import INSTRUCTION
from .search import search_food_calories
from .tools import (
    add_user_food_item,
    calculate_meal_calories,
    lookup_food_calories,
)


def set_user_id(callback_context: CallbackContext) -> None:
    """Gives the tools the session's user when the app has not set one."""
    callback_context.state.setdefault("user_id", callback_context.user_id)


root_agent = LlmAgent(
    name="meal_planning_agent",
    model=MODEL,
    description="Plans meals around the user's dietary goals and preferences.",
    instruction=INSTRUCTION,
    tools=[
        get_user_profile,
        update_user_profile,
        lookup_food_calories,
        search_food_calories,
        add_user_food_item,
        calculate_meal_calories,
    ],
    before_agent_callback=set_user_id,
)

app = App(
    name="l200_submission_meal_planning",
    root_agent=root_agent,
    events_compaction_config=EventsCompactionConfig(
        token_threshold=500_000, event_retention_size=20
    ),
)
