from pydantic import BaseModel, ConfigDict, Field

from app.schemas.wireframe import SLUG, WireframeOutput


class SectionContent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    section_id: str = Field(pattern=SLUG)
    heading: str = Field(min_length=1, max_length=120)
    body: list[str] = Field(min_length=1, max_length=8)


class PageContent(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    page_slug: str = Field(pattern=SLUG)
    seo_title: str = Field(min_length=1, max_length=120)
    meta_description: str = Field(min_length=1, max_length=320)
    sections: list[SectionContent] = Field(min_length=1, max_length=4)


class ContentOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pages: list[PageContent] = Field(min_length=1, max_length=5)

    def validate_scope(self, expected: dict[str, list[str]]) -> None:
        if sorted(page.page_slug for page in self.pages) != sorted(expected):
            raise ValueError("Content must include each requested page exactly once.")
        for page in self.pages:
            actual_ids = sorted(section.section_id for section in page.sections)
            if actual_ids != sorted(expected[page.page_slug]):
                raise ValueError(
                    f"Content for '{page.page_slug}' must include each requested "
                    "section exactly once."
                )

    def edit_scope(self, wireframe: WireframeOutput) -> dict[str, list[str]]:
        selected = {
            page.page_slug: {section.section_id for section in page.sections}
            for page in self.pages
        }
        expected = {
            page.page_slug: [
                section.section_id
                for section in page.sections
                if section.section_id in selected[page.page_slug]
            ]
            for page in wireframe.pages
            if page.page_slug in selected
        }
        self.validate_scope(expected)
        return expected
