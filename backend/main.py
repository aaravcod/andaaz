import json
import os
import time
from uuid import UUID
from hashlib import sha256
from threading import Lock, Event, Thread
from starlette.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from contextlib import asynccontextmanager
from .auth import DB, Owner, Elder, Learner, User, router
from .practice import DEMOS
from .stages import STAGES, spoken
from .languages import LANGUAGES, language, detect_speech, command, translations, translated_lesson, translate_text


from fastapi import BackgroundTasks, FastAPI, HTTPException, Request, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import select, delete
from sqlalchemy.exc import IntegrityError

from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import sarvam, admin, knowledge, streaming, voice, updates, alerts, announcements
from .db import Notification, ReplyAudio, WorkInProgress, PendingUpload
from . import library as collection
from . import storage
from . import pathways
from urllib.parse import urlparse
from .db import Activity, Priority, LessonAudio
from .db import HERE, Account, Question, Learning, Lesson, Recording, connect, initialize


# DATABASE_URL is fixed at startup. Read the API key on demand.
DEMO_LOCALES = json.loads((HERE / "demo-locales.json").read_text(encoding="utf8"))
MAX_BYTES = streaming.MAX_PCM + 44


@asynccontextmanager
async def lifespan(app):
    if app.state.serverless:
        yield
        return
    initialize(app.state.engine)
    stop = Event()
    worker = Thread(target=alerts.worker,args=(app.state.engine,stop),daemon=True)
    if app.state.engine.name=="postgresql":
        worker.start()
    try:
        yield
    finally:
        stop.set()
        if worker.is_alive():
            await run_in_threadpool(worker.join,15)
        app.state.engine.dispose()


app = FastAPI(title="Andaaza", lifespan=lifespan)
app.state.serverless = os.getenv("ANDAAZA_SERVERLESS") == "1"
app.state.engine = connect()
public_host=urlparse(alerts.settings.get("APP_URL") or "").hostname
hosts = [public_host] if public_host else []
if app.state.serverless:
    hosts.extend(os.environ[key] for key in ("VERCEL_URL", "VERCEL_BRANCH_URL") if os.getenv(key))
else:
    hosts.extend(["localhost","127.0.0.1","testserver"])
app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)


@app.get("/api/health")
def health(db:DB):
    db.execute(select(1))
    return {"ready":True}


app.include_router(router)
app.include_router(updates.router)
app.include_router(alerts.router)
app.include_router(announcements.router)
app.include_router(collection.router)
app.include_router(pathways.router)
app.add_api_websocket_route("/api/voice/{mode}", streaming.stream)
app.include_router(admin.feedback)


@app.middleware("http")
async def api_guard(request: Request, call_next):
    if not request.url.path.startswith("/api/"):
        return await call_next(request)
    if request.method not in ("GET", "HEAD") and request.headers.get("X-Andaaza") != "1":
        return JSONResponse({"detail": "Missing X-Andaaza header."}, status_code=403)
    locale = request.headers.get("X-Andaaza-Language", "en")
    if locale not in LANGUAGES:
        return JSONResponse({"detail": "Invalid language."}, status_code=400)
    token = language.set(locale)
    detection = detect_speech.set(request.headers.get("X-Andaaza-Detect-Speech") == "1")
    try:
        response = await call_next(request)
    finally:
        detect_speech.reset(detection)
        language.reset(token)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request: Request, exc):
    # Never echo submitted passwords in validation errors.
    field = str(exc.errors()[0]["loc"][-1])
    messages = {"email": "Enter a valid email address.", "password": "Use 12 to 128 characters for your password.",
                "name": "Enter a display name.", "role": "Choose elder or learner."}
    return JSONResponse({"detail": messages.get(field, "Check the form and fill in all required fields.")}, 422)


