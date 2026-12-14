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


def _card_url(card_env_key: str, base_env_key: str, default_port: int) -> str:
    """Resolves the A2A agent card URL from starter or codelab env vars."""
    if card_url := os.environ.get(card_env_key):
        return card_url
    base = os.environ.get(base_env_key, f"http://localhost:{default_port}").rstrip("/")
    if base.endswith(".json"):
        return base
    return f"{base}/a2a/agent{AGENT_CARD_WELL_KNOWN_PATH}"


def _build_remote_agent(
    name: str,
    description: str,
    card_env_key: str,
    base_env_key: str,
    default_port: int,
) -> RemoteA2aAgent:
    url = _card_url(card_env_key, base_env_key, default_port)
    kwargs: dict[str, Any] = {
        "name": name,
        "description": description,
        "agent_card": url,
    }
    if not url.startswith(("http://localhost", "http://127.0.0.1")):
        kwargs["httpx_client"] = create_authenticated_client(url)
    return RemoteA2aAgent(**kwargs)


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


# --- Remote A2A Agents ---

researcher = _build_remote_agent(
    name="researcher",
    description="Remote A2A researcher backed by Google Search.",
    card_env_key="RESEARCHER_AGENT_CARD_URL",
    base_env_key="RESEARCHER_AGENT_URL",
    default_port=8001,
)

judge = _build_remote_agent(
    name="judge",
    description="Remote A2A quality gate returning JudgeFeedback.",
    card_env_key="JUDGE_AGENT_CARD_URL",
    base_env_key="JUDGE_AGENT_URL",
    default_port=8002,
)

content_builder = _build_remote_agent(
    name="content_builder",
    description="Remote A2A course module generator.",
    card_env_key="CONTENT_BUILDER_AGENT_CARD_URL",
    base_env_key="CONTENT_BUILDER_AGENT_URL",
    default_port=8003,
)


# --- Adapter & Router Nodes ---


@node(name="prepare_request")
def prepare_request(node_input: Any) -> Event:
    """Converts initial user Content from START into a typed ResearchRequest."""
    topic = _extract_text(node_input)
    req = ResearchRequest(topic=topic)
    return Event(
        output=req.model_dump(),
        state={"topic": topic, "iteration": 0},
    )


@node(name="capture_findings")
def capture_findings(node_input: Any) -> Event:
    """Forwards typed findings to Judge while checkpointing the latest copy."""
    findings = _parse_model(node_input, ResearchFindings)
    payload = findings.model_dump()
    return Event(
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
    verdict = _parse_model(node_input, JudgeFeedback)
    next_iteration = iteration + 1

    if verdict.status == "pass" or next_iteration >= MAX_ITERATIONS:
        return Event(
            route="pass",
            output=latest_findings,
            state={"iteration": next_iteration},
        )

    retry_req = ResearchRequest(
        topic=topic,
        revision_feedback=verdict.feedback,
    )
    return Event(
        route="retry",
        output=retry_req.model_dump(),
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
