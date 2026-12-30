import re
from datetime import date, datetime
from typing import Annotated

from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, HttpUrl, field_validator
from pydantic_core import PydanticCustomError

from babylanguage.models import ExtractionStatus, SourceType, WordStatus
from babylanguage.services.vocabulary import WordAction
from babylanguage.training import ExerciseKind, Level
from babylanguage.variants import LEARN_PARTS


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    timezone: str = "Europe/Paris"

    @field_validator("password")
    @classmethod
    def _strong_enough(cls, password: str) -> str:
        """Same rules as the form (`templates/auth.html`, `static/js/auth.js`)."""
        if not re.search(r"[0-9]", password) or all(c.isalnum() or c.isspace() for c in password):
            raise PydanticCustomError(
                "weak_password", "Le mot de passe doit contenir 1 chiffre et 1 caractère spécial"
            )
        return password


class LoginIn(BaseModel):
    email: EmailStr
    password: str


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class AccountOut(ORM):
    id: int
    email: str
    display_name: str
    timezone: str


class LanguageOut(ORM):
    code: str
    name: str
    ideographic: bool


class ProfileIn(BaseModel):
    source_lang: str
    target_lang: str
    daily_known: int = Field(20, ge=0, le=1000)
    daily_learning: int = Field(10, ge=0, le=1000)


class ProfileUpdate(BaseModel):
    daily_known: int | None = Field(None, ge=0, le=1000)
    daily_learning: int | None = Field(None, ge=0, le=1000)
    train_vocabulary: bool | None = None
    train_reading: bool | None = None
    train_listening: bool | None = None
    train_speaking: bool | None = None
    train_writing: bool | None = None


class ProfileOut(ORM):
    id: int
    source_lang: str
    target_lang: str
    daily_known: int
    daily_learning: int
    train_vocabulary: bool
    train_reading: bool
    train_listening: bool
    train_speaking: bool
    train_writing: bool


class WordOut(ORM):
    lemma_id: int
    text: str
    reading: str | None
    translation: str | None
    status: WordStatus
    hidden: bool
    encounters: int
    rank: int | None = None  # frequency rank in the language
    in_source: int | None = None


class WordActionIn(BaseModel):
    action: WordAction


# Optional title; empty or blank = default title (first words of the text).
Title = Annotated[str | None, Field(max_length=255)]


class TextExtractionIn(BaseModel):
    text: str = Field(min_length=1, max_length=500_000)
    title: Title = None


class YoutubeExtractionIn(BaseModel):
    url: HttpUrl
    title: Title = None


class ExtractionsDeleteIn(BaseModel):
    ids: list[int] = Field(min_length=1, max_length=1000)


class ExtractionsDeleteOut(BaseModel):
    deleted: int


class ExtractionTitleIn(BaseModel):
    title: Title = None


class ExtractionOut(ORM):
    id: int
    source_type: SourceType
    # Read from an `Extraction` (display_title / title) or from an already dumped dict
    # (title / custom_title, e.g. `extraction_detail`, validated again by FastAPI).
    title: str = Field(validation_alias=AliasChoices("display_title", "title"))  # displayed
    custom_title: str | None = Field(
        validation_alias=AliasChoices("custom_title", "title")
    )  # set by the user
    status: ExtractionStatus
    error: str | None
    word_count: int
    created_at: datetime
    file_name: str | None = None
    file_size: int | None = None


class ExtractionDetailOut(ExtractionOut):
    words: list[WordOut]
    # Annotated text: [text, lemma_id | None]; each word's state is in `words`.
    segments: list[tuple[str, int | None]] | None = None
    # Japanese: for each segment, its pieces as [text, hiragana reading of its kanji | None].
    rubies: list[list[tuple[str, str | None]]] | None = None


class SampleOut(ORM):
    """Text offered to a learner (see `services/samples.py`)."""

    key: str
    title: str
    text: str
    words: int


class SamplesOut(BaseModel):
    level: str
    items: list[SampleOut]  # neither extracted nor deleted yet


class LibraryOut(ORM):
    """Page of the extractions of a profile."""

    items: list[ExtractionOut]  # latest first
    page: int  # from 1; the closest one when the page asked for does not exist
    pages: int


class CoverageOut(ORM):
    """States of the most frequent words (counts; `total` <= 1000)."""

    total: int
    seen: int
    to_learn: int
    learning: int
    known: int


