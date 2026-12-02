import json
from unittest.mock import Mock

import pytest

from app.agents import design
from app.schemas.design import DesignOutput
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
def design_output(wireframe):
    return DesignOutput.model_validate({
        "tokens": {
            "primary_color": "#18392B",
            "secondary_color": "#456253",
            "accent_color": "#AC7639",
            "background_color": "#FAF8F2",
            "text_color": "#18261F",
            "heading_font": "Playfair Display",
            "body_font": "Inter",
            "spacing_unit_px": 8,
            "border_radius_px": 4,
        },
        "components": {
            "wordmark": "Set the café name in the heading font.",
            "navigation": "Use underlines to indicate the active link.",
            "buttons": "Use the primary color with a visible focus outline.",
        },
        "pages": [
            {
                "page_slug": page.page_slug,
                "sections": [
                    {
                        "section_id": section.section_id,
                        "visual_treatment": "Give the heading strong visual hierarchy.",
                        "mobile_treatment": "Stack content vertically.",
                    }
                    for section in reversed(page.sections)
                ],
            }
            for page in reversed(wireframe.pages)
        ],
    })


@pytest.fixture
def model(monkeypatch, design_output):
    model = Mock()
    monkeypatch.setattr(design, "get_content_design_model", lambda: model)
    structured_model = model.with_structured_output.return_value
    structured_model.invoke.return_value = design_output
    return structured_model


def generate(wireframe, **kwargs):
    return design.execute_design(
        business_context={
            "brand_name": "Green Leaf",
            "niche": "Café",
            "confirmed_location": "Dhaka",
            "user_prompt": "We serve coffee.",
        },
        approved_wireframe=wireframe,
        brand_design={
            "color_palette": "Use green and cream.",
            "typography": "Playfair Display and Inter.",
            "logo_direction": "Use a text wordmark.",
            "visual_identity": "Use restrained spacing and subtle rounding.",
            "ui_ux_direction": "Keep the navigation simple.",
        },
        **kwargs,
    )


def test_initial_design_accepts_wireframe_ids_in_any_order(wireframe, model, design_output):
    assert generate(wireframe) == design_output
    context = json.loads(model.invoke.call_args.args[0][1][1])
    assert context["requested_sections"] == {
        "home": ["hero", "services", "contact"],
        "about": ["hero", "services", "contact"],
        "contact": ["hero", "services", "contact"],
    }


@pytest.mark.parametrize(
    ("replacement", "received"),
    [
        (None, ["about", "home"]),
        ("about", ["about", "about", "home"]),
        ("unknown", ["about", "home", "unknown"]),
    ],
)
def test_design_reports_page_slug_mismatch(
    wireframe, model, design_output, replacement, received
):
    if replacement is None:
        design_output.pages.pop(0)
    else:
        design_output.pages[0].page_slug = replacement
    with pytest.raises(ValueError, match="each approved page exactly once") as exc:
        generate(wireframe)
    assert f"Expected ['about', 'contact', 'home']; received {received}." in str(exc.value)


def test_design_reports_section_id_mismatch(wireframe, model, design_output):
    page = design_output.pages[0]
    page.sections[0].section_id = "unknown"
    with pytest.raises(ValueError, match="each approved section exactly once") as exc:
        generate(wireframe)
    message = str(exc.value)
    assert "Design for 'contact'" in message
    assert (
        "Expected ['contact', 'hero', 'services']; "
        "received ['hero', 'services', 'unknown']."
    ) in message


def test_feedback_uses_existing_design_as_baseline(wireframe, model, design_output):
    revised = design_output.model_copy(deep=True)
    home = next(page for page in revised.pages if page.page_slug == "home")
    hero = next(section for section in home.sections if section.section_id == "hero")
    hero.visual_treatment = "Give the hero heading more space."
    model.invoke.return_value = revised

    feedback = "Make the homepage hero feel more spacious."
    assert generate(wireframe, feedback=feedback, existing_design=design_output) == revised

    context = json.loads(model.invoke.call_args.args[0][1][1])
    assert context["feedback"] == feedback
    assert context["existing_design"] == design_output.model_dump()


@pytest.mark.parametrize(
    ("feedback", "include_existing"),
    [("Revise the buttons.", False), (None, True), (" ", True)],
)
def test_design_rejects_incomplete_revision_inputs(
    wireframe, model, design_output, feedback, include_existing
):
    with pytest.raises(ValueError, match="requires both non-empty feedback and existing design"):
        generate(
            wireframe,
            feedback=feedback,
            existing_design=design_output if include_existing else None,
        )
    model.invoke.assert_not_called()


def test_design_model_failure_propagates(wireframe, model):
    model.invoke.side_effect = TimeoutError("Model timed out")
    with pytest.raises(TimeoutError, match="Model timed out"):
        generate(wireframe)
