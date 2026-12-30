import asyncio
from typing import Annotated

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from sqlalchemy import select

from babylanguage.api.schemas import (
    ExtractionDetailOut,
    ExtractionOut,
    ExtractionsDeleteIn,
    ExtractionsDeleteOut,
    ExtractionTitleIn,
    LibraryOut,
    SamplesOut,
    TextExtractionIn,
    YoutubeExtractionIn,
)
from babylanguage.db import SessionDep
from babylanguage.models import Extraction, ExtractionStatus, Profile, SourceType
from babylanguage.nlp import japanese
from babylanguage.nlp.media import MediaError, youtube_video_id
from babylanguage.security import CurrentAccount
from babylanguage.services import samples, uploads, vocabulary
from babylanguage.services.common import get_owned_profile
from babylanguage.services.extraction import (
    ExtractionInProgram,
    ExtractionInProgress,
    delete_extractions,
    library_page,
    run_extraction,
)

router = APIRouter(tags=["extraction"])


def clean_title(title: str | None) -> str | None:
    """Title typed by the user; empty = default title (see `Extraction.display_title`)."""
    title = " ".join((title or "").split())[:255]
    return title or None


async def set_title(db: SessionDep, extraction: Extraction, title: str | None) -> Extraction:
    extraction.title = clean_title(title)
    await db.commit()
    return extraction


async def _reuse(db: SessionDep, extraction: Extraction, title: str | None) -> Extraction:
    """Source already processed: the existing extraction is returned, renamed if a title
    was given."""
    return await set_title(db, extraction, title) if clean_title(title) else extraction


async def _create(db: SessionDep, profile: Profile, **fields) -> Extraction:
    extraction = Extraction(profile_id=profile.id, status=ExtractionStatus.PENDING, **fields)
    db.add(extraction)
    await db.commit()
    return extraction


async def extraction_detail(db: SessionDep, profile: Profile, extraction: Extraction) -> dict:
    words = []
    if extraction.status == ExtractionStatus.DONE:
        words = await vocabulary.extraction_words(db, profile, extraction.id, limit=20_000)
    return {
        **ExtractionOut.model_validate(extraction).model_dump(),
        "words": words,
        "segments": extraction.segments if words else None,
    }


async def readings(profile: Profile, segments: list | None) -> list | None:
    """Readings shown above the kanji of an annotated text (Japanese only)."""
    if profile.source_lang != "ja" or not segments:
        return None
    return await asyncio.to_thread(japanese.furigana, [text for text, _ in segments])


async def create_text_extraction(
    db: SessionDep, profile: Profile, text: str, title: str | None = None
) -> Extraction:
    """A text is processed right away (a few seconds at most)."""
    extraction = await _create(
        db, profile, source_type=SourceType.TEXT, title=clean_title(title), source_text=text
    )
    await run_extraction(extraction.id)
    await db.refresh(extraction)
    return extraction


async def create_sample_extraction(db: SessionDep, profile: Profile, key: str) -> Extraction | None:
    """A text offered becomes a normal extraction, and is not offered any more. None when it is
    not offered (any more)."""
    sample = next((s for s in samples.offered(profile) if s.key == key), None)
    if sample is None:
        return None
    extraction = await create_text_extraction(db, profile, sample.text, sample.title)
    if extraction.status == ExtractionStatus.DONE:
        await samples.mark_done(db, profile, key)
    return extraction


async def find_done_extraction(db: SessionDep, profile: Profile, *conditions) -> Extraction | None:
    """Source already processed successfully for this profile: return the existing result."""
    return await db.scalar(
        select(Extraction)
        .where(
            Extraction.profile_id == profile.id,
            Extraction.status == ExtractionStatus.DONE,
            *conditions,
        )
        .order_by(Extraction.created_at.desc())
        .limit(1)
    )


async def create_youtube_extraction(
    db: SessionDep,
    profile: Profile,
    url: str,
    background: BackgroundTasks,
    title: str | None = None,
) -> Extraction:
    try:
        video_id = youtube_video_id(url)
    except MediaError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    canonical = f"https://www.youtube.com/watch?v={video_id}"
    if existing := await find_done_extraction(db, profile, Extraction.source_url == canonical):
        return await _reuse(db, existing, title)
    extraction = await _create(
        db,
        profile,
        source_type=SourceType.YOUTUBE,
        title=clean_title(title),
        source_url=canonical,
    )
    background.add_task(run_extraction, extraction.id)
    return extraction