def view(lesson, state=None, *, original=False):
    demo = DEMOS.get(lesson.content["title"], {}) if lesson.recording_id is None else {}
    localized = {} if original or not demo else DEMO_LOCALES.get(language.get(), {}).get(lesson.content["title"], {})
    guide = STAGES.get(lesson.content["title"], {}).get("en" if original else language.get()) if demo else None
    return {**demo, **lesson.content, **localized, "stages": guide, "id": lesson.id, "recording_id": lesson.recording_id,
            "trace": {r.field:r.public() for r in lesson.sources},
            "saved": state.saved if state else False, "step": state.step if state else None}


@app.get("/api/lessons")
def library(db: DB, owner: Owner):
    query = select(Lesson, Learning).outerjoin(
        Learning, (Learning.lesson_id == Lesson.id) & (Learning.owner == owner)
    ).order_by(Lesson.id)
    mine=set(db.scalars(select(Recording.id).where(Recording.owner==owner)))
    return {"lessons": [{**view(*row),"editable":row[0].recording_id in mine} for row in db.execute(query)], "sarvam": sarvam.configured()}


@app.get("/api/lessons/{lesson_id}")
def detail(lesson_id: int, db: DB, owner: Owner):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    return {**view(lesson, db.get(Learning, (owner, lesson_id))),
            "editable":bool(lesson.recording_id and db.scalar(select(Recording.owner).where(Recording.id==lesson.recording_id))==owner)}


@app.post("/api/lessons/{lesson_id}/translate")
def translate(lesson_id: int, db: DB, owner: Owner):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    item = view(lesson)
    db.rollback()
    return translated_lesson(item)


class Change(BaseModel):
    saved: bool | None = None
    step: int | None = Field(None, ge=0, le=3)


@app.patch("/api/lessons/{lesson_id}/learning")
def change(lesson_id: int, data: Change, db: DB, owner: Learner):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    state = db.get(Learning, (owner, lesson_id))
    if not state:
        state = Learning(owner=owner, lesson_id=lesson_id)
        db.add(state)
    if data.step is not None:
        if state.step is None:
            db.add(Activity(lesson_id=lesson_id, kind="started"))
        if data.step == 3 and state.step != 3:
            db.add(Activity(lesson_id=lesson_id, kind="completed"))
    for key, value in data.model_dump(exclude_none=True).items():
        setattr(state, key, value)
    db.commit()
    return view(lesson, state)


def session_view(recording):
    return {"id": recording.id, "draft": recording.draft, "transcript": recording.transcript,
            **voice.review(recording)}


def owned(session_id, owner, db):
    recording = db.get(Recording, session_id, with_for_update=True)
    if not recording or recording.owner != owner:
        raise HTTPException(404, "Recording not found.")
    if db.scalar(select(Lesson.id).where(Lesson.recording_id == session_id)):
        raise HTTPException(409, "Already published.")
    return recording


@app.get("/api/elder/sessions")
def sessions(db: DB, owner: Elder):
    query = select(Recording).outerjoin(Lesson).where(
        Recording.owner == owner, Lesson.id.is_(None)
    ).order_by(Recording.id.desc())
    edits={e.recording_id:e.fields for e in db.scalars(select(WorkInProgress).join(Recording).where(Recording.owner==owner))}
    return [{**session_view(row),**({"edits":edits[row.id]} if row.id in edits else {})} for row in db.scalars(query)]


async def read_audio(request: Request):
    mime = request.headers.get("content-type", "").split(";")[0]
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Recording exceeds the five-minute PCM limit.")
        data.extend(chunk)
    if len(data) < 32 or not (
        (mime == "audio/wav" and data[:4] == b"RIFF" and data[8:12] == b"WAVE")
        or (mime == "audio/webm" and data.startswith(bytes.fromhex("1a45dfa3")))
        or (mime == "audio/mp4" and data[4:8] == b"ftyp")
        or (mime == "audio/ogg" and data.startswith(b"OggS"))
    ):
        raise HTTPException(415, "Record a longer clip in WAV, WebM, MP4 or Ogg format.")
    return bytes(data), mime


PART_SIZE = 3_500_000


