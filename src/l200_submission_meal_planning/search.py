"""Web lookup of food calories through a Google Search sub-agent."""

from typing import Annotated, Any

from google.adk.agents import LlmAgent
from google.adk.tools import ToolContext, google_search
from google.adk.tools.agent_tool import AgentTool
from pydantic import AfterValidator, BaseModel, Field, ValidationError

from . import db
from .config import MODEL

INSTRUCTION = """\
You find the calories per 100g of one food with Google Search. The input is JSON
with a food_name and an optional preparation state. Always search; never answer
from your own knowledge.

Return one candidate per distinct value that a source explicitly states:
- food_name: the requested food. When sources differ by variant, add the variant,
  e.g. "oat milk (barista blend)".
- state: "dry", "cooked", "raw" or similar, or null if the source does not say.
  If a state was requested, only return values for that state.
- kcal_per_100g: kcal, not kJ. Use the per-100g value from the source. Convert a
  per-serving value only when the source states the serving's exact weight in
  grams. Never estimate or average.
- source_url: the address of the page that states the value. Never invent one.

If no source gives a reliable value, return an empty candidates list.
"""


def _check_url(url: str) -> str:
    if not url.startswith(("http://", "https://")):
        raise ValueError("source_url must be a web address")
    return url


class FoodQuery(BaseModel):
    food_name: str = Field(description='Name of the food, e.g. "edamame beans".')
    state: str | None = Field(
        default=None,
        description='Preparation state, e.g. "dry", "cooked" or "raw". Omit if unknown.',
    )


class Candidate(BaseModel):
    food_name: str
    state: str | None = None
    kcal_per_100g: float = Field(ge=0, le=900)
    source_url: Annotated[str, AfterValidator(_check_url)]


class SearchResult(BaseModel):
    candidates: list[Candidate]


class FoodSearchTool(AgentTool):
    """Turns the sub-agent's reply into the search_food_calories contract."""

    async def run_async(self, *, args: dict[str, Any], tool_context: ToolContext) -> Any:
        try:
            query = FoodQuery.model_validate(args)
        except ValidationError:
            return {"status": "error", "message": "food_name must be given as text"}
        try:
            result = await super().run_async(args=args, tool_context=tool_context)
            candidates = SearchResult.model_validate(result).candidates
        except ValidationError:
            candidates = []
        if not candidates:
            return {
                "status": "not_found",
                "food_name": db.normalize(query.food_name),
                "state": db.normalize(query.state or "") or None,
            }
        return {
            "status": "ok",
            "candidates": [
                {
                    "food_name": db.normalize(c.food_name),
                    "state": db.normalize(c.state or "") or None,
                    "kcal_per_100g": c.kcal_per_100g,
                    "source_url": c.source_url,
                }
                for c in candidates
            ],
        }


search_food_calories = FoodSearchTool(
    LlmAgent(
        name="search_food_calories",
        model=MODEL,
        description=(
            "Searches Google for a food's calories per 100g. Returns status \"ok\""
            " with candidates (food_name, state, kcal_per_100g, source_url), or"
            " \"not_found\". Saves nothing. Call lookup_food_calories first."
        ),
        instruction=INSTRUCTION,
        input_schema=FoodQuery,
        output_schema=SearchResult,
        tools=[google_search],
    )
)