async def find_video(db: SessionDep, profile: Profile, name: str, size: int) -> Extraction | None:
    return await find_done_extraction(
        db,
        profile,
        Extraction.source_type == SourceType.VIDEO,
        Extraction.file_name == name[:255],
        Extraction.file_size == size,
    )


async def create_video_extraction(
    db: SessionDep,
    profile: Profile,
    file: UploadFile,
    background: BackgroundTasks,
    title: str | None = None,
) -> Extraction:
    """The video is written to a temporary file, deleted after transcription."""
    name = (file.filename or "vidéo")[:255]
    try:
        saved = await asyncio.to_thread(uploads.save_temporary, file.file, name)
    except uploads.UploadTooLarge:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Fichier trop volumineux") from None
    existing = await find_done_extraction(db, profile, Extraction.file_sha256 == saved.sha256)
    if existing:
        uploads.discard(saved.path)
        return await _reuse(db, existing, title)
    extraction = await _create(
        db,
        profile,
        source_type=SourceType.VIDEO,
        title=clean_title(title),
        file_name=name,
        file_size=saved.size,
        file_sha256=saved.sha256,
        temp_path=str(saved.path),
    )
    background.add_task(run_extraction, extraction.id)
    return extraction


MAX_IMAGES = 50


async def create_images_extraction(
    db: SessionDep,
    profile: Profile,
    files: list[UploadFile],
    background: BackgroundTasks,
    title: str | None = None,
) -> Extraction:
    """Photos or screenshots, read in the given order as a single text."""
    if len(files) > MAX_IMAGES:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, f"{MAX_IMAGES} images au maximum"
        )
    try:
        saved = await asyncio.to_thread(uploads.save_images, [f.file for f in files])
    except uploads.UploadTooLarge:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Images trop volumineuses") from None
    existing = await find_done_extraction(db, profile, Extraction.file_sha256 == saved.sha256)
    if existing:
        uploads.discard(saved.path)
        return await _reuse(db, existing, title)
    extraction = await _create(
        db,
        profile,
        source_type=SourceType.IMAGES,
        title=clean_title(title),
        file_name=(files[0].filename or "image")[:255],
        file_size=saved.size,
        file_sha256=saved.sha256,
        temp_path=str(saved.path),
    )
    background.add_task(run_extraction, extraction.id)
    return extraction


@router.post(
    "/profiles/{profile_id}/extractions/text", response_model=ExtractionDetailOut, status_code=201
)
async def post_text(
    profile_id: int, data: TextExtractionIn, db: SessionDep, account: CurrentAccount
):
    profile = await get_owned_profile(db, account, profile_id)
    extraction = await create_text_extraction(db, profile, data.text, data.title)
    return await extraction_detail(db, profile, extraction)


@router.post(
    "/profiles/{profile_id}/extractions/youtube", response_model=ExtractionOut, status_code=202
)
async def post_youtube(
    profile_id: int,
    data: YoutubeExtractionIn,
    background: BackgroundTasks,
    db: SessionDep,
    account: CurrentAccount,
):
    profile = await get_owned_profile(db, account, profile_id)
    return await create_youtube_extraction(db, profile, str(data.url), background, data.title)


@router.post(
    "/profiles/{profile_id}/extractions/video", response_model=ExtractionOut, status_code=202
)
async def post_video(
    profile_id: int,
    file: UploadFile,
    background: BackgroundTasks,
    db: SessionDep,
    account: CurrentAccount,
    title: Annotated[str | None, Form(max_length=255)] = None,
):
    profile = await get_owned_profile(db, account, profile_id)
    return await create_video_extraction(db, profile, file, background, title)


@router.post(
    "/profiles/{profile_id}/extractions/images", response_model=ExtractionOut, status_code=202
)
async def post_images(
    profile_id: int,
    files: list[UploadFile],
    background: BackgroundTasks,
    db: SessionDep,
    account: CurrentAccount,
    title: Annotated[str | None, Form(max_length=255)] = None,
):
    """Text of several images, in the order of `files`."""
    profile = await get_owned_profile(db, account, profile_id)
    return await create_images_extraction(db, profile, files, background, title)


