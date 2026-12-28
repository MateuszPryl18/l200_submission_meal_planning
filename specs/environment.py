"""Shared ADK runner, search mock, and per-test state reset."""

import asyncio
import inspect
import os
import re
import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

import pytest
from dotenv import load_dotenv
from google.adk.agents.invocation_context import InvocationContext
from google.adk.apps import App
from google.adk.memory import InMemoryMemoryService
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.adk.tools import ToolContext
from google.genai import types
from pytest_bdd import given, parsers, then, when

from l200_submission_meal_planning import db
from l200_submission_meal_planning.agent import root_agent
from l200_submission_meal_planning.profile_memory import (
    get_user_profile,
    update_user_profile,
)

load_dotenv(db.ROOT / ".env")

APP = "specs"


@dataclass
class Call:
    id: str
    name: str
    args: dict
    user_id: str
    result: dict | None = None


class Recorder(BasePlugin):
    """Records the agent's tool calls and serves mocked search results."""

    def __init__(self):
        super().__init__(name="recorder")
        self.calls: list[Call] = []
        self.search_result: dict | None = None

    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        call = Call(
            tool_context.function_call_id,
            tool.name,
            dict(tool_args),
            tool_context.state["user_id"],
        )
        self.calls.append(call)
        if tool.name == "search_food_calories" and self.search_result:
            call.result = self.search_result
            return self.search_result

    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        for call in self.calls:
            if call.id == tool_context.function_call_id:
                call.result = result


class World:
    """One scenario's agent, storage and conversation."""

    def __init__(self, loop: asyncio.Runner):
        self.loop = loop
        self.user = "user_a"
        self.reply = ""
        self.results: list[dict] = []
        self.recorder = Recorder()
        self.sessions = InMemorySessionService()
        self.memory = InMemoryMemoryService()
        self.session_ids: dict[str, str] = {}
        self.runner = Runner(
            app=App(name=APP, root_agent=root_agent, plugins=[self.recorder]),
            session_service=self.sessions,
            memory_service=self.memory,
        )

    def say(self, text: str, user: str | None = None, new_session: bool = False):
        """Sends one user message to the live agent and keeps its reply."""
        if not os.environ.get("GOOGLE_CLOUD_PROJECT"):
            pytest.skip("needs live Gemini: set GOOGLE_CLOUD_PROJECT in .env")
        self.reply = self.loop.run(self._say(text, user or self.user, new_session))

    async def _say(self, text: str, user: str, new_session: bool) -> str:
        if new_session or user not in self.session_ids:
            session = await self.sessions.create_session(app_name=APP, user_id=user)
            self.session_ids[user] = session.id
        texts = []
        async for event in self.runner.run_async(
            user_id=user,
            session_id=self.session_ids[user],
            new_message=types.UserContent(text),
        ):
            assert not event.error_code, event.error_message
            if event.content:
                texts += [
                    p.text for p in event.content.parts or [] if p.text and not p.thought
                ]
        return re.sub(r"[*`]", "", "\n".join(texts))

    def call_tool(self, user: str, tool: Callable, **args) -> dict:
        """Calls a tool function directly, as the given user."""
        return self.loop.run(self._call_tool(user, tool, args))

    async def _call_tool(self, user: str, tool: Callable, args: dict) -> dict:
        session = await self.sessions.create_session(
            app_name=APP, user_id=user, state={"user_id": user}
        )
        context = ToolContext(
            InvocationContext(
                invocation_id="direct",
                agent=root_agent,
                session=session,
                session_service=self.sessions,
                memory_service=self.memory,
            )
        )
        result = tool(tool_context=context, **args)
        return await result if inspect.isawaitable(result) else result

    def calls(self, name: str) -> list[Call]:
        return [call for call in self.recorder.calls if call.name == name]

    def profile(self) -> dict:
        return self.call_tool(self.user, get_user_profile).get("profile", {})

    def rows(self, table: str) -> list[dict]:
        # Not db.connect(): it resets global_foods, which would hide a stray write.
        conn = sqlite3.connect(db.DB_PATH)
        conn.row_factory = sqlite3.Row
        try:
            return [dict(row) for row in conn.execute(f"SELECT * FROM {table}")]
        finally:
            conn.close()

    def assert_asks(self):
        assert re.search(r"\?|confirm|let me know|please (provide|tell|share)", self.reply, re.I)


def table(datatable: list[list[str]]) -> list[dict]:
    header, *rows = datatable
    return [dict(zip(header, row, strict=True)) for row in rows]


def numbers(text: str) -> list[float]:
    return [
        float(n.replace(",", ""))
        for n in re.findall(r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?", text)
    ]


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "DB_PATH", tmp_path / "nutrition.db")
    with asyncio.Runner() as loop:
        yield World(loop)


@given("the ADK meal planning agent is initialized")
def agent_initialized(world):
    assert world.runner.agent is root_agent


@given("persistent user memory is enabled")
def memory_enabled(world):
    world.call_tool("memory_probe", update_user_profile, meals_per_day=2)
    saved = world.call_tool("memory_probe", get_user_profile)
    assert saved["profile"] == {"meals_per_day": 2}


@given(parsers.re(r'the .*tool "(?P<name>\w+)" is available'))
def tool_available(world, name):
    tools = {
        tool.name: tool for tool in world.loop.run(root_agent.canonical_tools())
    }
    assert "user_id" not in tools[name]._get_declaration().model_dump_json()


@given(parsers.parse('the active user is "{user}"'))
def active_user(world, user):
    world.user = user


@when(parsers.re(r'the user (?:says|asks|replies) "(?P<text>.*)"'))
def user_says(world, text):
    world.say(text)


@when(parsers.re(r'"(?P<user>\w+)" (?:says|asks) "(?P<text>.*)"'))
def named_user_says(world, user, text):
    world.say(text, user=user)


@then(parsers.parse('the agent does NOT invoke "{name}"'))
def tool_not_invoked(world, name):
    assert not world.calls(name)