class StudyCardOut(BaseModel):
    item_id: int
    word: WordOut
    kind: str


class StudyOut(BaseModel):
    day: date
    done: int
    total: int
    card: StudyCardOut | None


class AnswerIn(BaseModel):
    rating: str = Field(pattern="^(again|hard|good|easy)$")


class AgendaDayOut(BaseModel):
    day: date
    due: int


class AccountSummaryOut(BaseModel):
    profiles: int
    known: int
    learning: int
    encountered: int


class CalendarDayOut(ORM):
    day: date
    due: int  # reviews planned; 0 in the past
    streak: int  # days in a row with at least one part finished; 0 = none that day
    complete: bool  # every part of the training was finished


class CalendarOut(BaseModel):
    today: date
    days: list[CalendarDayOut]  # whole weeks, from a Monday
    back: int  # pages before the one of today; the closest one when it does not exist
    has_previous: bool
    streak: int  # going on


class ProgressOut(ORM):
    done: int
    total: int


class StepOut(ORM):
    """Part of today's training."""

    key: str  # "vocabulary" or an exercise kind
    done: int
    total: int
    overall: ProgressOut | None = None  # over the whole program


class PlanningOut(BaseModel):
    today: StudyOut
    training: list[StepOut]  # empty until the texts of the program are chosen
    counts: dict[WordStatus, int]
    agenda: list[AgendaDayOut]
    summary: AccountSummaryOut  # account-wide figures (home screen of the mobile app)


class ProgramOut(BaseModel):
    level: Level
    level_name: str
    day: int  # 1 = first day; goes past `duration` once the program is over
    duration: int


class LevelOut(BaseModel):
    level: Level
    name: str
    texts: int  # to choose
    per_day: dict[ExerciseKind, int]
    reading_words: int  # length of a section to read


class ProgramTextOut(ORM):
    id: int
    title: str
    sentences: int  # usable for the exercises


class ProgramTextsOut(BaseModel):
    """Page of the texts a program can use."""

    items: list[ProgramTextOut]  # latest first
    page: int
    pages: int


class TrainingOut(BaseModel):
    program: ProgramOut | None
    steps: list[StepOut]
    # A program must be started before any training: `levels` and `texts` to choose from.
    choosing: bool
    levels: list[LevelOut] = []
    texts: list[ProgramTextOut] = []  # all of them; see also `GET …/program/texts`
    usable: int = 0  # number of texts to choose from
    learn_parts: str = LEARN_PARTS[0]  # way of showing `steps` (A/B test, `variants.py`)


class ProgramIn(BaseModel):
    level: Level
    extraction_ids: list[int] = Field(max_length=100)


class ExerciseOut(BaseModel):
    item_id: int
    kind: ExerciseKind
    number: int  # to send back with the answer
    done_today: int
    quota: int
    attempts_left: int
    listens_left: int
    extraction_id: int | None = None  # reading
    title: str | None = None  # reading
    # Reading: section of the text to read, same shape as the segments of the extraction.
    segments: list[tuple[str, int | None]] | None = None
    rubies: list[list[tuple[str, str | None]]] | None = None  # see `ExtractionDetailOut`
    sentence: str | None = None  # listening (to be spoken) and speaking
    # Writing: places of the sentence, null = to fill with one of `words`, otherwise a hint.
    places: list[str | None] = []
    words: list[str] = []
    opening: str = ""  # punctuation around the sentence
    closing: str = ""
    # Writing, for the apps that only know the former exercise (see `get_exercise`).
    parts: list[str] = []
    hints: list[str | None] = []


class PassIn(BaseModel):
    number: int = Field(ge=1)  # pass over the item: 1 = first time


class CheckIn(PassIn):
    # Every word in the chosen order, hints included (writing); the whole sentence (dictation).
    answers: list[Annotated[str, Field(max_length=1000)]] = Field(min_length=1)


class ListenOut(BaseModel):
    listens_left: int


class CorrectionOut(BaseModel):
    correct: bool
    attempts_left: int  # 0: pass over and recorded, `pieces` gives the solution
    # Expected text in pieces: [text, found in the answer | None for punctuation]. While
    # attempts are left, missed words are blanked (dictation) or nothing is given (writing).
    pieces: list[tuple[str, bool | None]]
    placed: list[bool] = []  # writing: whether each word of the answer is at its place


class SpeechOut(CorrectionOut):
    transcript: str
