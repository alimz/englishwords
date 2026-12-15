from typing import Annotated

from fastapi import APIRouter, Path, Query, Response

from app.api.dependencies import Authenticated, Db, Runtime
from app.core.errors import AppError
from app.repositories import catalog
from app.schemas import BookView, DictionaryView, Page, UnitView, WordQuery, WordView
from app.services.study import set_unit_selection

router = APIRouter()
CatalogId = Annotated[int, Path(ge=1, le=2**31 - 1)]
RecordId = Annotated[int, Path(ge=1, le=2**31 - 1)]


@router.get("/books", tags=["books"])
async def books(db: Db, auth: Authenticated) -> list[BookView]:
    return await catalog.list_books(db, auth.user_id)


@router.get("/books/{book_id}/units", tags=["units"])
async def units(book_id: CatalogId, db: Db, auth: Authenticated) -> list[UnitView]:
    return await catalog.list_units(db, auth.user_id, book_id)


@router.put("/units/{book_id}/{unit_id}/selection", tags=["units"])
async def select_unit(
    book_id: CatalogId, unit_id: CatalogId, db: Db, auth: Authenticated
) -> UnitView:
    return await set_unit_selection(db, auth.user_id, book_id, unit_id, True)


@router.delete("/units/{book_id}/{unit_id}/selection", tags=["units"])
async def deselect_unit(
    book_id: CatalogId, unit_id: CatalogId, db: Db, auth: Authenticated
) -> UnitView:
    return await set_unit_selection(db, auth.user_id, book_id, unit_id, False)


@router.get("/words", tags=["words"])
async def words(
    query: Annotated[WordQuery, Query()], db: Db, auth: Authenticated
) -> Page[WordView]:
    return await catalog.list_words(db, auth.user_id, query)


@router.get("/words/{word_id}", tags=["words"])
async def word(word_id: RecordId, db: Db, auth: Authenticated) -> WordView:
    return await catalog.get_word(db, auth.user_id, word_id)


@router.get("/words/{word_id}/dictionary", tags=["words"])
async def dictionary(
    word_id: RecordId, db: Db, _auth: Authenticated, runtime: Runtime
) -> DictionaryView:
    term = await catalog.provider_word(db, word_id)
    await db.rollback()
    return await runtime.providers.synonyms(term)


@router.get(
    "/words/{word_id}/audio",
    tags=["words"],
    response_class=Response,
    responses={
        200: {
            "content": {
                "audio/mpeg": {"schema": {"type": "string", "format": "binary"}},
                "audio/wav": {"schema": {"type": "string", "format": "binary"}},
            }
        }
    },
)
async def pronunciation(
    word_id: RecordId, db: Db, _auth: Authenticated, runtime: Runtime
) -> Response:
    term = await catalog.provider_word(db, word_id)
    await db.rollback()
    audio = await runtime.providers.audio(term)
    if audio is None:
        raise AppError(
            503, "pronunciation_unavailable", "Pronunciation audio is currently unavailable."
        )
    return Response(content=audio.content, media_type=audio.media_type)
