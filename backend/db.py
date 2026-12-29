import json
import os
from datetime import date, datetime, timezone
from dotenv import dotenv_values
from pathlib import Path

from sqlalchemy import JSON, ForeignKey, LargeBinary, String, create_engine, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

HERE = Path(__file__).resolve().parent



class Base(DeclarativeBase):
    pass


class Guest(Base):
    __tablename__ = "guests"
    token: Mapped[str] = mapped_column(String(64), primary_key=True)


class PendingUpload(Base):
    """One bounded, short-lived recording per elder during a multipart upload."""
    __tablename__ = "pending_uploads"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id", ondelete="CASCADE"), primary_key=True)
    token: Mapped[str] = mapped_column(String(36))
    expires: Mapped[int] = mapped_column(index=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class Recording(Base):
    __tablename__ = "recordings"
    id: Mapped[int] = mapped_column(primary_key=True)
    owner: Mapped[str] = mapped_column(ForeignKey("guests.token"))
    mime: Mapped[str]
    audio: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    transcript: Mapped[str | None]
    draft: Mapped[dict | None] = mapped_column(JSON)
    takes: Mapped[list["VoiceTake"]] = relationship(cascade="all, delete-orphan", lazy="selectin")


class VoiceTake(Base):
    __tablename__ = "voice_takes"
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id", ondelete="CASCADE"), primary_key=True)
    turn: Mapped[int] = mapped_column(primary_key=True)
    # Turn zero reuses Recording.audio. Subsequent turns have their own private WAV.
    audio: Mapped[bytes | None] = mapped_column(LargeBinary, deferred=True)
    transcript: Mapped[str]
    words: Mapped[list] = mapped_column(JSON)
    frames: Mapped[int]
    pending: Mapped[str | None]


class Lesson(Base):
    __tablename__ = "lessons"
    id: Mapped[int] = mapped_column(primary_key=True)
    recording_id: Mapped[int | None] = mapped_column(ForeignKey("recordings.id"), unique=True)
    content: Mapped[dict] = mapped_column(JSON)
    sources: Mapped[list["LessonSource"]] = relationship(lazy="selectin",cascade="all, delete-orphan")


class LessonAudio(Base):
    __tablename__ = "lesson_audio"
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True)
    locale: Mapped[str] = mapped_column(String(12), primary_key=True)
    model: Mapped[str] = mapped_column(String(40), primary_key=True)
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    audio: Mapped[bytes] = mapped_column(LargeBinary)


class LessonSource(Base):
    __tablename__ = "lesson_sources"
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id", ondelete="CASCADE"), primary_key=True)
    field: Mapped[str] = mapped_column(String(64), primary_key=True)
    # Zero denotes the initial recording. Positive indices are saved interview answers.
    # Null denotes an elder-authored field without a matching passage.
    turn: Mapped[int | None]
    start: Mapped[int | None]
    end: Mapped[int | None]
    quote: Mapped[str | None]

    def public(self):
        if self.turn is None:
            return {"kind": "edit"}
        return {"kind": "quote", "turn": self.turn, "start": self.start,
                "end": self.end, "quote": self.quote}


class Learning(Base):
    __tablename__ = "learning"
    owner: Mapped[str] = mapped_column(ForeignKey("guests.token"), primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), primary_key=True)
    saved: Mapped[bool] = mapped_column(default=False)
    step: Mapped[int | None]


def connect(url=None):
    url = url or os.getenv("DATABASE_URL") or dotenv_values(HERE.parent / ".env").get("DATABASE_URL") or f"sqlite:///{HERE / 'app.db'}"
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+psycopg://", 1)
    if os.getenv("ANDAAZA_SERVERLESS") == "1" and url.startswith("postgresql+psycopg://"):
        # Neon pools at its proxy. Do not retain idle connections between invocations.
        from sqlalchemy.pool import NullPool
        return create_engine(url, poolclass=NullPool, connect_args={"prepare_threshold": None, "connect_timeout": 15})
    return create_engine(url, pool_pre_ping=True)


def initialize(engine):
    with engine.begin() as conn:
        # Serialize concurrent cold starts, including the empty-database seed.
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql("SELECT pg_advisory_xact_lock(831799302)")
        Base.metadata.create_all(conn)
        if engine.dialect.name == "postgresql":
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS lessons_search ON lessons USING gin (to_tsvector('simple',content))")
            conn.exec_driver_sql("CREATE INDEX IF NOT EXISTS replies_search ON lesson_questions USING gin (to_tsvector('simple',question || ' ' || answer)) WHERE answer IS NOT NULL")
        with Session(conn) as db:
            if db.scalar(select(Lesson.id).limit(1)) is None:
                seeds = json.loads((HERE / "lessons.json").read_text(encoding="utf8"))
                db.add_all(Lesson(content=item) for item in seeds)
                db.commit()


# Keep the original guest IDs as stable profile keys for existing foreign keys.
# A profile ID is never accepted as a login credential.
class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[str] = mapped_column(ForeignKey("guests.token"), primary_key=True)
    email: Mapped[str] = mapped_column(String(254), unique=True)
    name: Mapped[str] = mapped_column(String(80))
    role: Mapped[str] = mapped_column(String(12))
    password_hash: Mapped[str]


