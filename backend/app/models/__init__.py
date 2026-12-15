from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password: Mapped[str] = mapped_column(String(255))
    fullname: Mapped[str] = mapped_column(String(150))
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    magnets: Mapped[list["Magnet"]] = relationship(
        back_populates="user", lazy="raise", passive_deletes="all"
    )

    __table_args__ = (
        Index("ux_users_normalized_email", func.lower(func.btrim(email)), unique=True),
    )


class Word(Base):
    __tablename__ = "words"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_en: Mapped[str | None] = mapped_column(String(150))
    word_fa: Mapped[str | None] = mapped_column(Text)
    pron: Mapped[str | None] = mapped_column(String(150))
    dsc_en: Mapped[str | None] = mapped_column(Text)
    book_id: Mapped[int | None]
    unit_id: Mapped[int | None]
    marked_w: Mapped[int | None]
    num_sound: Mapped[int | None]
    exam_en: Mapped[str] = mapped_column(Text, server_default="")
    exam_fa: Mapped[str] = mapped_column(Text, server_default="")

    magnets: Mapped[list["Magnet"]] = relationship(
        back_populates="word", lazy="raise", passive_deletes="all"
    )

    __table_args__ = (Index("ix_words_book_unit_id", "book_id", "unit_id", "id"),)


class Magnet(Base):
    __tablename__ = "magnets"

    id: Mapped[int] = mapped_column(primary_key=True)
    word_id: Mapped[int] = mapped_column(ForeignKey("words.id", ondelete="RESTRICT"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="RESTRICT"))
    fetch: Mapped[int] = mapped_column(BigInteger, server_default=text("0"))
    selected: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    user: Mapped[User] = relationship(back_populates="magnets", lazy="raise")
    word: Mapped[Word] = relationship(back_populates="magnets", lazy="raise")
    histories: Mapped[list["MagnetHistory"]] = relationship(
        back_populates="magnet", lazy="raise", passive_deletes="all"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "word_id", name="uq_magnets_user_word"),
        CheckConstraint('"fetch" >= 0', name="ck_magnets_nonnegative_fetch"),
        Index("ix_magnets_user_selected_id", "user_id", "selected", "id"),
        Index("ix_magnets_word_id", "word_id"),
    )


class MagnetHistoryStatus(Base):
    __tablename__ = "magnet_history_status"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(20))


class MagnetHistory(Base):
    __tablename__ = "magnet_histories"

    id: Mapped[int] = mapped_column(primary_key=True)
    magnet_id: Mapped[int] = mapped_column(ForeignKey("magnets.id", ondelete="RESTRICT"))
    status_id: Mapped[int] = mapped_column(
        ForeignKey("magnet_history_status.id", ondelete="RESTRICT")
    )
    timestamp: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    magnet: Mapped[Magnet] = relationship(back_populates="histories", lazy="raise")
    status: Mapped[MagnetHistoryStatus] = relationship(lazy="raise")

    __table_args__ = (
        CheckConstraint("status_id BETWEEN 1 AND 4", name="ck_magnet_histories_status"),
        Index("ix_magnet_histories_magnet_id_desc", magnet_id, id.desc()),
        Index("ix_magnet_histories_status_id", "status_id"),
    )


class AuthSession(Base):
    __tablename__ = "auth_sessions"

    token_hash: Mapped[str] = mapped_column(String(64), primary_key=True)
    csrf_hash: Mapped[str] = mapped_column(String(64))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_auth_sessions_expiration"),
    )


class RateLimit(Base):
    __tablename__ = "rate_limits"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    count: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    __table_args__ = (CheckConstraint("count > 0", name="ck_rate_limits_positive_count"),)


class ExposureEvent(Base):
    __tablename__ = "exposure_events"

    magnet_id: Mapped[int] = mapped_column(
        ForeignKey("magnets.id", ondelete="CASCADE"), primary_key=True
    )
    event_id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )


class StudySession(Base):
    __tablename__ = "study_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    magnet_ids: Mapped[list[int]] = mapped_column(ARRAY(Integer))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)

    __table_args__ = (
        CheckConstraint("expires_at > created_at", name="ck_study_sessions_expiration"),
    )
