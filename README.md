# AI Website Builder Backend

A FastAPI backend that turns a business brief into an approved website plan, page copy, and a design specification. The current LangGraph workflow ends at `content_design_ready`, when both outputs are available for static site generation.

## Implemented features

1. **Project setup and location confirmation.** Create a project with a brand name, business niche, and website brief. The workflow extracts an explicit operating location from the brief or asks for clarification.
2. **Planning and research.** The Manager Agent produces a structured execution plan. LangGraph runs niche, audience, competitor, and SEO research in parallel and validates the reports before brand guideline generation.
3. **Brand and wireframe review.** The workflow pauses for approval of the brand guidelines and then for approval of the wireframe. Users can request revisions at either checkpoint. The wireframe defines pages, sections, navigation, and calls to action.
4. **Parallel content and design generation.** After wireframe approval, Content generates section copy and page SEO metadata, while Design generates shared tokens, component guidance, and responsive section treatments. Both outputs are validated against the approved page and section IDs.
5. **Persistence and progress updates.** PostgreSQL stores projects and LangGraph checkpoints. FastAPI exposes project status and streams workflow updates, review prompts, completion, and errors through Server-Sent Events (SSE).

## Repository structure

| Path | Responsibility |
| --- | --- |
| `app/main.py` | FastAPI entry point and PostgreSQL checkpointer setup |
| `app/api/routes/` | Project, workflow, and review endpoints |
| `app/agents/` and `app/tools/` | Agent prompts, model calls, and research tools |
| `app/graph/` | Workflow state, nodes, routing, and orchestration |
| `app/schemas/` | Pydantic request and agent output models |
| `app/services/` | Workflow execution, project status updates, and event delivery |
| `app/core/`, `app/database/`, and `app/models/` | Configuration, model clients, and database access |
| `migrations/` and `docker/postgres/` | Application schema migrations and PostgreSQL initialization |
| `tests/` | Schema, agent, workflow, and API tests |

## Local development

The backend requires Python 3.12 or later, uv, and PostgreSQL. The included Docker Compose configuration starts PostgreSQL with pgvector.

1. Install dependencies with `uv sync`. Copy [`.env.example`](.env.example) to `.env`.

   ```bash
   cp .env.example .env
   ```

2. Set `DATABASE_URL` in `.env`. If you use the Compose database, set `POSTGRES_PASSWORD` and use matching credentials in `DATABASE_URL`. Fill in the API keys for the providers configured in `.env.example`.

   | Environment variable | Key provider | Used for |
   | --- | --- | --- |
   | `MANAGER_MODEL_API_KEY` | Google AI Studio (Gemini API) | Manager planning with Gemini 3.5 Flash-Lite |
   | `STRUCTURER_MODEL_API_KEY` | OpenRouter | Nemotron for location extraction and research output structuring |
   | `BRAND_MODEL_API_KEY` | OpenRouter | Nemotron for brand guidelines |
   | `CONTENT_DESIGN_MODEL_API_KEY` | OpenRouter | Dedicated key shared by Content and Design for Nemotron |
   | `WIREFRAME_MODEL_API_KEY` | OpenRouter | Nemotron for wireframe generation |
   | `NICHE_MODEL_API_KEY` | Google AI Studio (Gemini API) | Niche research |
   | `AUDIENCE_MODEL_API_KEY` | Google AI Studio (Gemini API) | Audience research |
   | `COMPETITOR_MODEL_API_KEY` | Google AI Studio (Gemini API) | Competitor research |
   | `SEO_MODEL_API_KEY` | Google AI Studio (Gemini API) | SEO research |
   | `TAVILY_API_KEY` | Tavily | Web search |
   | `FIRECRAWL_API_KEY` | Firecrawl | Web page scraping |

   If you change a model's provider in `.env`, use an API key from that provider. Keep your actual keys in your local `.env`.

3. Start the included PostgreSQL service in the background.

   ```bash
   docker compose up -d db
   ```

   The backend launch command below assumes the application schema is already initialized.

> **Migration issue.** Revision `1e6796ae376c` drops LangGraph checkpoint tables during upgrade. It can fail on a clean database and delete workflow state on an existing one. Review this revision before applying it to any database. FastAPI initializes the LangGraph checkpoint tables on startup.

Start the API and open the Swagger UI at `http://127.0.0.1:8000/docs`.

```bash
uv run uvicorn app.main:app --reload
```

Run the focused Content, Design, and parallel workflow tests. These tests mock model calls.

```bash
uv run pytest tests/test_content.py tests/test_design.py tests/test_parallel_generation.py -q
```

## API

| Method | Endpoint | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Report API health. |
| `POST` | `/api/projects` | Create a project with `brand_name`, `prompt`, and `niche`. Returns `201`. |
| `GET` | `/api/projects/{project_id}` | Read project details and saved status. |
| `POST` | `/api/projects/{project_id}/generate` | Start the workflow for a newly created project. Returns `202`. |
| `GET` | `/api/projects/{project_id}/events` | Stream progress, review prompts, and outputs over SSE. |
| `POST` | `/api/projects/{project_id}/location` | Resume after location clarification with `{"location": "Dhaka, Bangladesh"}`. Returns `202`. |
| `POST` | `/api/projects/{project_id}/brand-guideline-review` | Approve or request revisions to the brand guidelines. Returns `202`. |
| `POST` | `/api/projects/{project_id}/wireframe-review` | Approve or request revisions to the wireframe. Returns `202`. |

Both review endpoints accept `{"action": "approve"}` or `{"action": "request_changes", "feedback": "Make the requested changes."}`. Revision requests require nonblank feedback. Resume requests return `409` if the workflow is at a different checkpoint.

### Running a workflow

1. Create a project, open its SSE stream, and start generation. For a terminal stream, replace `PROJECT_ID` in the command below with the ID from the create response.

   ```bash
   curl -N http://127.0.0.1:8000/api/projects/PROJECT_ID/events
   ```

2. On an `interrupt` event, check `data.type` and call the matching endpoint. The workflow uses `location_clarification`, `brand_guideline_review`, and `wireframe_review`.
3. After wireframe approval, look for `node_update` events from `content` and `design`. They contain the generated data. The stream closes on a `completed` event with status `content_design_ready` or on an `error` event. Use the project endpoint to check the persisted status.

The SSE queue is held in memory by the API process. Use one active stream per project when testing locally.

## Future implementation

- **Static website generation.** Convert the approved wireframe, content, and design into HTML, CSS, and JavaScript.
- **Website revisions and preview.** Store generated files by project and revision, serve them over HTTP, and render the active revision in a sandboxed in-app preview.
- **Conversational editing.** Route feedback to the appropriate workers, apply targeted changes, and refresh the preview with the new revision.
- **Frontend integration.** Connect project setup, approvals, and progress events to the chat interface and website preview.
- **Long-term memory.** Use pgvector for project-scoped semantic retrieval and keep stored knowledge aligned with approved changes.
- **Workflow reliability.** Make database setup safe for checkpoint data and add recovery for interrupted or failed background runs.
