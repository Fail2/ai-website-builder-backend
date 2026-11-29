from app.agents.content import execute_content
from app.graph.state import WebsiteBuilderState
from app.schemas.wireframe import WireframeOutput


def content_node(state: WebsiteBuilderState) -> dict:
    if state.get("wireframe_status") != "approved":
        raise ValueError("Wireframe must be approved before content generation.")
    if state.get("brand_guideline_status") != "approved":
        raise ValueError("Brand guideline must be approved before content generation.")

    location = state.get("location")
    if not location or not location.strip():
        raise ValueError("A confirmed business location is required for content generation.")

    outputs = state.get("agent_outputs", {})
    brand = outputs["brand_guideline"]
    result = execute_content(
        business_context={
            "brand_name": state["brand_name"],
            "niche": state["niche"],
            "confirmed_location": location.strip(),
            "user_prompt": state["prompt"],
        },
        approved_wireframe=WireframeOutput.model_validate(outputs["wireframe"]),
        brand_voice={
            "brand_positioning": brand["brand_positioning"],
            "tone_of_voice": brand["tone_of_voice"],
            "brand_messaging": brand["brand_messaging"],
        },
    )
    return {
        "agent_outputs": {"content": result.model_dump()},
        "current_stage": "content_generated",
    }
