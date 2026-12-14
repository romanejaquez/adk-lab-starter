import os
from google.adk.agents import Agent
from schemas import JudgeFeedback, ResearchFindings

MODEL = os.environ.get("MODEL", "gemini-2.5-flash")

judge = Agent(
    name="judge",
    model=MODEL,
    description="Audits research completeness and returns a structured verdict.",
    static_instruction=(
        "You are a strict technical editor. Evaluate the incoming "
        "`ResearchFindings` for completeness, accuracy, and source quality. "
        "Return status='fail' with concrete gaps if anything essential is missing; "
        "otherwise return status='pass'."
    ),
    input_schema=ResearchFindings,
    output_schema=JudgeFeedback,
    disallow_transfer_to_parent=True,
    disallow_transfer_to_peers=True,
)

root_agent = judge
