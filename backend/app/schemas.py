from datetime import datetime
from enum import IntEnum
from typing import Annotated, Literal
from unicodedata import category
from uuid import UUID

from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    field_validator,
)


class StrictInput(BaseModel):
    model_config = ConfigDict(extra="forbid")


def control_free(text: str) -> str:
    if any(category(character) == "Cc" for character in text):
        raise ValueError("Control characters are not allowed")
    return text


Name = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=3, max_length=100),
    AfterValidator(control_free),
]


class Credentials(StrictInput):
    email: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=254),
        AfterValidator(control_free),
    ]
    password: Annotated[str, StringConstraints(min_length=1, max_length=512)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class Registration(StrictInput):
    email: Annotated[EmailStr, Field(max_length=254)]
    fullname: Name
    password: Annotated[str, StringConstraints(min_length=12, max_length=128)]

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        return value.lower()


class ProfileUpdate(StrictInput):
    fullname: Name


class UserView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    email: str
    fullname: str


class Status(IntEnum):
    INITIAL = 1
    NOT_LEARNED = 2
    REVIEW = 3
    LEARNED = 4


class MagnetView(BaseModel):
    id: int
    status_id: Status
    exposures: int
    selected: bool


class WordView(BaseModel):
    id: int
    word_en: str | None
    word_fa: str | None
    pron: str | None
    dsc_en: str | None
    exam_en: str | None
    exam_fa: str | None
    book_id: int | None
    unit_id: int | None
    magnet: MagnetView | None


class BookView(BaseModel):
    id: int
    word_count: int
    unit_count: int
    selected_words: int


class UnitView(BaseModel):
    book_id: int
    unit_id: int
    word_count: int
    selected_count: int
    learned_count: int
    selected: bool


class HistoryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    status_id: Status
    timestamp: datetime | None


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    size: int


class PageQuery(BaseModel):
    page: int = Field(default=1, ge=1, le=10000)
    size: int = Field(default=24, ge=1, le=100)

    @property
    def offset(self) -> int:
        return (self.page - 1) * self.size


class WordQuery(PageQuery):
    q: Annotated[
        str, StringConstraints(strip_whitespace=True, max_length=80), AfterValidator(control_free)
    ] = ""
    book_id: int | None = Field(default=None, ge=1, le=2**31 - 1)
    unit_id: int | None = Field(default=None, ge=1, le=2**31 - 1)
    sort: Literal["word", "id"] = "word"


class MagnetQuery(WordQuery):
    status_id: Status | None = None
    selected: bool = True


class StatusChange(StrictInput):
    status_id: Literal[2, 3, 4]


class Exposure(StrictInput):
    event_id: UUID


class StartStudy(StrictInput):
    limit: int = Field(default=50, ge=1, le=500)


class StudyView(BaseModel):
    id: UUID
    total: int


class RecentView(BaseModel):
    word: WordView
    history: HistoryView


class StatusTotals(BaseModel):
    initial: int = 0
    not_learned: int = 0
    review: int = 0
    learned: int = 0


class ProgressView(BaseModel):
    total: int
    statuses: StatusTotals
    units: list[UnitView]
    recent: list[RecentView]
    history_count: int


class DictionaryView(BaseModel):
    synonyms: list[str]
    available: bool


class HealthView(BaseModel):
    status: Literal["ok"] = "ok"
