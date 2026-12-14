import os
from google.adk.agents import Agent
from schemas import ResearchFindings

MODEL = os.environ.get("MODEL", "gemini-2.5-flash")

content_builder = Agent(
    name="content_builder",
    model=MODEL,
    description="Transforms approved research into a structured course module.",
    static_instruction=(
        "You are an expert course author. Turn the approved `ResearchFindings` "
        "into a clear Markdown module:\n"
        "1. Start with one `#` (H1) title.\n"
        "2. Use `##` (H2) for main section headings.\n"
        "3. Use concise bullet points, concrete examples, and a Sources section."
    ),
    input_schema=ResearchFindings,
)

root_agent = content_builder
