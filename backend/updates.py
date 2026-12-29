"""Account-scoped lesson notifications and private voice reply drafts."""
import secrets

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, update
from starlette.concurrency import run_in_threadpool

from . import sarvam, voice, alerts, announcements, storage
from .auth import DB, Elder, Owner
from .db import Lesson, Question, Recording, Notification, ReplyAudio, Priority

router = APIRouter(prefix="/api")


def notify(db, recipient, question, kind):
    notice = Notification(recipient=recipient, question_id=question.id, kind=kind)
    db.add(notice)
    alerts.enqueue(db,notice)


def seen(db, owner, question_id):
    db.execute(update(Notification).where(Notification.recipient==owner,
               Notification.question_id==question_id).values(seen=True))


@router.get("/notifications")
def notifications(db: DB, owner: Owner, request: Request, tasks: BackgroundTasks):
    if request.app.state.serverless:
        tasks.add_task(alerts.drain, request.app.state.engine)
    rows = db.execute(select(Notification, Question, Lesson.content, Priority.question_id,
                             ReplyAudio.question_id)
        .join(Question, Notification.question_id==Question.id)
        .join(Lesson, Question.lesson_id==Lesson.id)
        .outerjoin(Priority, Question.id==Priority.question_id)
        .outerjoin(ReplyAudio, Question.id==ReplyAudio.question_id)
        .where(Notification.recipient==owner)
        .order_by(Notification.seen, Notification.id.desc()).limit(30))
    items = [{"id":n.id,"kind":n.kind,"question_id":q.id,"lesson_id":q.lesson_id,
              "title":lesson["title"],"question":q.question,"answered":q.answer is not None,
              "priority":flag is not None,"voice":q.answer is not None and audio is not None,
              "seen":n.seen,"created":n.created.isoformat()+"Z"}
             for n,q,lesson,flag,audio in rows]
    unread = db.scalar(select(func.count(Notification.id)).where(
        Notification.recipient==owner, Notification.seen.is_(False)))
    return {"items":items,"unread":unread,**announcements.status(db,owner)}


@router.post("/notifications/{notification_id}/read",status_code=204)
def mark_one(notification_id:int, db:DB, owner:Owner):
    row=db.scalar(select(Notification).where(Notification.id==notification_id,Notification.recipient==owner))
    if not row:
        raise HTTPException(404,"Notification not found.")
    row.seen=True
    db.commit()


class Through(BaseModel):
    through: int = Field(ge=1)


@router.post("/notifications/read-all",status_code=204)
def mark_all(data:Through, db:DB, owner:Owner):
    db.execute(update(Notification).where(Notification.recipient==owner,
               Notification.id<=data.through,Notification.seen.is_(False)).values(seen=True))
    db.commit()


def pending(db,owner,question_id,lock=True):
    query = (select(Question).join(Lesson).join(Recording)
             .where(Recording.owner==owner,Question.id==question_id,Question.answer.is_(None)))
    row = db.scalar(query.with_for_update(of=Question) if lock else query)
    if not row:
        raise HTTPException(404,"Pending question not found.")
    return row


@router.post("/elder/questions/{question_id}/voice")
async def record_reply(question_id:int, request:Request, db:DB, owner:Elder):
    pending(db,owner,question_id,False)
    db.rollback()
    if request.headers.get("content-type","").split(";")[0]!="audio/wav":
        raise HTTPException(415,"Use a WAV recording.")
    raw=bytearray()
    async for chunk in request.stream():
        if len(raw)+len(chunk)>60*32000+44:
            raise HTTPException(413,"Voice notes can be up to one minute.")
        raw.extend(chunk)
    audio=bytes(raw)
    if not 0<voice.frame_count(audio)<=60*16000:
        raise HTTPException(415,"Record a mono WAV at 16 kHz.")
    transcript=await run_in_threadpool(sarvam.transcribe,audio,"audio/wav")
    pending(db,owner,question_id)
    row=db.get(ReplyAudio,question_id)
    if not row:
        row=ReplyAudio(question_id=question_id)
        db.add(row)
    row.audio=audio
    row.transcript=str(transcript)
    row.token=secrets.token_hex(16)
    db.commit()
    return {"token":row.token,"transcript":row.transcript}


@router.delete("/elder/questions/{question_id}/voice/{token}",status_code=204)
def discard_reply(question_id:int,token:str,db:DB,owner:Elder):
    pending(db,owner,question_id)
    row=db.get(ReplyAudio,question_id)
    if not row or row.token!=token:
        raise HTTPException(409,"Recording changed. Refresh the inbox.")
    db.delete(row)
    db.commit()


@router.get("/questions/{question_id}/voice")
def play_reply(question_id:int,db:DB,owner:Owner):
    row=db.execute(select(ReplyAudio,Question.answer,Recording.owner)
        .join(Question,Question.id==ReplyAudio.question_id)
        .join(Lesson,Lesson.id==Question.lesson_id)
        .join(Recording,Recording.id==Lesson.recording_id)
        .where(Question.id==question_id)).first()
    if not row or ((row[0].token is not None or row[1] is None) and row[2]!=owner):
        raise HTTPException(404,"Voice note not found.")
    audio=row[0].audio
    return voice.respond(storage.published(audio) if row[0].token is None and row[1] else audio)


class Answer(BaseModel):
    text: sarvam.Text
    voice_token: str | None = Field(None,max_length=32)
    publish_voice: bool = Field(False,strict=True)


def approve_reply(db,question,data):
    note=db.get(ReplyAudio,question.id)
    if (note.token if note else None)!=data.voice_token or (data.publish_voice and not note):
        raise HTTPException(409,"Recording changed. Refresh the inbox before publishing.")
    if note:
        if data.publish_voice:
            note.token=None
            note.transcript=data.text
        else:
            db.delete(note)
    question.answer=data.text
