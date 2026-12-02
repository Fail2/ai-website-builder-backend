from threading import Barrier
from unittest.mock import AsyncMock, Mock, call
from uuid import uuid4

import pytest
import pytest_asyncio
from langgraph.checkpoint.memory import MemorySaver

from app.core.enums import ProjectStatus
from app.graph.builder import compile_website_builder_graph
from app.graph.nodes import content, design, wireframe
from app.schemas.wireframe import NavigationItem, WireframeOutput
from app.services import workflow
from test_wireframe_schema import make_page


@pytest_asyncio.fixture
async def pending_generation(monkeypatch):
    project_id = uuid4()
    config = {"configurable": {"thread_id": str(project_id)}}
    graph = compile_website_builder_graph(MemorySaver())
    approved_wireframe = WireframeOutput(
        website_goal="Generate qualified enquiries for the business.",
        navigation=[NavigationItem(label="Home", page_slug="home")],
        pages=[make_page(slug) for slug in ("home", "about", "contact")],
        global_functional_requirements=["Responsive navigation"],
    )
    brand = {
        "brand_positioning": "Neighborhood café",
        "tone_of_voice": "Warm",
        "brand_messaging": "Your neighborhood coffee spot",
        "color_palette": "Green and cream.",
        "typography": "Playfair Display and Inter.",
        "logo_direction": "Text wordmark.",
        "visual_identity": "Subtle rounding.",
        "ui_ux_direction": "Simple navigation.",
    }
    workers = {"content": Mock(), "design": Mock()}
    workers["content"].return_value.model_dump.return_value = {"copy": "Ready"}
    workers["design"].return_value.model_dump.return_value = {"tokens": "Ready"}
    monkeypatch.setattr(content, "execute_content", workers["content"])
    monkeypatch.setattr(design, "execute_design", workers["design"])
    monkeypatch.setattr(wireframe, "execute_wireframe", Mock(return_value=approved_wireframe))
    statuses = AsyncMock()
    events = AsyncMock()
    monkeypatch.setattr(workflow, "update_project_status", statuses)
    monkeypatch.setattr(workflow.event_hub, "publish", events)

    await graph.aupdate_state(
        config,
        {
            "brand_name": "Green Leaf",
            "niche": "Café",
            "location": "Dhaka",
            "location_confirmed": True,
            "prompt": "We serve coffee.",
            "brand_guideline_status": "approved",
            "wireframe_status": "pending",
            "agent_outputs": {
                "wireframe": approved_wireframe.model_dump(),
                "brand_guideline": brand,
                **{
                    key: {"report": "Research completed."}
                    for key in (
                        "niche_analysis",
                        "audience_research",
                        "competitor_analysis",
                        "seo_analysis",
                    )
                },
            },
        },
        as_node="wireframe",
    )
    await workflow._stream_graph(graph, project_id, None)
    statuses.assert_awaited_once_with(project_id, ProjectStatus.AWAITING_PAGE_CONFIRMATION)
    statuses.reset_mock()
    events.reset_mock()
    return graph, project_id, config, workers, statuses, events


@pytest.mark.asyncio
async def test_approval_runs_agents_in_parallel(pending_generation):
    graph, project_id, config, workers, statuses, events = pending_generation
    barrier = Barrier(2, timeout=5)

    def run_worker(name):
        barrier.wait()
        return workers[name].return_value

    workers["content"].side_effect = lambda **_: run_worker("content")
    workers["design"].side_effect = lambda **_: run_worker("design")
    await workflow.resume_website_workflow(graph, project_id, {"action": "approve"})

    for worker in workers.values():
        worker.assert_called_once()
    snapshot = await graph.aget_state(config)
    assert snapshot.values["agent_outputs"]["content"] == {"copy": "Ready"}
    assert snapshot.values["agent_outputs"]["design"] == {"tokens": "Ready"}
    assert statuses.await_args_list == [
        call(project_id, ProjectStatus.GENERATING),
        call(project_id, ProjectStatus.CONTENT_DESIGN_READY),
    ]
    assert events.await_args == call(
        project_id, {"type": "completed", "status": "content_design_ready"}
    )


@pytest.mark.asyncio
@pytest.mark.parametrize("failing_agent", ["content", "design"])
async def test_worker_failure_sets_failed_status(pending_generation, failing_agent):
    graph, project_id, _, workers, statuses, events = pending_generation
    workers[failing_agent].side_effect = TimeoutError("Generation failed")
    with pytest.raises(TimeoutError, match="Generation failed"):
        await workflow.resume_website_workflow(graph, project_id, {"action": "approve"})

    workers[failing_agent].assert_called_once()
    assert statuses.await_args_list == [
        call(project_id, ProjectStatus.GENERATING),
        call(project_id, ProjectStatus.FAILED),
    ]
    assert events.await_args == call(
        project_id, {"type": "error", "message": "Generation failed"}
    )


@pytest.mark.asyncio
async def test_wireframe_revision_returns_to_review(pending_generation):
    graph, project_id, _, workers, statuses, events = pending_generation
    await workflow.resume_website_workflow(
        graph, project_id, {"action": "request_changes", "feedback": "Revise the layout."}
    )

    for worker in workers.values():
        worker.assert_not_called()
    assert statuses.await_args_list == [
        call(project_id, ProjectStatus.PLANNING_PAGES),
        call(project_id, ProjectStatus.AWAITING_PAGE_CONFIRMATION),
    ]
    assert events.await_args.args[1]["type"] == "interrupt"


