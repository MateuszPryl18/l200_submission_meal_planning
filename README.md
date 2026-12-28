# l200_submission_meal_planning
An ADK agent which aims to help with planning meals for users which match their nutrition goals.

## Setup
Requires [uv](https://docs.astral.sh/uv/) and a Google Cloud project with the Vertex AI API enabled.

1. Install dependencies: `uv sync`
2. Set `GOOGLE_CLOUD_PROJECT` in `.env`, which is not in git. A new checkout needs the whole file:
   ```
   GOOGLE_GENAI_USE_ENTERPRISE=TRUE
   GOOGLE_CLOUD_PROJECT=<your project>
   GOOGLE_CLOUD_LOCATION=global
   ```
3. Sign in: `gcloud auth application-default login`

## Run
```bash
uv run adk web src                                 # browser UI
uv run adk run src/l200_submission_meal_planning   # terminal
```

The model is set in `src/l200_submission_meal_planning/config.py`.

## What is stored
- **Dietary profiles** are kept in ADK's in-memory memory service. They carry over between sessions but are **lost when the process stops**.
- **Foods you save** are kept in `data/nutrition.db` and survive restarts.

## Tests
See [specs/README.md](specs/README.md#6-test-tags--commands) for the test commands; run them with `uv run`.