class LoginSession(Base):
    __tablename__ = "login_sessions"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    expires: Mapped[int] = mapped_column(index=True)


class Question(Base):
    __tablename__ = "lesson_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), index=True)
    learner: Mapped[str] = mapped_column(ForeignKey("accounts.id"))
    question: Mapped[str]
    answer: Mapped[str | None]


def today():
    return datetime.now(timezone.utc).date()


class Activity(Base):
    __tablename__ = "lesson_activity"
    id: Mapped[int] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(default=today, index=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), index=True)
    kind: Mapped[str] = mapped_column(String(24))


class Feedback(Base):
    __tablename__ = "lesson_feedback"
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"), primary_key=True)
    learner: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    rating: Mapped[int]
    comment: Mapped[str]
    updated: Mapped[date] = mapped_column(default=today, onupdate=today)


class Priority(Base):
    __tablename__ = "priority_questions"
    question_id: Mapped[int] = mapped_column(ForeignKey("lesson_questions.id", ondelete="CASCADE"), primary_key=True)


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    recipient: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("lesson_questions.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(12))
    created: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))
    seen: Mapped[bool] = mapped_column(default=False)


class ReplyAudio(Base):
    __tablename__ = "reply_audio"
    question_id: Mapped[int] = mapped_column(ForeignKey("lesson_questions.id", ondelete="CASCADE"), primary_key=True)
    audio: Mapped[bytes] = mapped_column(LargeBinary, deferred=True)
    transcript: Mapped[str]
    token: Mapped[str | None] = mapped_column(String(32))

class EmailAlert(Base):
    __tablename__ = "email_alerts"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    locale: Mapped[str]
    enabled: Mapped[bool] = mapped_column(default=False)
    code_hash: Mapped[str | None]
    requested: Mapped[int]
    attempts: Mapped[int] = mapped_column(default=0)


class PushDevice(Base):
    __tablename__ = "push_devices"
    session_id: Mapped[str] = mapped_column(ForeignKey("login_sessions.digest", ondelete="CASCADE"), primary_key=True)
    endpoint: Mapped[str] = mapped_column(unique=True)
    keys: Mapped[dict] = mapped_column(JSON)
    locale: Mapped[str]


class Delivery(Base):
    __tablename__ = "alert_deliveries"
    id: Mapped[int] = mapped_column(primary_key=True)
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"))
    # A null device represents the recipient's verified mailbox.
    device: Mapped[str | None] = mapped_column(ForeignKey("push_devices.session_id", ondelete="CASCADE"))
    due: Mapped[int] = mapped_column(index=True)
    attempts: Mapped[int] = mapped_column(default=0)


class AnnouncementSetting(Base):
    __tablename__ = "announcement_settings"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    enabled: Mapped[bool]
    token: Mapped[str | None]
    until: Mapped[int] = mapped_column(default=0)
    batch: Mapped[list] = mapped_column(JSON, default=list)


class Announced(Base):
    __tablename__ = "announced_notifications"
    notification_id: Mapped[int] = mapped_column(ForeignKey("notifications.id", ondelete="CASCADE"), primary_key=True)


class AnnouncementAudio(Base):
    __tablename__ = "announcement_audio"
    digest: Mapped[str] = mapped_column(String(64), primary_key=True)
    audio: Mapped[bytes] = mapped_column(LargeBinary)


class LessonRevision(Base):
    __tablename__ = "lesson_revisions"
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"),primary_key=True)
    version: Mapped[int] = mapped_column(primary_key=True)
    content: Mapped[dict] = mapped_column(JSON)
    sources: Mapped[list] = mapped_column(JSON)
    archived: Mapped[datetime] = mapped_column(default=lambda: datetime.now(timezone.utc).replace(tzinfo=None))


class TipBookmark(Base):
    __tablename__ = "tip_bookmarks"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id"),primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"),primary_key=True)
    field: Mapped[str] = mapped_column(String(100),primary_key=True)


class WorkInProgress(Base):
    __tablename__ = "private_edits"
    recording_id: Mapped[int] = mapped_column(ForeignKey("recordings.id",ondelete="CASCADE"),primary_key=True)
    fields: Mapped[dict] = mapped_column(JSON)


class RecoveryKey(Base):
    __tablename__ = "recovery_keys"
    owner: Mapped[str] = mapped_column(ForeignKey("accounts.id",ondelete="CASCADE"),primary_key=True)
    key_hash: Mapped[str] = mapped_column(String(64))


class PracticeProgress(Base):
    __tablename__ = "practice_progress"
    learner: Mapped[str] = mapped_column(ForeignKey("accounts.id"),primary_key=True)
    lesson_id: Mapped[int] = mapped_column(ForeignKey("lessons.id"),primary_key=True)
    version: Mapped[int]
    attempts: Mapped[int]
    next_stage: Mapped[str]
    updated: Mapped[date]