@app.put("/api/elder/uploads/{token}/{offset}")
async def upload_part(token: UUID, offset: int, request: Request, db: DB, owner: Elder):
    # The last (short) part goes directly to the authenticated capture endpoint.
    if offset not in (0, PART_SIZE) or request.headers.get("content-type") != "audio/wav":
        raise HTTPException(400, "Invalid recording part.")
    part = bytearray()
    async for chunk in request.stream():
        if len(part) + len(chunk) > PART_SIZE:
            raise HTTPException(413, "Recording part too large.")
        part.extend(chunk)
    if len(part) != PART_SIZE or (not offset and (part[:4] != b"RIFF" or part[8:12] != b"WAVE")):
        raise HTTPException(400, "Incomplete WAV recording part.")
    now = int(time.time())
    db.execute(delete(PendingUpload).where(PendingUpload.expires <= now))
    db.get(Account, owner, with_for_update=True)
    row = db.get(PendingUpload, owner, with_for_update=True)
    if not offset:
        row = row or PendingUpload(owner=owner)
        row.token, row.data = str(token), bytes(part)
        db.add(row)
    elif row and row.token == str(token) and len(row.data) == offset:
        row.data += bytes(part)
    else:
        raise HTTPException(409, "Recording upload expired or replaced. Please retry.")
    row.expires = now + 600
    db.commit()
    return {"offset": offset + PART_SIZE}


async def capture_audio(request, db, owner):
    token = request.headers.get("X-Upload-Token")
    if not token:
        return await read_audio(request)
    row = db.get(PendingUpload, owner, with_for_update=True)
    if not row or row.token != token or row.expires <= time.time():
        raise HTTPException(409, "Recording upload expired or replaced. Please retry.")
    size = request.headers.get("X-Upload-Size")
    data = bytearray(row.data)
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_BYTES:
            raise HTTPException(413, "Recording exceeds the five-minute PCM limit.")
        data.extend(chunk)
    if str(len(data)) != size or len(data) == len(row.data):
        raise HTTPException(400, "Incomplete recording.")
    db.delete(row)
    db.commit()
    return bytes(data), "audio/wav"


@app.post("/api/transcribe")
async def dictate(request: Request, user: User, db: DB):
    audio, mime = await read_audio(request)
    text = await run_in_threadpool(sarvam.transcribe, audio, mime)
    if request.headers.get("X-Interview-Session"):
        if user.role!="elder":
            raise HTTPException(403)
        try:
            session_id = int(request.headers["X-Interview-Session"])
            index = int(request.headers["X-Interview-Index"])
        except (ValueError, KeyError):
            raise HTTPException(422,"Invalid interview.") from None
        if request.headers.get("X-Hands-Free")=="1" and command(text):
            return {"text":text,"command":command(text)}
        token = voice.stage(db,user.id,session_id,index,audio,text)
        return {"text":text,"take":token,"command":command(text)}
    return {"text": text, "command": command(text)}


@app.post("/api/elder/voice-start")
async def voice_start(request: Request, db: DB, owner: Elder):
    audio, mime = await capture_audio(request, db, owner)
    text = await run_in_threadpool(sarvam.transcribe, audio, mime)
    if action := command(text):
        return {"text": text, "command": action}
    recording = Recording(owner=owner, mime=mime, audio=audio, transcript=text)
    voice.original(recording,text)
    db.add(recording)
    db.commit()
    return {"text": text, "session": session_view(recording)}


@app.post("/api/elder/sessions", status_code=201)
async def capture(request: Request, db: DB, owner: Elder):
    data, mime = await capture_audio(request, db, owner)
    recording = Recording(owner=owner, mime=mime, audio=bytes(data))
    db.add(recording)
    db.commit()
    return session_view(recording)


@app.get("/api/elder/sessions/{session_id}/audio")
def audio(session_id: int, db: DB, user: User):
    recording = db.get(Recording, session_id)
    shared = recording and user.role == "admin" and (recording.draft or {}).get("shared")
    published=db.scalar(select(Lesson.id).where(Lesson.recording_id == session_id))
    if not recording or (user.id != recording.owner and not shared and not published):
        raise HTTPException(404, "Recording not found.")
    audio=storage.published(recording.audio,recording.mime) if published else recording.audio
    return voice.respond(audio, recording.mime)


