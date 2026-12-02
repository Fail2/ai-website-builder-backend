from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.wireframe import SLUG, WireframeOutput


HexColor = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
StyleGuidance = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]


class DesignTokens(BaseModel):
    model_config = ConfigDict(extra="forbid")

    primary_color: HexColor
    secondary_color: HexColor
    accent_color: HexColor
    background_color: HexColor
    text_color: HexColor
    heading_font: StyleGuidance
    body_font: StyleGuidance
    spacing_unit_px: int = Field(gt=0)
    border_radius_px: int = Field(ge=0)


class SharedComponentDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    wordmark: StyleGuidance
    navigation: StyleGuidance
    buttons: StyleGuidance


class SectionDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    section_id: str = Field(pattern=SLUG)
    visual_treatment: StyleGuidance
    mobile_treatment: StyleGuidance


class PageDesign(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page_slug: str = Field(pattern=SLUG)
    sections: list[SectionDesign] = Field(min_length=1)


class DesignOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tokens: DesignTokens
    components: SharedComponentDesign
    pages: list[PageDesign] = Field(min_length=1)

    def validate_wireframe(self, wireframe: WireframeOutput) -> None:
        expected = {
            page.page_slug: sorted(section.section_id for section in page.sections)
            for page in wireframe.pages
        }
        expected_pages = sorted(expected)
        actual_pages = sorted(page.page_slug for page in self.pages)
        if actual_pages != expected_pages:
            raise ValueError(
                "Design must include each approved page exactly once. "
                f"Expected {expected_pages}; received {actual_pages}."
            )

        for page in self.pages:
            expected_sections = expected[page.page_slug]
            actual_sections = sorted(section.section_id for section in page.sections)
            if actual_sections != expected_sections:
                raise ValueError(
                    f"Design for '{page.page_slug}' must include each approved section exactly once. "
                    f"Expected {expected_sections}; received {actual_sections}."
                )
