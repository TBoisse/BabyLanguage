from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from babylanguage import srs
from babylanguage.training import MAX_HINTS, ExerciseKind, Level


class Base(DeclarativeBase):
    pass


def _enum(cls: type[StrEnum], name: str) -> Enum:
    return Enum(cls, name=name, values_callable=lambda e: [m.value for m in e])


class WordStatus(StrEnum):
    UNKNOWN = "unknown"  # no colour
    SEEN = "seen"  # red: already encountered, not being learned
    TO_LEARN = "to_learn"  # orange: "à apprendre", chosen by the user, never reviewed yet
    LEARNING = "learning"  # yellow: "en cours", reached only through a first review
    KNOWN = "known"  # green


class SourceType(StrEnum):
    TEXT = "text"
    YOUTUBE = "youtube"
    VIDEO = "video"
    IMAGES = "images"  # photos or screenshots, read in the order chosen by the user


class ExtractionStatus(StrEnum):
    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    FAILED = "failed"


class StudyKind(StrEnum):
    REVIEW = "review"  # word "en cours" due for review (quota n)
    NEW = "new"  # word "à apprendre", first review (quota m)


class Language(Base):
    __tablename__ = "languages"

    code: Mapped[str] = mapped_column(String(8), primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    ideographic: Mapped[bool] = mapped_column(Boolean, default=False)


class Account(Base):
    __tablename__ = "accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(320), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    display_name: Mapped[str] = mapped_column(String(80))
    timezone: Mapped[str] = mapped_column(String(64), default="Europe/Paris")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Profile(Base):
    """A profile = a source language (being learned) + a target language (translations)."""

    __tablename__ = "profiles"
    __table_args__ = (
        UniqueConstraint("account_id", "source_lang", "target_lang"),
        CheckConstraint("source_lang <> target_lang", name="profile_distinct_languages"),
        CheckConstraint("daily_known >= 0 AND daily_learning >= 0", name="profile_daily_positive"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), index=True
    )
    source_lang: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    target_lang: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    daily_known: Mapped[int] = mapped_column(Integer, default=20)  # n: reviews ("en cours")
    daily_learning: Mapped[int] = mapped_column(Integer, default=10)  # m: new words ("à apprendre")
    # Parts of the training program switched on (`train_<ExerciseKind>`, plus vocabulary).
    train_vocabulary: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    train_reading: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    train_listening: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    train_speaking: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    train_writing: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Keys of the texts offered (`services/samples.py`) already extracted or deleted.
    samples_done: Mapped[list[str]] = mapped_column(JSONB, default=list, server_default="[]")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Lemma(Base):
    """Base form of a word in a language. One row per (language, text): the stored part of
    speech is the first one encountered."""

    __tablename__ = "lemmas"
    __table_args__ = (
        UniqueConstraint("language_code", "text"),
        Index("ix_lemmas_language_zipf", "language_code", "zipf"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    language_code: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    text: Mapped[str] = mapped_column(String(128))
    pos: Mapped[str] = mapped_column(String(8))
    reading: Mapped[str | None] = mapped_column(String(128))  # ideographic languages
    zipf: Mapped[float] = mapped_column(Float, default=0.0)  # frequency in the language (sort key)


class Translation(Base):
    __tablename__ = "translations"
    __table_args__ = (UniqueConstraint("lemma_id", "target_lang"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    lemma_id: Mapped[int] = mapped_column(ForeignKey("lemmas.id", ondelete="CASCADE"))
    target_lang: Mapped[str] = mapped_column(ForeignKey("languages.code"))
    text: Mapped[str] = mapped_column(String(255))


class AccountLemma(Base):
    """How many times a word was encountered, at account level (shared across profiles)."""

    __tablename__ = "account_lemmas"

    account_id: Mapped[int] = mapped_column(
        ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True
    )
    lemma_id: Mapped[int] = mapped_column(
        ForeignKey("lemmas.id", ondelete="CASCADE"), primary_key=True
    )
    encounter_count: Mapped[int] = mapped_column(Integer, default=0)


class ProfileWord(Base):
    """State of a word for a profile. No row = unknown."""

    __tablename__ = "profile_words"
    __table_args__ = (
        CheckConstraint("interval_days >= 0", name="profile_word_interval_positive"),
        Index("ix_profile_words_due", "profile_id", "status", "due_on"),
    )

    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    lemma_id: Mapped[int] = mapped_column(
        ForeignKey("lemmas.id", ondelete="CASCADE"), primary_key=True
    )
    status: Mapped[WordStatus] = mapped_column(
        _enum(WordStatus, "word_status"), default=WordStatus.SEEN
    )
    hidden: Mapped[bool] = mapped_column(Boolean, default=False)
    # Spacing of a word "en cours" (`srs.Card`): current interval (0 = not graduated yet), ease
    # in thousandths, learning steps to go through before the next review in days (0 = none).
    interval_days: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    ease: Mapped[int] = mapped_column(
        Integer, default=srs.INITIAL_EASE, server_default=str(srs.INITIAL_EASE)
    )
    steps_left: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    due_on: Mapped[date | None] = mapped_column(Date)  # next review ("en cours")
    last_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class Extraction(Base):
    __tablename__ = "extractions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    source_type: Mapped[SourceType] = mapped_column(_enum(SourceType, "source_type"))
    title: Mapped[str | None] = mapped_column(String(255))  # set by the user, see `display_title`
    source_text: Mapped[str | None] = mapped_column(Text)  # provided text or transcript
    # Annotated text: [[text, lemma_id | None], …] (None = not a vocabulary word).
    segments: Mapped[list | None] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(String(2048))  # YouTube (case 2)
    # Uploaded video or images (name of the first one): files are not kept, only its metadata, which lets us
    # recognise an already processed video without uploading it again.
    file_name: Mapped[str | None] = mapped_column(String(255))
    file_size: Mapped[int | None] = mapped_column(BigInteger)
    file_sha256: Mapped[str | None] = mapped_column(String(64), index=True)
    temp_path: Mapped[str | None] = mapped_column(
        String(512)
    )  # video, or directory of images, waiting to be processed
    status: Mapped[ExtractionStatus] = mapped_column(
        _enum(ExtractionStatus, "extraction_status"), default=ExtractionStatus.PENDING
    )
    error: Mapped[str | None] = mapped_column(Text)
    word_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def display_title(self) -> str:
        """Title chosen by the user, otherwise the first words of the text or transcript,
        otherwise (video not transcribed yet) the file name or the URL."""
        if self.title:
            return self.title
        if self.source_text and (excerpt := text_excerpt(self.source_text)):
            return excerpt
        return self.file_name or self.source_url or ""


DEFAULT_TITLE_WORDS = 10
_DEFAULT_TITLE_CHARS = 80  # languages without spaces (Japanese): a "word" can be a sentence


def text_excerpt(text: str) -> str:
    """First `DEFAULT_TITLE_WORDS` words of a text, "…" when it is longer."""
    words = text.split()
    excerpt = " ".join(words[:DEFAULT_TITLE_WORDS])
    cut = len(words) > DEFAULT_TITLE_WORDS or len(excerpt) > _DEFAULT_TITLE_CHARS
    return excerpt[:_DEFAULT_TITLE_CHARS].rstrip() + ("…" if cut else "")


class ExtractionWord(Base):
    __tablename__ = "extraction_words"

    extraction_id: Mapped[int] = mapped_column(
        ForeignKey("extractions.id", ondelete="CASCADE"), primary_key=True
    )
    lemma_id: Mapped[int] = mapped_column(
        ForeignKey("lemmas.id", ondelete="CASCADE"), primary_key=True
    )
    count: Mapped[int] = mapped_column(Integer)


class StudySession(Base):
    """Today's review stack. Topped up to the profile quotas each time it is opened during
    the day: every word drawn today (done or not) counts towards its quota."""

    __tablename__ = "study_sessions"
    __table_args__ = (UniqueConstraint("profile_id", "day"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class StudyItem(Base):
    __tablename__ = "study_items"
    __table_args__ = (Index("ix_study_items_session_order", "session_id", "done", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("study_sessions.id", ondelete="CASCADE"))
    lemma_id: Mapped[int] = mapped_column(ForeignKey("lemmas.id", ondelete="CASCADE"))
    kind: Mapped[StudyKind] = mapped_column(_enum(StudyKind, "study_kind"))
    position: Mapped[int] = mapped_column(Integer)
    # Already shown today and in a learning step: when to show it again.
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    done: Mapped[bool] = mapped_column(Boolean, default=False)


class ReviewLog(Base):
    __tablename__ = "review_logs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), index=True
    )
    lemma_id: Mapped[int] = mapped_column(ForeignKey("lemmas.id", ondelete="CASCADE"))
    rating: Mapped[srs.Rating] = mapped_column(_enum(srs.Rating, "review_rating"))
    interval_before: Mapped[int] = mapped_column(Integer)
    interval_after: Mapped[int] = mapped_column(Integer)
    reviewed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )


class Program(Base):
    """One-month training program: at most one per profile (stopping it deletes it)."""

    __tablename__ = "programs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), unique=True
    )
    started_on: Mapped[date] = mapped_column(Date)
    level: Mapped[Level] = mapped_column(_enum(Level, "program_level"))


class ProgramItem(Base):
    """Text or sentence of a program, chosen when it starts and gone through several times."""

    __tablename__ = "program_items"
    __table_args__ = (UniqueConstraint("program_id", "kind", "position"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    program_id: Mapped[int] = mapped_column(ForeignKey("programs.id", ondelete="CASCADE"))
    kind: Mapped[ExerciseKind] = mapped_column(_enum(ExerciseKind, "exercise_kind"))
    position: Mapped[int] = mapped_column(Integer)
    extraction_id: Mapped[int | None] = mapped_column(  # reading
        ForeignKey("extractions.id", ondelete="CASCADE"), index=True
    )
    sentence: Mapped[str | None] = mapped_column(Text)  # every other kind
    # Used during the current pass, back to 0 once it is recorded.
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    listens: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Writing: words already in place at the next pass (`training.next_hints`).
    hints: Mapped[int] = mapped_column(Integer, default=MAX_HINTS, server_default=str(MAX_HINTS))


class ProgramPass(Base):
    """One time an item was gone through (`number`: 1 = first time)."""

    __tablename__ = "program_passes"
    __table_args__ = (UniqueConstraint("item_id", "number"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("program_items.id", ondelete="CASCADE"))
    number: Mapped[int] = mapped_column(Integer)
    day: Mapped[date] = mapped_column(Date)


class TrainingDay(Base):
    """Day on which at least one part of the training was finished, recorded when it happens:
    later on, neither the parts switched on that day nor a stopped program can be known."""

    __tablename__ = "training_days"

    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), primary_key=True
    )
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    # Every part of the day, when there are several.
    complete: Mapped[bool] = mapped_column(Boolean)


class DictionarySense(Base):
    """One sense of an English Wiktionary word, with its translation table (kaikki.org).
    Used as a pivot: two words from different languages translating the same sense are
    translations of each other."""

    __tablename__ = "dictionary_senses"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    en_word: Mapped[str] = mapped_column(String(128))
    pos: Mapped[str] = mapped_column(String(16))  # noun, verb, adj, adv…
    gloss: Mapped[str] = mapped_column(String(512))
    # Sense popularity: frequency of the English word + number of languages in the table.
    weight: Mapped[float] = mapped_column(Float)


class DictionaryTerm(Base):
    __tablename__ = "dictionary_terms"
    __table_args__ = (Index("ix_dictionary_terms_lookup", "lang", "term"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    sense_id: Mapped[int] = mapped_column(
        ForeignKey("dictionary_senses.id", ondelete="CASCADE"), index=True
    )
    lang: Mapped[str] = mapped_column(String(8))
    term: Mapped[str] = mapped_column(String(128))  # normalised form used for lookups
    display: Mapped[str] = mapped_column(String(128))  # displayed form (stress marks…)
    position: Mapped[int] = mapped_column(Integer)


class PlaceName(Base):
    """City or country name in a language (gazetteer built from Wiktionary categories by the
    `dictionary` command): such proper nouns are counted as vocabulary words."""

    __tablename__ = "place_names"

    language_code: Mapped[str] = mapped_column(String(8), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), primary_key=True)  # `normalize` form
    lemma: Mapped[str] = mapped_column(String(128))  # stored base form ("Moscú", "Москва")