@app.get("/api/elder/sessions/{session_id}/takes/{turn}")
def private_answer(session_id: int, turn: int, owner: Elder, db: DB):
    recording = db.get(Recording,session_id)
    if recording and recording.owner==owner and turn>0:
        for take in recording.takes:
            if take.turn==turn:
                return voice.respond(take.audio)
    raise HTTPException(404,"Recording not found.")


@app.get("/api/elder/sessions/{session_id}/preview/{field}")
def preview_clip(session_id: int, field: str, owner: Elder, db: DB):
    recording = db.get(Recording,session_id)
    if not recording or recording.owner!=owner:
        raise HTTPException(404,"Recording not found.")
    return voice.respond(voice.excerpt(recording,voice.previews(recording).get(field)))


@app.get("/api/lessons/{lesson_id}/clips/{field}")
def published_clip(lesson_id: int, field: str, owner: Owner, db: DB):
    lesson = db.get(Lesson,lesson_id)
    if not lesson or not lesson.recording_id:
        raise HTTPException(404,"Clip unavailable.")
    audio=voice.excerpt(db.get(Recording,lesson.recording_id),lesson.content.get("clips",{}).get(field))
    return voice.respond(storage.published(audio))


@app.delete("/api/elder/sessions/{session_id}", status_code=204)
def discard(session_id: int, db: DB, owner: Elder):
    recording=owned(session_id, owner, db)
    db.execute(delete(WorkInProgress).where(WorkInProgress.recording_id==session_id))
    db.delete(recording)
    db.commit()


@app.post("/api/elder/sessions/{session_id}/process")
def process(session_id: int, db: DB, owner: Elder):
    recording = owned(session_id, owner, db)
    if not recording.draft:
        recording.transcript, recording.draft = sarvam.generate(recording)
        voice.original(recording,recording.transcript)
        recording.draft.pop("shared", None)
        db.commit()
    return session_view(recording)


class Sharing(BaseModel):
    shared: bool = Field(strict=True)


@app.patch("/api/elder/sessions/{session_id}/review")
def share(session_id: int, data: Sharing, db: DB, owner: Elder):
    recording = owned(session_id, owner, db)
    if not recording.draft:
        raise HTTPException(409, "Create a draft first.")
    recording.draft = {**recording.draft, "shared": data.shared}
    db.commit()
    return session_view(recording)


class Turn(BaseModel):
    take: str | None = Field(None,max_length=32)
    answer: sarvam.Text
    index: int = Field(ge=0, lt=sarvam.MAX_TURNS)
    finish: bool = False


@app.post("/api/elder/sessions/{session_id}/interview")
def interview(session_id: int, data: Turn, db: DB, owner: Elder):
    recording = owned(session_id, owner, db)
    draft = recording.draft or {}
    turns = draft.get("interview", [])
    question = draft.get("follow_up")
    if not question or len(turns) != data.index:
        raise HTTPException(409, "Interview changed. Reopen this private recording.")
    voice.attach(recording,data.index,data.take)
    turns = [*turns, {"question": question, "answer": data.answer}]
    result = ({"follow_up": None, "cues": {}} if data.finish else
              sarvam.advance(recording.transcript, turns))
    updated = {**draft, "interview": turns, "follow_up": result["follow_up"],
                       "cues": {**draft.get("cues", {}), **result["cues"]}}
    knowledge.trace(updated, knowledge.statements(recording.transcript, turns))
    if not result["follow_up"]:
        try:
            updated = knowledge.rebuild(recording, updated)
        except HTTPException:
            updated["needs_retry"] = True
    recording.draft = updated
    db.commit()
    return session_view(recording)


@app.post("/api/elder/sessions/{session_id}/extract")
def extract(session_id: int, db: DB, owner: Elder):
    recording = owned(session_id, owner, db)
    if not recording.draft or not recording.transcript:
        raise HTTPException(409, "Process your recording first.")
    recording.draft = knowledge.rebuild(recording, recording.draft)
    db.commit()
    return session_view(recording)


