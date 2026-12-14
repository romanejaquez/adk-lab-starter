import os
from google.adk.agents import Agent
from google.adk.tools import google_search
from schemas import ResearchRequest

MODEL = os.environ.get("MODEL", "gemini-2.5-flash")

# Note: Vertex AI does not allow combining `tools=[google_search]` with
# `output_schema` (controlled generation) on Gemini 2.5 Flash. Instead, we
# instruct the researcher to return JSON matching ResearchFindings, which the
# orchestrator's `capture_findings` node validates against the Pydantic schema.
researcher = Agent(
    name="researcher",
    model=MODEL,
    description="Gathers grounded topic research using Google Search.",
    static_instruction=(
        "You are an expert technical researcher. Use `google_search` to gather "
        "accurate, current facts, core concepts, and authoritative sources. "
        "If `revision_feedback` is present, target those exact gaps.\n\n"
        "Respond ONLY with a valid JSON object matching this exact structure:\n"
        '{\n'
        '  "topic": "string",\n'
        '  "summary": "string",\n'
        '  "key_concepts": ["string"],\n'
        '  "sources": ["string"]\n'
        "}"
    ),
    input_schema=ResearchRequest,
    tools=[google_search],
)

root_agent = researcher
