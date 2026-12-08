from pydantic import BaseModel


class Source(BaseModel):
    document_name: str | None = None
    section: str | None = None
    page_number: int | None = None
    version: str | None = None
