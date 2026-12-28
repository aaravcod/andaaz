"""Use approved lessons and practice outcomes to choose a next exercise."""
from datetime import timedelta

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from .auth import DB, Learner
from .db import Account, Lesson, Learning, PracticeProgress, today
from .practice import DEMOS

router=APIRouter(prefix="/api")


def decision(lesson):
    item=lesson.content
    demo=DEMOS.get(item["title"],{}) if lesson.recording_id is None else {}
    return item.get("practice") or demo.get("practice")


def record(db,owner,lesson_id,version,stage):
    # Serialize concurrent answers from the same learner. No answer text is stored.
    db.get(Account,owner,with_for_update=True)
    row=db.get(PracticeProgress,(owner,lesson_id),with_for_update=True)
    if not row:
        row=PracticeProgress(learner=owner,lesson_id=lesson_id)
        db.add(row)
    row.attempts=(row.attempts if row.version==version else 0)+1
    row.version,row.next_stage,row.updated=version,stage,today()


class Choice(BaseModel):
    correct:bool=Field(strict=True)
    version:int=Field(ge=1)


@router.post("/lessons/{lesson_id}/practice-choice",status_code=204)
def choice(lesson_id:int,data:Choice,db:DB,owner:Learner):
    lesson=db.get(Lesson,lesson_id)
    if not lesson or not decision(lesson):
        raise HTTPException(404,"No decision available.")
    if data.version!=lesson.content.get("version",1):
        raise HTTPException(409,"Lesson changed. Reopen to practise.")
    record(db,owner,lesson_id,data.version,"explain" if data.correct else "signs")
    db.commit()


@router.get("/learning-path")
def learning_path(db:DB,owner:Learner):
    rows=db.execute(select(Lesson,Learning,PracticeProgress)
        .outerjoin(Learning,(Learning.lesson_id==Lesson.id)&(Learning.owner==owner))
        .outerjoin(PracticeProgress,(PracticeProgress.lesson_id==Lesson.id)&(PracticeProgress.learner==owner))
        .order_by(Lesson.id))
    result=[]
    for lesson,state,progress in rows:
        if progress and progress.version!=lesson.content.get("version",1):
            progress=None
        step=state.step if state else None
        if progress:
            stage=progress.next_stage
            if stage=="mastered" and today()>=progress.updated+timedelta(days=7):
                stage="review"
            elif stage=="mastered" and step!=3:
                stage="continue"
        elif step is None:
            stage="start"
        elif step<3:
            stage="continue"
        else:
            stage="decide" if decision(lesson) else "mastered"
        result.append({"id":lesson.id,"stage":stage,"attempts":progress.attempts if progress else 0,
                       "level":lesson.content.get("difficulty","Beginner")})
    order=("signs","explain","decide","continue","review","start","mastered")
    levels=("Beginner","Intermediate","Advanced")
    return sorted(result,key=lambda r:(order.index(r["stage"]),levels.index(r["level"]) if r["level"] in levels else 0))