@app.post("/api/elder/sessions/{session_id}/publish", status_code=201)
def publish(session_id: int, data: sarvam.Publication, db: DB, owner: Elder):
    recording = owned(session_id, owner, db)
    if (recording.draft or {}).get("shared"):
        recording.draft = {**recording.draft, "shared": False}
    item, sources = knowledge.publication(recording, data)
    db.execute(delete(WorkInProgress).where(WorkInProgress.recording_id==session_id))
    item["clips"] = voice.approved(recording, sources, data.voice_clips)
    recording.takes[:] = [take for take in recording.takes if not take.pending]
    lesson = Lesson(content={**item, "language": language.get(), "teacher": db.get(Account, owner).name},
                    recording_id=session_id, sources=sources)
    db.add(lesson)
    try:
        db.flush()
        db.add(Activity(lesson_id=lesson.id, kind="published"))
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "Already published.") from None
    return view(lesson)


class Message(BaseModel):
    text: sarvam.Text


@app.post("/api/translate")
def translate_message(data: Message, user: User):
    return {"text": translate_text(language.get(), (data.text,))[0]}


class Narration(Message):
    lesson_id: int | None = Field(None, gt=0)


def spoken_fields(item):
    # Whitelist published teaching text. Never cache the free-form speech API,
    # private questions, draft material, source metadata or learner input.
    def strings(value):
        if isinstance(value, str):
            yield value.strip()
        elif isinstance(value, (list, dict)):
            for child in value.values() if isinstance(value, dict) else value:
                yield from strings(child)

    for field in ("title","description","steps","cues","knowledge","interview",
                  "answer","follow_up","practice"):
        yield from strings(item.get(field))
    yield from spoken(item.get("stages"))


_speech_locks = [Lock() for _ in range(64)]


@app.post("/api/speech")
def speech(data: Narration, user: User, db: DB):
    def audio(content, status):
        if status!="private":
            content=storage.published(content)
        return Response(content, media_type="audio/wav", headers={"X-Narration-Cache":status,
                        "X-Content-Type-Options":"nosniff"})

    cacheable = False
    if data.lesson_id:
        lesson = db.get(Lesson, data.lesson_id)
        if not lesson:
            raise HTTPException(404, "Lesson not found.")
        cacheable = data.text in spoken_fields(view(lesson))
        if not cacheable:
            cacheable = db.scalar(select(Question.id).where(
                Question.lesson_id==data.lesson_id, Question.answer.is_not(None),
                (Question.answer==data.text) | (Question.question==data.text)).limit(1)) is not None
    db.rollback()
    if not cacheable:
        return audio(sarvam.speak(data.text), "private")

    digest = sha256(data.text.encode()).hexdigest()
    key = (data.lesson_id,language.get(),sarvam.VOICE_MODEL,digest)
    # Collapse simultaneous requests in this process. The composite primary
    # key also prevents duplicates across multiple workers.
    with _speech_locks[int(digest[:2],16)%len(_speech_locks)]:
        cached = db.get(LessonAudio,key)
        if cached:
            return audio(cached.audio, "hit")
        db.rollback()
        content = sarvam.speak(data.text)
        db.add(LessonAudio(lesson_id=key[0],locale=key[1],model=key[2],digest=key[3],audio=content))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            cached = db.get(LessonAudio,key)
            if not cached:
                raise
            return audio(cached.audio, "hit")
        return audio(content, "miss")


class Inquiry(Message):
    history: list[sarvam.Text] = Field(default_factory=list, max_length=3)


