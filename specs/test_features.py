"""Collects every scenario in specs/features."""

from pytest_bdd import scenarios

pytest_plugins = [
    "environment",
    "steps.profile_steps",
    "steps.nutrition_steps",
    "steps.calculation_steps",
    "steps.planner_steps",
]

scenarios("features")
