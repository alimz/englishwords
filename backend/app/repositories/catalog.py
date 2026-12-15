from collections.abc import Sequence

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError
from app.models import Magnet, MagnetHistory, Word
from app.schemas import (
    BookView,
    MagnetQuery,
    MagnetView,
    Page,
    Status,
    UnitView,
    WordQuery,
    WordView,
)


def current_status() -> Select[tuple[int]]:
    return (
        select(MagnetHistory.status_id)
        .where(MagnetHistory.magnet_id == Magnet.id)
        .order_by(MagnetHistory.id.desc())
        .limit(1)
        .correlate(Magnet)
    )


def word_view(word: Word, magnet: Magnet | None, status_id: int | None) -> WordView:
    return WordView(
        id=word.id,
        word_en=word.word_en,
        word_fa=word.word_fa,
        pron=word.pron,
        dsc_en=word.dsc_en,
        exam_en=word.exam_en or None,
        exam_fa=word.exam_fa or None,
        book_id=word.book_id,
        unit_id=word.unit_id,
        magnet=magnet_view(magnet, status_id) if magnet else None,
    )


def magnet_view(magnet: Magnet, status_id: int | None) -> MagnetView:
    return MagnetView(
        id=magnet.id,
        status_id=Status(status_id or Status.INITIAL),
        exposures=magnet.fetch,
        selected=magnet.selected,
    )


def word_rows(user_id: int) -> Select[tuple[Word, Magnet, int]]:
    return select(Word, Magnet, current_status().scalar_subquery()).outerjoin(
        Magnet, and_(Magnet.word_id == Word.id, Magnet.user_id == user_id)
    )


async def list_words(db: AsyncSession, user_id: int, query: WordQuery) -> Page[WordView]:
    rows = word_rows(user_id)
    if query.q:
        rows = rows.where(
            or_(
                Word.word_en.icontains(query.q, autoescape=True),
                Word.word_fa.contains(query.q, autoescape=True),
            )
        )
    if query.book_id is not None:
        rows = rows.where(Word.book_id == query.book_id)
    if query.unit_id is not None:
        rows = rows.where(Word.unit_id == query.unit_id)
    if isinstance(query, MagnetQuery):
        rows = rows.where(Magnet.selected.is_(query.selected))
        if query.status_id is not None:
            rows = rows.where(current_status().scalar_subquery() == query.status_id)
    total = await db.scalar(
        select(func.count()).select_from(rows.with_only_columns(Word.id).subquery())
    )
    order = (
        (func.lower(Word.word_en).asc().nulls_last(), Word.id)
        if query.sort == "word"
        else (Word.id,)
    )
    data = (await db.execute(rows.order_by(*order).offset(query.offset).limit(query.size))).all()
    return Page(
        items=[word_view(*row) for row in data], total=total or 0, page=query.page, size=query.size
    )


async def get_word(db: AsyncSession, user_id: int, word_id: int) -> WordView:
    row = (await db.execute(word_rows(user_id).where(Word.id == word_id))).one_or_none()
    if row is None:
        raise AppError(404, "word_not_found", "Vocabulary entry not found.")
    return word_view(*row)


async def provider_word(db: AsyncSession, word_id: int) -> str:
    word = await db.get(Word, word_id)
    if word is None:
        raise AppError(404, "word_not_found", "Vocabulary entry not found.")
    return (word.word_en or "").strip()


async def list_books(db: AsyncSession, user_id: int) -> list[BookView]:
    rows = await db.execute(
        select(
            Word.book_id,
            func.count(Word.id),
            func.count(Word.unit_id.distinct()),
            func.count(Magnet.id).filter(Magnet.selected.is_(True)),
        )
        .outerjoin(Magnet, and_(Magnet.word_id == Word.id, Magnet.user_id == user_id))
        .where(Word.book_id.is_not(None))
        .group_by(Word.book_id)
        .order_by(Word.book_id)
    )
    return [
        BookView(id=book, word_count=words, unit_count=units, selected_words=selected)
        for book, words, units, selected in rows
        if book is not None
    ]


async def list_units(
    db: AsyncSession, user_id: int, book_id: int | None = None, unit_id: int | None = None
) -> list[UnitView]:
    active = Magnet.selected.is_(True)
    statement = (
        select(
            Word.book_id,
            Word.unit_id,
            func.count(Word.id),
            func.count(Magnet.id).filter(active),
            func.count(Magnet.id).filter(
                active, current_status().scalar_subquery() == Status.LEARNED
            ),
        )
        .outerjoin(Magnet, and_(Magnet.word_id == Word.id, Magnet.user_id == user_id))
        .where(Word.book_id.is_not(None), Word.unit_id.is_not(None))
        .group_by(Word.book_id, Word.unit_id)
        .order_by(Word.book_id, Word.unit_id)
    )
    if book_id is not None:
        statement = statement.where(Word.book_id == book_id)
    if unit_id is not None:
        statement = statement.where(Word.unit_id == unit_id)
    return [
        UnitView(
            book_id=book,
            unit_id=unit,
            word_count=words,
            selected_count=selected,
            learned_count=learned,
            selected=selected > 0,
        )
        for book, unit, words, selected, learned in await db.execute(statement)
        if book is not None and unit is not None
    ]


async def queue_words(
    db: AsyncSession, user_id: int, magnet_ids: Sequence[int], offset: int, size: int
) -> tuple[list[WordView], int]:
    active_ids = (
        await db.scalars(
            select(Magnet.id).where(
                Magnet.user_id == user_id, Magnet.id.in_(magnet_ids), Magnet.selected.is_(True)
            )
        )
    ).all()
    active_id_set = set(active_ids)
    ordered_ids = [magnet_id for magnet_id in magnet_ids if magnet_id in active_id_set]
    page_ids = ordered_ids[offset : offset + size]
    if not page_ids:
        return [], len(ordered_ids)
    data = await db.execute(
        word_rows(user_id).where(Magnet.id.in_(page_ids), Magnet.selected.is_(True))
    )
    by_id = {magnet.id: word_view(word, magnet, status) for word, magnet, status in data}
    return [by_id[magnet_id] for magnet_id in page_ids if magnet_id in by_id], len(ordered_ids)
