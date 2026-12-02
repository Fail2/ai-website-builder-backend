from app.agents.design import execute_design
from app.graph.state import WebsiteBuilderState
from app.schemas.wireframe import WireframeOutput


def design_node(state: WebsiteBuilderState) -> dict:
    if state.get("wireframe_status") != "approved":
        raise ValueError("Wireframe must be approved before design generation.")
    if state.get("brand_guideline_status") != "approved":
        raise ValueError("Brand guideline must be approved before design generation.")

    location = state.get("location")
    if not location or not location.strip():
        raise ValueError("A confirmed business location is required for design generation.")

    outputs = state.get("agent_outputs", {})
    brand = outputs["brand_guideline"]
    result = execute_design(
        business_context={
            "brand_name": state["brand_name"],
            "niche": state["niche"],
            "confirmed_location": location.strip(),
            "user_prompt": state["prompt"],
        },
        approved_wireframe=WireframeOutput.model_validate(outputs["wireframe"]),
        brand_design={
            "color_palette": brand["color_palette"],
            "typography": brand["typography"],
            "logo_direction": brand["logo_direction"],
            "visual_identity": brand["visual_identity"],
            "ui_ux_direction": brand["ui_ux_direction"],
        },
    )
    return {"agent_outputs": {"design": result.model_dump()}}