def evidence_for(lesson, db, question=None):
    # Only the published lesson and teacher-approved replies are searchable.
    item = view(lesson, original=True)
    evidence = []

    def add(label, text, context=None, field=None):
        row = {"id": len(evidence)+1, "label": label, "text": text}
        ref = item["trace"].get(field)
        if ref and ref["kind"]=="quote":
            row["source"] = {**ref, "recording_id": lesson.recording_id}
            if field in item.get("clips",{}):
                row["clip"] = field
        if context:
            row["context"] = context
        evidence.append(row)

    for index, text in enumerate(item["steps"], 1):
        add(f"Step {index}", text, field=f"steps.{index-1}")
    for sense, text in item.get("cues", {}).items():
        add(f"{sense.title()} cue", text, field="cues."+sense)
    for index, turn in enumerate(item.get("interview", []), 1):
        add(f"Interview {index}", turn["answer"], turn["question"], f"interview.{index-1}")
    if item.get("answer"):
        add("Teacher note", item["answer"], item.get("follow_up"), "answer")
    if item.get("practice"):
        add("Practice feedback", item["practice"]["explanation"], field="practice.explanation")
    for key, entries in item.get("knowledge", {}).items():
        for i, text in enumerate(entries):
            add(knowledge.LABELS[key], text, field=f"knowledge.{key}.{i}")
    replies = (select(Question,ReplyAudio.question_id)
        .outerjoin(ReplyAudio,Question.id==ReplyAudio.question_id)
        .outerjoin(Notification,(Notification.question_id==Question.id)&(Notification.kind=="reply"))
        .where(Question.lesson_id==lesson.id,Question.answer.is_not(None))
        .order_by(Notification.id.desc().nullslast(),Question.id.desc()))
    # New answers to old questions must be immediately searchable. Retain
    # the newest twelve and also bring back matching older teacher replies.
    rows = db.execute(replies.limit(12)).all()
    if question:
        words=sorted({w.strip(".,?!।") for w in question.casefold().split() if len(w)>2},key=len,reverse=True)
        relevant=Question.question==question.strip()
        for word in words[:6]:
            if word:
                relevant |= Question.question.icontains(word,autoescape=True)
        ids=[q.id for q,_ in rows]
        rows.extend(db.execute(replies.where(Question.id.not_in(ids),relevant)
                               .order_by(None).order_by((Question.question==question.strip()).desc(),
                                                      Question.id.desc()).limit(6)).all())
    for row,audio_id in rows:
        add(f"Teacher reply #{row.id}", row.answer, row.question)
        if audio_id:
            evidence[-1]["voice_reply"]=audio_id
    return evidence


@admin.router.get("/lessons/{lesson_id}")
def review_lesson(lesson_id: int, db: DB):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    return {**view(lesson, original=True), "sources": evidence_for(lesson, db)}


app.include_router(admin.router)


@app.post("/api/lessons/{lesson_id}/companion")
def companion(lesson_id: int, data: Inquiry, db: DB, owner: Learner):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    evidence = evidence_for(lesson, db, data.text)
    # Pair curated translations with the source before retrieval so questions
    # can match local wording without changing the teacher's original text.
    if not lesson.recording_id and language.get() != "en":
        localized = view(lesson)
        for row in evidence:
            label = row["label"]
            if label.startswith("Step "):
                row["translation"] = localized["steps"][int(label.split()[1])-1]
            elif label.endswith(" cue"):
                row["translation"] = localized["cues"][label.split()[0].lower()]
            elif label == "Practice feedback":
                row["translation"] = localized["practice"]["explanation"]
    sources = sarvam.companion(data.text, evidence, data.history)
    if sources and lesson.recording_id and language.get() != lesson.content.get("language","en"):
        try:
            translated = translations(language.get(), tuple(row["text"] for row in sources))
            for row, text in zip(sources, translated):
                row["translation"] = text
        except HTTPException:
            # Approved quotes remain usable when translation is unavailable.
            pass
    db.add(Activity(lesson_id=lesson_id, kind="supported" if sources else "unsupported"))
    db.commit()
    return {"supported": bool(sources), "sources": sources}


class Submission(Message):
    previous: sarvam.Text | None = None


