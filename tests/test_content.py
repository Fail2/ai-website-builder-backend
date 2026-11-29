from unittest.mock import Mock

import pytest

from app.agents import content
from app.graph.routers.wireframe import route_wireframe_review
from app.schemas.content import ContentOutput, PageContent, SectionContent
from app.schemas.wireframe import NavigationItem, WireframeOutput
from test_wireframe_schema import make_page


@pytest.fixture
def wireframe():
    return WireframeOutput(
        website_goal="Generate qualified enquiries for the business.",
        navigation=[NavigationItem(label="Home", page_slug="home")],
        pages=[make_page(slug) for slug in ("home", "about", "contact")],
        global_functional_requirements=["Responsive navigation"],
    )


@pytest.fixture
def model(monkeypatch):
    model = Mock()
    monkeypatch.setattr(content, "get_structurer_model", lambda: model)
    return model.with_structured_output.return_value


def make_copy(page_slugs, section_ids):
    return ContentOutput(
        pages=[
            PageContent(
                page_slug=slug,
                sections=[
                    SectionContent(section_id=section_id, heading="Welcome", body=["Get in touch."])
                    for section_id in section_ids
                ],
            )
            for slug in page_slugs
        ]
    )


def generate(wireframe, **kwargs):
    return content.execute_content(
        business_context={
            "brand_name": "Green Leaf",
            "niche": "Café",
            "confirmed_location": "Dhaka",
            "user_prompt": "We serve coffee.",
        },
        approved_wireframe=wireframe,
        brand_voice={
            "brand_positioning": "Neighborhood café",
            "tone_of_voice": "Warm",
            "brand_messaging": "Your neighborhood coffee spot",
        },
        **kwargs,
    )


def test_initial_content_matches_wireframe(wireframe, model):
    expected = make_copy(("home", "about", "contact"), ("hero", "services", "contact"))
    model.invoke.return_value = expected
    assert generate(wireframe) == expected


def test_initial_content_accepts_shuffled_pages_and_sections(wireframe, model):
    expected = make_copy(("contact", "home", "about"), ("contact", "hero", "services"))
    model.invoke.return_value = expected
    assert generate(wireframe) == expected


@pytest.mark.parametrize(
    ("pages", "sections"),
    [
        (("home", "about"), ("hero", "services", "contact")),
        (("home", "about", "about"), ("hero", "services", "contact")),
        (("home", "about", "unknown"), ("hero", "services", "contact")),
        (("home", "about", "contact"), ("hero", "services")),
        (("home", "about", "contact"), ("hero", "hero", "contact")),
        (("home", "about", "contact"), ("hero", "services", "unknown")),
    ],
)
def test_initial_content_rejects_wireframe_mismatch(wireframe, model, pages, sections):
    model.invoke.return_value = make_copy(pages, sections)
    with pytest.raises(ValueError, match="must include each requested (page|section) exactly once"):
        generate(wireframe)


def test_feedback_limits_output_to_supplied_sections(wireframe, model):
    existing = make_copy(("about",), ("hero",))
    model.invoke.return_value = existing
    assert generate(wireframe, feedback="Make the intro warmer.", existing_content=existing) == existing

    model.invoke.return_value = make_copy(("about",), ("hero", "services"))
    with pytest.raises(ValueError, match="must include each requested section exactly once"):
        generate(wireframe, feedback="Make the intro warmer.", existing_content=existing)


def test_model_failure_propagates(wireframe, model):
    model.invoke.side_effect = TimeoutError("Model timed out")
    with pytest.raises(TimeoutError, match="Model timed out"):
        generate(wireframe)


@pytest.mark.parametrize(
    ("status", "destination"),
    [("approved", "content"), ("revision_requested", "wireframe")],
)
def test_wireframe_review_routing(status, destination):
    assert route_wireframe_review({"wireframe_status": status}) == destination
