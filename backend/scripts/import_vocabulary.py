"""Import an authorized UTF-8 vocabulary CSV without overwriting existing words."""

import argparse
import asyncio
import csv
from itertools import batched
from pathlib import Path
from typing import Annotated

import sqlalchemy as sa
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy.dialects.postgresql import insert

from app.core.config import Settings
from app.db.base import Base
from app.db.session import create_database
from app.models import Word
from migrations.legacy import advance_id_sequences

PositiveInteger = Annotated[int, Field(gt=0, le=2_147_483_647)]
Integer = Annotated[int, Field(ge=-2_147_483_648, le=2_147_483_647)]


class VocabularyRow(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    id: PositiveInteger
    word_en: Annotated[str, Field(min_length=1, max_length=150)]
    book_id: PositiveInteger
    unit_id: PositiveInteger
    word_fa: str | None = None
    pron: Annotated[str, Field(max_length=150)] | None = None
    dsc_en: str | None = None
    marked_w: Integer | None = None
    num_sound: Integer | None = None
    exam_en: str = ""
    exam_fa: str = ""

    @field_validator("word_en")
    @classmethod
    def nonblank_headword(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("An English headword is required")
        return value


def parse_row(row: dict[str, str | None], line: int) -> VocabularyRow:
    if None in row or any(value is None for value in row.values()):
        raise ValueError(f"Incomplete or surplus vocabulary fields on CSV line {line}")
    try:
        return VocabularyRow.model_validate(
            {key: value for key, value in row.items() if value != ""}
        )
    except ValidationError as error:
        fields = ", ".join(str(issue["loc"][0]) for issue in error.errors())
        raise ValueError(f"Invalid vocabulary fields on CSV line {line}: {fields}") from None


async def import_vocabulary(database_url: str, path: Path) -> int:
    table = Base.metadata.tables[Word.__tablename__]
    database = create_database(database_url)
    observed: set[int] = set()
    imported = 0
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            headers = reader.fieldnames or []
            if (
                len(set(headers)) != len(headers)
                or set(headers) - VocabularyRow.model_fields.keys()
                or {"id", "word_en", "book_id", "unit_id"} - set(headers)
            ):
                raise ValueError("Vocabulary CSV headers must match the documented import format")
            async with database.engine.begin() as connection:
                await connection.execute(sa.text("SET LOCAL lock_timeout = '10s'"))
                await connection.execute(sa.text("LOCK TABLE words IN SHARE ROW EXCLUSIVE MODE"))
                rows = (parse_row(row, reader.line_num) for row in reader)
                for batch in batched(rows, 250):
                    for row in batch:
                        if row.id in observed:
                            raise ValueError(f"Duplicate word ID {row.id} in vocabulary CSV")
                        observed.add(row.id)
                    records = [row.model_dump() for row in batch]
                    result = await connection.execute(
                        insert(table)
                        .values(records)
                        .on_conflict_do_nothing(index_elements=[table.c.id])
                        .returning(table.c.id)
                    )
                    imported += len(result.scalars().all())
                    database_rows = await connection.execute(
                        sa.select(table).where(table.c.id.in_([row.id for row in batch]))
                    )
                    existing = {row["id"]: row for row in database_rows.mappings()}
                    for record in records:
                        record_id = record["id"]
                        if any(existing[record_id][key] != value for key, value in record.items()):
                            raise ValueError(
                                f"Word ID {record_id} conflicts with the database; no rows imported"
                            )
                await connection.run_sync(advance_id_sequences, [table])
    finally:
        await database.engine.dispose()
    return imported


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "csv", type=Path, help="Path to an authorized vocabulary dataset in UTF-8 CSV format"
    )
    arguments = parser.parse_args()
    try:
        count = asyncio.run(import_vocabulary(Settings().database_url, arguments.csv))
    except (OSError, UnicodeError, csv.Error, ValueError) as error:
        parser.exit(1, f"Import failed: {error}\n")
    print(f"Imported {count} new vocabulary records.")


if __name__ == "__main__":
    main()
