"""Database tables. SQLite locally; set DATABASE_URL to a Postgres URL (e.g. Supabase) to deploy."""

import datetime as dt
import os
from pathlib import Path

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, Integer, LargeBinary, String, Text,
                        UniqueConstraint, create_engine, func)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from . import sarvam

VAR_DIR = Path(__file__).resolve().parent.parent / "var"
VAR_DIR.mkdir(exist_ok=True)
DATABASE_URL = sarvam.env("DATABASE_URL") or f"sqlite:///{VAR_DIR / 'gupshup.db'}"
# Supabase hands out "postgresql://..." URLs; SQLAlchemy needs to be told to use psycopg 3.
for prefix in ("postgresql://", "postgres://"):
    if DATABASE_URL.startswith(prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL[len(prefix):]

if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    # pool_pre_ping: a free server sleeps, and stale connections must be replaced on wake.
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, pool_size=3, max_overflow=2)
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    public: Mapped[bool] = mapped_column(Boolean, default=False)  # the demo family: readable without login
    persona: Mapped[str] = mapped_column(String(30), default="मम्मी")  # who scolds the quiet ones
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    expires_at: Mapped[dt.datetime | None] = mapped_column(DateTime, nullable=True)  # guests' sample stations
    members: Mapped[list["Member"]] = relationship(back_populates="group", order_by="Member.id")


class Member(Base):
    __tablename__ = "members"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"))
    name: Mapped[str] = mapped_column(String(40))          # as the app shows it: "Papa"
    spoken_name: Mapped[str] = mapped_column(String(40))   # as the host says it: "पापा"
    gender: Mapped[str] = mapped_column(String(10))        # picks the impression voice
    joined_at: Mapped[dt.date] = mapped_column(Date, default=dt.date.today)
    away_until: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    user_id: Mapped[str | None] = mapped_column(String(64), nullable=True)  # Supabase user; None = no account yet
    group: Mapped[Group] = relationship(back_populates="members")


class VoiceNote(Base):
    __tablename__ = "voice_notes"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    day: Mapped[dt.date] = mapped_column(Date)
    audio_path: Mapped[str | None] = mapped_column(String(200), nullable=True)  # None for typed notes
    transcript: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
    member: Mapped[Member] = relationship()


class Fact(Base):
    __tablename__ = "facts"
    id: Mapped[int] = mapped_column(primary_key=True)
    note_id: Mapped[int] = mapped_column(ForeignKey("voice_notes.id", ondelete="CASCADE"))
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    day: Mapped[dt.date] = mapped_column(Date)
    text: Mapped[str] = mapped_column(Text)
    topic: Mapped[str] = mapped_column(String(40))
    mood: Mapped[str] = mapped_column(String(10))
    quote: Mapped[str | None] = mapped_column(Text, nullable=True)
    promise: Mapped[bool] = mapped_column(Boolean, default=False)
    promise_date: Mapped[str | None] = mapped_column(String(10), nullable=True)
    sensitive: Mapped[bool] = mapped_column(Boolean, default=False)
    approved: Mapped[bool] = mapped_column(Boolean, default=False)  # sensitive facts air only if approved


class Episode(Base):
    __tablename__ = "episodes"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"))
    day: Mapped[dt.date] = mapped_column(Date)
    script: Mapped[list] = mapped_column(JSON)
    report: Mapped[dict] = mapped_column(JSON)
    audio_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class Thread(Base):
    """Something the show remembers: a promise, a story to follow up, or a running joke.
    Its count is the number of different days with linked facts, so it is always exact."""
    __tablename__ = "threads"
    id: Mapped[int] = mapped_column(primary_key=True)
    group_id: Mapped[int] = mapped_column(ForeignKey("groups.id"))
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    kind: Mapped[str] = mapped_column(String(12))       # promise | story (becomes a running joke at 2 days)
    title: Mapped[str] = mapped_column(Text)            # English, e.g. "Chhotu's ball goes into Sharma ji's house"
    started_on: Mapped[dt.date] = mapped_column(Date)
    due_on: Mapped[dt.date | None] = mapped_column(Date, nullable=True)  # promises: when to follow up
    closed: Mapped[bool] = mapped_column(Boolean, default=False)
    last_aired_on: Mapped[dt.date | None] = mapped_column(Date, nullable=True)
    member: Mapped[Member] = relationship()
    links: Mapped[list["ThreadFact"]] = relationship(back_populates="thread", cascade="all, delete-orphan")


class ThreadFact(Base):
    __tablename__ = "thread_facts"
    __table_args__ = (UniqueConstraint("thread_id", "fact_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    thread_id: Mapped[int] = mapped_column(ForeignKey("threads.id", ondelete="CASCADE"))
    fact_id: Mapped[int] = mapped_column(ForeignKey("facts.id", ondelete="CASCADE"))
    day: Mapped[dt.date] = mapped_column(Date)
    thread: Mapped[Thread] = relationship(back_populates="links")


class AudioFile(Base):
    """Voice notes and episode audio live in the database, because free hosts wipe their disk
    on every restart. Rows elsewhere point here with an audio_path of "blob:<id>"."""
    __tablename__ = "audio_files"
    id: Mapped[int] = mapped_column(primary_key=True)
    mime: Mapped[str] = mapped_column(String(40))
    data: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())


class Reminder(Base):
    """Silence reminders that aired, so the howler and the check-in fire once per silence."""
    __tablename__ = "reminders"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"))
    level: Mapped[str] = mapped_column(String(10))
    day: Mapped[dt.date] = mapped_column(Date)


class DailyUsage(Base):
    """How many paid actions ran each day, to enforce the spending caps."""
    __tablename__ = "daily_usage"
    __table_args__ = (UniqueConstraint("day", "kind", "scope"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[dt.date] = mapped_column(Date)
    kind: Mapped[str] = mapped_column(String(20))    # episode | voice | translate
    scope: Mapped[str] = mapped_column(String(40))   # "all" or a group slug
    count: Mapped[int] = mapped_column(Integer, default=0)


Base.metadata.create_all(engine)


def _add_missing_columns() -> None:
    """create_all doesn't add columns to existing tables; add the ones newer code expects."""
    from sqlalchemy import inspect, text
    wanted = {"groups": [("public", "BOOLEAN DEFAULT FALSE"), ("persona", "VARCHAR(30) DEFAULT 'मम्मी'"),
                         ("expires_at", "TIMESTAMP")],
              "members": [("user_id", "VARCHAR(64)")]}
    with engine.begin() as conn:
        insp = inspect(conn)
        for table, columns in wanted.items():
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in columns:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))


_add_missing_columns()