@router.get("/profiles/{profile_id}/extractions/video", response_model=ExtractionOut)
async def lookup_video(
    profile_id: int, name: str, size: int, db: SessionDep, account: CurrentAccount
):
    """Call before uploading: if the video (same name, same size) was already processed,
    there is no need to upload it again."""
    profile = await get_owned_profile(db, account, profile_id)
    if extraction := await find_video(db, profile, name, size):
        return extraction
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Vidéo jamais traitée")


@router.get("/profiles/{profile_id}/extractions", response_model=list[ExtractionOut])
async def list_extractions(profile_id: int, db: SessionDep, account: CurrentAccount):
    profile = await get_owned_profile(db, account, profile_id)
    stmt = (
        select(Extraction)
        .where(Extraction.profile_id == profile.id)
        .order_by(Extraction.created_at.desc())
        .limit(50)
    )
    return (await db.scalars(stmt)).all()


@router.get("/profiles/{profile_id}/library", response_model=LibraryOut)
async def get_library(
    profile_id: int,
    db: SessionDep,
    account: CurrentAccount,
    source: SourceType | None = None,
    q: Annotated[str, Query(max_length=255)] = "",
    page: int = 1,
):
    """Same pages, filter and search as the library of the website."""
    profile = await get_owned_profile(db, account, profile_id)
    return await library_page(db, profile, source, q, page)


@router.get("/profiles/{profile_id}/samples", response_model=SamplesOut)
async def get_samples(profile_id: int, db: SessionDep, account: CurrentAccount):
    """Texts offered to the learner; they are not extracted yet."""
    profile = await get_owned_profile(db, account, profile_id)
    return {"level": samples.LEVEL, "items": samples.offered(profile)}


def _sample_not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Texte introuvable")


@router.post("/profiles/{profile_id}/samples/{key}", response_model=ExtractionOut, status_code=201)
async def post_sample(profile_id: int, key: str, db: SessionDep, account: CurrentAccount):
    """Extracts a text offered."""
    profile = await get_owned_profile(db, account, profile_id)
    extraction = await create_sample_extraction(db, profile, key)
    if extraction is None:
        raise _sample_not_found()
    return extraction


@router.delete("/profiles/{profile_id}/samples/{key}", status_code=204)
async def delete_sample(profile_id: int, key: str, db: SessionDep, account: CurrentAccount):
    """The text is not offered any more."""
    profile = await get_owned_profile(db, account, profile_id)
    if all(s.key != key for s in samples.offered(profile)):
        raise _sample_not_found()
    await samples.mark_done(db, profile, key)
    return Response(status_code=204)


async def get_owned_extraction(
    db: SessionDep, account, extraction_id: int
) -> tuple[Profile, Extraction]:
    extraction = await db.get(Extraction, extraction_id)
    if extraction is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Extraction introuvable")
    profile = await get_owned_profile(db, account, extraction.profile_id)
    return profile, extraction


@router.get("/extractions/{extraction_id}", response_model=ExtractionDetailOut)
async def get_extraction(extraction_id: int, db: SessionDep, account: CurrentAccount):
    profile, extraction = await get_owned_extraction(db, account, extraction_id)
    detail = await extraction_detail(db, profile, extraction)
    return {**detail, "rubies": await readings(profile, detail["segments"])}


@router.patch("/extractions/{extraction_id}", response_model=ExtractionOut)
async def patch_extraction(
    extraction_id: int, data: ExtractionTitleIn, db: SessionDep, account: CurrentAccount
):
    """Renames an extraction at any time; an empty title goes back to the default one."""
    _, extraction = await get_owned_extraction(db, account, extraction_id)
    return await set_title(db, extraction, data.title)


async def remove_extractions(db: SessionDep, profile: Profile, ids: list[int]) -> int:
    try:
        return await delete_extractions(db, profile, ids)
    except ExtractionInProgress:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Extraction en cours : attendre la fin pour la supprimer"
        ) from None
    except ExtractionInProgram:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Texte utilisé par le programme en cours : arrêter le programme pour le supprimer",
        ) from None


@router.post("/profiles/{profile_id}/extractions/delete", response_model=ExtractionsDeleteOut)
async def post_delete_extractions(
    profile_id: int, data: ExtractionsDeleteIn, db: SessionDep, account: CurrentAccount
):
    """Deletes several extractions at once; their encounters are removed (see
    `services.extraction.delete_extractions`)."""
    profile = await get_owned_profile(db, account, profile_id)
    return {"deleted": await remove_extractions(db, profile, data.ids)}
