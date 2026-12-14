import os
from google.adk.agents import Agent
from google.adk.tools import google_search
from schemas import ResearchFindings, ResearchRequest

MODEL = os.environ.get("MODEL", "gemini-2.5-flash")

researcher = Agent(
    name="researcher",
    model=MODEL,
    description="Gathers grounded topic research using Google Search.",
    static_instruction=(
        "You are an expert technical researcher. Use `google_search` to gather "
        "accurate, current facts, core concepts, and authoritative sources. "
        "If `revision_feedback` is present, target those exact gaps."
    ),
    input_schema=ResearchRequest,
    output_schema=ResearchFindings,
    tools=[google_search],
)

root_agent = researcher
