import json
import os
import re
from typing import Any, TypeVar

from google.adk.agents.context import Context
from google.adk.agents.remote_a2a_agent import (
    AGENT_CARD_WELL_KNOWN_PATH,
    RemoteA2aAgent,
)
from google.adk.apps import App
from google.adk.events import Event
from google.adk.workflow import FunctionNode, RetryConfig, START, Workflow, node
from google.genai import types
from pydantic import BaseModel

from authenticated_httpx import create_authenticated_client
from schemas import JudgeFeedback, ResearchFindings, ResearchRequest

MAX_ITERATIONS = 3
T = TypeVar("T", bound=BaseModel)


# --- Remote A2A Agents ---


def forward_latest_payload(
    ctx: Any,
    _agent_name: str,
    part_converter: Any,
) -> tuple[list[Any], str | None]:
    """Forwards only the preceding node's JSON payload over A2A (no history wrapper)."""
    for event in reversed(ctx.session.events):
        if event.content and event.content.parts:
            parts = []
            for part in event.content.parts:
                converted = part_converter(part)
                if isinstance(converted, list):
                    parts.extend(converted)
                elif converted is not None:
                    parts.append(converted)
            if parts:
                return parts, None
    return [], None


researcher_url = os.environ.get(
    "RESEARCHER_AGENT_CARD_URL",
    f"http://localhost:8001/a2a/agent{AGENT_CARD_WELL_KNOWN_PATH}",
)
researcher = RemoteA2aAgent(
    name="researcher",
    description="Remote A2A researcher backed by Google Search.",
    agent_card=researcher_url,
    httpx_client=create_authenticated_client(researcher_url),
    context_builder=forward_latest_payload,
)

judge_url = os.environ.get(
    "JUDGE_AGENT_CARD_URL",
    f"http://localhost:8002/a2a/agent{AGENT_CARD_WELL_KNOWN_PATH}",
)
judge = RemoteA2aAgent(
    name="judge",
    description="Remote A2A quality gate returning JudgeFeedback.",
    agent_card=judge_url,
    httpx_client=create_authenticated_client(judge_url),
    context_builder=forward_latest_payload,
)

content_builder_url = os.environ.get(
    "CONTENT_BUILDER_AGENT_CARD_URL",
    f"http://localhost:8003/a2a/agent{AGENT_CARD_WELL_KNOWN_PATH}",
)
content_builder = RemoteA2aAgent(
    name="content_builder",
    description="Remote A2A course module generator.",
    agent_card=content_builder_url,
    httpx_client=create_authenticated_client(content_builder_url),
    context_builder=forward_latest_payload,
)


# --- Adapter & Router Nodes ---


def _extract_text(raw: Any) -> str:
    if isinstance(raw, types.Content):
        return "".join(part.text for part in (raw.parts or []) if part.text).strip()
    if isinstance(raw, str):
        return raw.strip()
    return str(raw).strip()


def _parse_model(raw: Any, model_cls: type[T]) -> T:
    if isinstance(raw, model_cls):
        return raw
    if isinstance(raw, dict):
        return model_cls.model_validate(raw)
    text = _extract_text(raw)
    fenced = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.DOTALL).strip()
    return model_cls.model_validate_json(fenced)


def _json_content(payload: dict) -> types.Content:
    """Wraps a JSON payload in Content so RemoteA2aAgent forwards it over A2A."""
    return types.Content(role="user", parts=[types.Part(text=json.dumps(payload))])


def _resolve_agent_output(ctx: Context, node_input: Any, author: str) -> Any:
    """Returns node_input, or falls back to the remote agent's latest session event."""
    if node_input is not None:
        return node_input
    for event in reversed(ctx.session.events):
        if event.author != author:
            continue
        if event.error_message:
            raise RuntimeError(f"Remote agent '{author}' failed: {event.error_message}")
        if event.content and event.content.parts:
            text = _extract_text(event.content)
            if text:
                return text
    raise RuntimeError(f"Remote agent '{author}' returned no output.")


@node(name="prepare_request")
def prepare_request(node_input: Any) -> Event:
    """Converts initial user Content from START into a typed ResearchRequest."""
    topic = _extract_text(node_input)
    payload = ResearchRequest(topic=topic).model_dump()
    return Event(
        content=_json_content(payload),
        output=payload,
        state={"topic": topic, "iteration": 0},
    )


@node(name="capture_findings")
def capture_findings(ctx: Context, node_input: Any) -> Event:
    """Forwards typed findings to Judge while checkpointing the latest copy."""
    raw = _resolve_agent_output(ctx, node_input, "researcher")
    findings = _parse_model(raw, ResearchFindings)
    payload = findings.model_dump()
    return Event(
        content=_json_content(payload),
        output=payload,
        state={"latest_findings": payload},
    )


def _route_judge(
    ctx: Context,
    node_input: Any,
    topic: str,
    iteration: int,
    latest_findings: dict,
) -> Event:
    """Controls the Researcher <-> Judge refinement loop."""
    raw = _resolve_agent_output(ctx, node_input, "judge")
    verdict = _parse_model(raw, JudgeFeedback)
    next_iteration = iteration + 1

    if verdict.status == "pass" or next_iteration >= MAX_ITERATIONS:
        return Event(
            route="pass",
            content=_json_content(latest_findings),
            output=latest_findings,
            state={"iteration": next_iteration},
        )

    retry_payload = ResearchRequest(
        topic=topic,
        revision_feedback=verdict.feedback,
    ).model_dump()
    return Event(
        route="retry",
        content=_json_content(retry_payload),
        output=retry_payload,
        state={"iteration": next_iteration},
    )


feedback_router = FunctionNode(
    func=_route_judge,
    name="feedback_router",
    retry_config=RetryConfig(max_attempts=2),
)


# --- Orchestration Workflow ---

course_workflow = Workflow(
    name="course_creation_workflow",
    description="Distributed A2A graph workflow with a self-correcting research loop.",
    edges=[
        (START, prepare_request, researcher, capture_findings, judge, feedback_router),
        (
            feedback_router,
            {
                "retry": researcher,
                "pass": content_builder,
            },
        ),
    ],
)

root_agent = course_workflow
app = App(name="orchestrator", root_agent=root_agent)
