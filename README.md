# course-creation-agent (Distributed)

A multi-agent system built with Google's Agent Development Kit (ADK) and Agent-to-Agent (A2A) protocol. It features a team of microservice agents that research, judge, and build content, orchestrated to deliver high-quality results.

## Architecture

This project uses a distributed microservices architecture where each agent runs in its own container and communicates via A2A:

*   **Orchestrator Service (`orchestrator`):** The main entry point. It manages the workflow using ADK v2 `Workflow`, and connects to other agents using `RemoteA2aAgent`.
*   **Researcher Service (`researcher`):** A standalone agent that gathers information using Google Search.
*   **Judge Service (`judge`):** A standalone agent that evaluates research quality.
*   **Content Builder Service (`content_builder`):** A standalone agent that compiles the final course.
*   **Agent App (`app`):** A web application that queries the Orchestrator agent, displays progress and results.

## Project Structure

```
course-creation-agent/
├── agents/
    ├── orchestrator/        # Main Orchestrator agent, ADK API Service
    ├── researcher/          # Researcher agent, A2A microservice
    ├── judge/               # Judge agent, A2A microservice
    └── content_builder/     # Content Builder agent, A2A microservice
├── app/                     # Web App service application
    └── frontend/            # Frontend application
├── shared/                  # Files used by all agents
└── ...
```

### Shared files

There are some files in `shared` directory that are shared across all agents and the web app.
To avoid duplication, these files are linked into respective subdirectories as [**symlinks**](https://en.wikipedia.org/wiki/Symbolic_link).

* `a2a_utils.py` - contains code for rewriting agent URLs in A2A AgentCard when deployed in Cloud Run.
* `adk_app.py` - ADK API Service implementation with additional A2A functionality.
* `authenticated_httpx.py` - [httpx](https://www.python-httpx.org/) client extension for [service-to-service requests](https://docs.cloud.google.com/run/docs/authenticating/service-to-service).
* `schemas.py` - shared Pydantic contracts (`ResearchRequest`, `ResearchFindings`, `JudgeFeedback`) used for typed ADK 2.0 `Workflow` edges and agent `input_schema`/`output_schema`.

## Requirements

*   **Python 3.11–3.13** (`requires-python = ">=3.11,<3.14"`).
*   **uv**: Python package manager (required for local development; manages `google-adk>=2.16.1` and dependencies).
*   **Google Cloud SDK**: For GCP services and authentication.

## Quick Start

1.  **Install Dependencies:**
    ```bash
    uv sync
    ```

2.  **Set up credentials & environment:**
    Ensure you have Google Cloud credentials available. You might need to run:
    ```bash
    gcloud auth application-default login
    ```
    Optionally create a `.env` file (automatically loaded by `./run_local.sh` and `./deploy.sh`):
    ```bash
    GOOGLE_CLOUD_PROJECT="<your-project-id>"
    GOOGLE_CLOUD_LOCATION="global"
    GOOGLE_GENAI_USE_VERTEXAI="true"
    MODEL="gemini-2.5-flash"
    ```

3.  **Run Locally:**
    ```bash
    ./run_local.sh
    ```
    This will start all 4 agents (`8001`–`8004`) and the web app (`8000`) in background processes.

4.  **Access the App:**
    Open **http://localhost:8000** in your browser.
    *(Tip: You can also test individual agents with `uv run adk run agents/researcher` or inspect graph traces with `uv run adk web agents --port 8005`.)*

## Deployment

Run the included deployment script to deploy all four agent services and the web app to Google Cloud Run:

```bash
./deploy.sh
```

Or deploy each service individually and configure the Orchestrator with the URLs of the other services:

1.  **Deploy Researcher, Judge, and Content Builder:**
    Deploy each of these folders as a separate Cloud Run service. Note down their URLs (e.g., `https://researcher-xyz.a.run.app`).

2.  **Deploy Orchestrator:**
    Deploy the `agents/orchestrator/` folder to Cloud Run and set the following environment variables:
    *   `RESEARCHER_AGENT_CARD_URL`: `https://<researcher-url>/a2a/agent/.well-known/agent-card.json`
    *   `JUDGE_AGENT_CARD_URL`: `https://<judge-url>/a2a/agent/.well-known/agent-card.json`
    *   `CONTENT_BUILDER_AGENT_CARD_URL`: `https://<content-builder-url>/a2a/agent/.well-known/agent-card.json`

3.  **Deploy Agent App:**
    Deploy the `app/` folder to Cloud Run and set:
    *   `AGENT_SERVER_URL`: `https://<orchestrator-url>`

4.  **Access:**
    Open the App's URL in your browser.