@app.post("/api/lessons/{lesson_id}/practice")
def evaluate_practice(lesson_id: int, data: Submission, db: DB, owner: Learner):
    lesson = db.get(Lesson, lesson_id)
    practice = view(lesson, original=True).get("practice") if lesson else None
    if not practice:
        raise HTTPException(404, "This lesson has no practice decision.")
    version=lesson.content.get("version",1)
    db.rollback()  # Release the database connection during the model request.
    result = sarvam.evaluate(practice, data.text, data.previous)
    stage="mastered" if result["verdict"]=="correct" else "explain" if result.get("action")=="matches" else "signs"
    pathways.record(db,owner,lesson_id,version,stage)
    db.add(Activity(lesson_id=lesson_id, kind=result["verdict"]))
    db.commit()
    return result


@app.get("/api/lessons/{lesson_id}/questions")
def discussion(lesson_id: int, db: DB, user: User):
    lesson = db.get(Lesson, lesson_id)
    if not lesson:
        raise HTTPException(404, "Lesson not found.")
    teacher = db.scalar(select(Account.id).join(Recording, Recording.owner == Account.id)
                        .where(Recording.id == lesson.recording_id, Account.role == "elder"))
    query = (select(Question,ReplyAudio.question_id).outerjoin(ReplyAudio,ReplyAudio.question_id==Question.id)
             .where(Question.lesson_id == lesson_id).order_by(Question.id))
    return {"available": bool(teacher), "questions": [
        {"id":q.id,"question": q.question, "answer": q.answer,"voice":bool(q.answer and audio_id)}
        for q,audio_id in db.execute(query)
        if q.answer or user.id in (q.learner, teacher)
    ]}


@app.post("/api/lessons/{lesson_id}/questions", status_code=201)
def ask(lesson_id: int, data: Message, db: DB, owner: Learner, tasks: BackgroundTasks):
    teacher = db.scalar(select(Account.id).join(Recording, Recording.owner == Account.id)
                        .join(Lesson, Lesson.recording_id == Recording.id)
                        .where(Lesson.id == lesson_id, Account.role == "elder"))
    if not teacher:
        raise HTTPException(404, "No teacher is connected to this example.")
    q=Question(lesson_id=lesson_id, learner=owner, question=data.text)
    db.add(q)
    db.flush()
    updates.notify(db,teacher,q,"question")
    db.add(Activity(lesson_id=lesson_id, kind="asked"))
    db.commit()
    if app.state.serverless:
        tasks.add_task(alerts.drain, app.state.engine)
    return {"id":q.id,"question": data.text, "answer": None,"voice":False}


@app.get("/api/elder/questions")
def inbox(db: DB, owner: Elder):
    rows = db.execute(select(Question, Lesson, Priority.question_id, ReplyAudio).join(Lesson, Lesson.id == Question.lesson_id)
                      .join(Recording, Lesson.recording_id == Recording.id)
                      .outerjoin(Priority, Priority.question_id == Question.id)
                      .outerjoin(ReplyAudio, ReplyAudio.question_id==Question.id)
                      .where(Recording.owner == owner, Question.answer.is_(None))
                      .order_by(Priority.question_id.is_(None), Question.id.desc()))
    return [{"id": q.id, "question": q.question, "title": lesson.content["title"], "priority": flag is not None,
             "note":{"transcript":note.transcript,"token":note.token} if note else None}
            for q, lesson, flag, note in rows]


@app.post("/api/elder/questions/{question_id}/answer")
def answer(question_id: int, data: updates.Answer, db: DB, owner: Elder, tasks: BackgroundTasks):
    q = updates.pending(db,owner,question_id)
    updates.approve_reply(db,q,data)
    updates.seen(db,owner,question_id)
    updates.notify(db,q.learner,q,"reply")
    db.execute(delete(Priority).where(Priority.question_id == question_id))
    db.add(Activity(lesson_id=q.lesson_id, kind="answered"))
    db.commit()
    if app.state.serverless:
        tasks.add_task(alerts.drain, app.state.engine)
    return {"id":q.id,"question": q.question, "answer": q.answer,"voice":data.publish_voice}


dist = HERE.parent / "frontend" / "dist"
if not app.state.serverless and dist.exists():
    app.mount("/", StaticFiles(directory=dist, html=True))
