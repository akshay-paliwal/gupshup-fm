"""Database tables. SQLite locally; set DATABASE_URL to a Postgres URL (e.g. Supabase) to deploy."""

import datetime as dt
import os
from pathlib import Path

from sqlalchemy import (JSON, Boolean, Date, DateTime, ForeignKey, String, Text, create_engine,
                        func)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from . import sarvam

VAR_DIR = Path(__file__).resolve().parent.parent / "var"
VAR_DIR.mkdir(exist_ok=True)
DATABASE_URL = sarvam.env("DATABASE_URL") or f"sqlite:///{VAR_DIR / 'gupshup.db'}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False}
                       if DATABASE_URL.startswith("sqlite") else {})
Session = sessionmaker(engine, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


class Group(Base):
    __tablename__ = "groups"
    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime, server_default=func.now())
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


Base.metadata.create_all(engine)
