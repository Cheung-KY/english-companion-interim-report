from pydantic import BaseModel, Field


class ChunkerCfg(BaseModel):
    strategy: str = "sentence"
    max_chars: int = Field(240, ge=40, le=4000)
    overlap_sentences: int = Field(1, ge=0, le=5)
    overlap_chars: int = Field(50, ge=0, le=1000)


class DocumentIn(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    text: str = Field(..., min_length=1, max_length=200_000)
    grade_level: str = "P3"
    content_type: str = "reading"
    topic: str | None = None
    licence: str = "user-supplied"


class DocumentPatch(BaseModel):
    approved: bool


class DocumentEdit(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    text: str = Field(..., min_length=1, max_length=200_000)
    grade_level: str
    content_type: str
    topic: str | None = None


class PreviewIn(BaseModel):
    doc_id: str | None = None
    text: str | None = Field(None, max_length=200_000)
    chunker: ChunkerCfg = ChunkerCfg()


class BuildIn(BaseModel):
    chunker: ChunkerCfg | None = None
    doc_ids: list[str] | None = None


class SearchIn(BaseModel):
    query: str = Field(..., max_length=1000)  # length policy is enforced by the safety layer
    k: int = Field(5, ge=1, le=20)
    grade_level: str | None = None
    build_id: str | None = None


class TaskCheckIn(BaseModel):
    unit_id: str
    response: str | list[str] = ""  # length is limited in Companion.check_task
