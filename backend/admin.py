from datetime import timedelta
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select, delete, update
from .db import Notification

from .auth import DB, Learner, User
from .db import Account, Activity, Feedback, Learning, Lesson, Priority, Question, Recording, today


def require_admin(user: User):
    if user.role != "admin":
        raise HTTPException(403, "An administrator account is required.")


router = APIRouter(prefix="/api/admin", dependencies=[Depends(require_admin)])
feedback = APIRouter(prefix="/api/lessons/{lesson_id}/feedback")


class Rating(BaseModel):
    rating: int = Field(ge=1, le=5, strict=True)
    comment: str = Field(default="", max_length=1000)


@feedback.get("")
def my_rating(lesson_id: int, db: DB, owner: Learner):
    row = db.get(Feedback, (lesson_id, owner))
    return {"rating": row.rating, "comment": row.comment} if row else {}


@feedback.post("")
def rate(lesson_id: int, data: Rating, db: DB, owner: Learner):
    if not db.get(Lesson, lesson_id):
        raise HTTPException(404, "Lesson not found.")
    row = db.get(Feedback, (lesson_id, owner))
    if not row:
        row = Feedback(lesson_id=lesson_id, learner=owner)
        db.add(row)
    row.rating = data.rating
    row.comment = data.comment.strip()
    db.commit()
    return {"rating": row.rating, "comment": row.comment}


@router.get("/dashboard")
def dashboard(db: DB, days: Literal["7", "30", "90"] = "7"):
    counts = dict(db.execute(select(Account.role, func.count()).group_by(Account.role)).all())
    lessons = {row.id: dict(id=row.id, title=row.content["title"], teacher=row.content["teacher"],
                           category=row.content["category"], recording=row.recording_id,
                           starts=0, completed=0, saved=0, ratings=0, average=None)
               for row in db.scalars(select(Lesson).order_by(Lesson.id.desc()))}

    # Group each one-to-many relation independently to avoid multiplying counts.
    progress = select(Learning.lesson_id, func.count(Learning.step),
                      func.count().filter(Learning.step == 3),
                      func.count().filter(Learning.saved)).group_by(Learning.lesson_id)
    for key, starts, completed, saved in db.execute(progress):
        lessons[key].update(starts=starts, completed=completed, saved=saved)
    ratings = select(Feedback.lesson_id, func.count(), func.avg(Feedback.rating)).group_by(Feedback.lesson_id)
    for key, total, mean in db.execute(ratings):
        lessons[key].update(ratings=total, average=round(float(mean), 1))

    end = today()
    start = end - timedelta(days=int(days)-1)
    series = {start+timedelta(days=i): {} for i in range(int(days))}
    query = (select(Activity.day, Activity.kind, func.count())
             .where(Activity.day.between(start, end)).group_by(Activity.day, Activity.kind))
    for day, kind, total in db.execute(query):
        series[day][kind] = total
    return {
        "learners": counts.get("learner", 0), "elders": counts.get("elder", 0),
        "sessions": db.scalar(select(func.count(Recording.id))),
        "pending": db.scalar(select(func.count(Question.id)).where(Question.answer.is_(None))),
        "answered": db.scalar(select(func.count(Question.answer))),
        "lessons": list(lessons.values()),
        "activity": [{"day": day, **values} for day, values in series.items()]
    }


@router.get("/sessions")
def sessions(db: DB):
    shared = Recording.draft["shared"].as_boolean().is_(True)
    rows = db.execute(select(Recording.id, Recording.mime, shared, Lesson.id, Lesson.content)
                      .outerjoin(Lesson, Lesson.recording_id == Recording.id).order_by(Recording.id.desc()))
    return [{"id": key, "format": mime.split("/")[-1], "lesson": lesson,
             "title": content["title"] if content else None,
             "status": "Published" if lesson else "Shared" if allowed else "Private"}
            for key, mime, allowed, lesson, content in rows]


@router.get("/sessions/{session_id}")
def shared_session(session_id: int, db: DB):
    row = db.get(Recording, session_id)
    if (not row or not (row.draft or {}).get("shared") or
            db.scalar(select(Lesson.id).where(Lesson.recording_id == session_id))):
        raise HTTPException(404, "Shared draft not found.")
    return {"recording_id": row.id, "transcript": row.transcript, **row.draft}


@router.get("/questions")
def questions(db: DB):
    rows = db.execute(select(Question, Lesson, Priority.question_id).join(Lesson, Lesson.id == Question.lesson_id)
                      .outerjoin(Priority, Priority.question_id == Question.id)
                      .order_by(Question.answer.is_not(None), Priority.question_id.is_(None), Question.id))
    # Unanswered text is private to the learner and the teacher.
    return [{"id": q.id, "lesson": lesson.content["title"], "teacher": lesson.content["teacher"],
             "priority": flag is not None, "question": q.question if q.answer else None, "answer": q.answer}
            for q, lesson, flag in rows]


class Flag(BaseModel):
    priority: bool


@router.put("/questions/{question_id}")
def prioritize(question_id: int, data: Flag, db: DB):
    q = db.get(Question, question_id, with_for_update=True)
    if not q or q.answer is not None:
        raise HTTPException(404, "Pending question not found.")
    if data.priority:
        if not db.get(Priority, question_id):
            db.add(Priority(question_id=question_id))
            db.execute(update(Notification).where(Notification.question_id==question_id,
                       Notification.kind=="question").values(seen=False))
    else:
        db.execute(delete(Priority).where(Priority.question_id == question_id))
    db.commit()
    return data


@router.get("/feedback")
def ratings(db: DB):
    rows = db.execute(select(Feedback, Lesson).join(Lesson).order_by(Feedback.updated.desc(), Feedback.lesson_id))
    return [{"title": lesson.content["title"], "rating": row.rating, "comment": row.comment, "day": row.updated}
            for row, lesson in rows]
