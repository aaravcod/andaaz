"""Search published material only. History and unfinished edits stay owner-only."""
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, delete, text

from . import knowledge, sarvam
from .auth import DB, Elder, Learner, Owner
from .db import (Lesson, LessonSource, LessonRevision, Recording, TipBookmark,
                 Question, LessonAudio, WorkInProgress)

router=APIRouter(prefix="/api")


def documents(item):
    yield "title", " ".join(item.get(k) or "" for k in ("title","category","teacher","description","difficulty"))
    yield from knowledge.fields(item)
    for i,turn in enumerate(item.get("interview",[])):
        yield f"interview.{i}",turn["question"]+" "+turn["answer"]
    if item.get("practice"):
        yield "practice.situation",item["practice"]["situation"]


@router.get("/search")
def search(db:DB,owner:Owner,q:str=Query(min_length=1,max_length=160)):
    query=q.strip().lower()
    if not query:
        return []
    matches={}
    if db.get_bind().dialect.name=="postgresql":
        # The same expressions are indexed in initialize(). Never query draft transcripts.
        sql=text("""
            WITH terms AS (SELECT plainto_tsquery('simple', :q) AS term)
            SELECT id, ts_rank(to_tsvector('simple',content),term) AS score
            FROM lessons, terms WHERE to_tsvector('simple',content) @@ term
            UNION ALL
            SELECT lesson_id, ts_rank(to_tsvector('simple',question || ' ' || answer),term)
            FROM lesson_questions, terms
            WHERE answer IS NOT NULL AND to_tsvector('simple',question || ' ' || answer) @@ term
            ORDER BY score DESC
        """)
        for lesson_id,rank in db.execute(sql,{"q":query}):
            matches.setdefault(lesson_id,{"id":lesson_id,"rank":float(rank)})
    else:
        for lesson in db.scalars(select(Lesson)):
            body=" ".join(v for _,v in documents(lesson.content)).lower()
            if all(word in body for word in query.split()):
                matches[lesson.id]={"id":lesson.id,"rank":1}
        for row in db.scalars(select(Question).where(Question.answer.is_not(None))):
            if all(word in (row.question+" "+row.answer).lower() for word in query.split()):
                matches.setdefault(row.lesson_id,{"id":row.lesson_id,"rank":1})
    for lesson in db.scalars(select(Lesson).where(Lesson.id.in_(matches))):
        for field,value in documents(lesson.content):
            if any(word in value.lower() for word in query.split()):
                matches[lesson.id].update(field=field,excerpt=value[:220])
                if field in lesson.content.get("clips",{}):
                    break
    return list(matches.values())


@router.get("/tips")
def tips(db:DB,owner:Learner):
    return [{"id":r.lesson_id,"field":r.field} for r in db.scalars(
        select(TipBookmark).where(TipBookmark.owner==owner))]


class Pin(BaseModel):
    field:str=Field(max_length=100)
    saved:bool=Field(strict=True)


@router.put("/lessons/{lesson_id}/tip",status_code=204)
def pin(lesson_id:int,data:Pin,db:DB,owner:Learner):
    lesson=db.get(Lesson,lesson_id)
    if not lesson or data.field not in dict(knowledge.fields(lesson.content)):
        raise HTTPException(404,"Passage not found.")
    row=db.get(TipBookmark,(owner,lesson_id,data.field))
    if data.saved and not row:
        db.add(TipBookmark(owner=owner,lesson_id=lesson_id,field=data.field))
    elif row and not data.saved:
        db.delete(row)
    db.commit()


def mine(db,owner,lesson_id,lock=False):
    query=select(Lesson).join(Recording).where(Lesson.id==lesson_id,Recording.owner==owner)
    lesson=db.scalar(query.with_for_update(of=Lesson) if lock else query)
    if not lesson:
        raise HTTPException(404,"Lesson not found.")
    return lesson


@router.get("/elder/lessons/{lesson_id}/history")
def history(lesson_id:int,db:DB,owner:Elder):
    lesson=mine(db,owner,lesson_id)
    rows=db.scalars(select(LessonRevision).where(LessonRevision.lesson_id==lesson_id)
                    .order_by(LessonRevision.version.desc()))
    return {"version":lesson.content.get("version",1),"history":[
        {"version":r.version,"archived":r.archived.isoformat()+"Z","content":r.content} for r in rows]}


class Revision(sarvam.Draft):
    version:int=Field(ge=1)


def snapshot(db,lesson,expected):
    version=lesson.content.get("version",1)
    if version!=expected:
        raise HTTPException(409,"Lesson changed. Reload before editing.")
    refs=[{k:getattr(r,k) for k in ("field","turn","start","end","quote")} for r in lesson.sources]
    db.add(LessonRevision(lesson_id=lesson.id,version=version,content=lesson.content,sources=refs))
    db.execute(delete(LessonAudio).where(LessonAudio.lesson_id==lesson.id))
    return version+1


@router.patch("/elder/lessons/{lesson_id}")
def revise(lesson_id:int,data:Revision,db:DB,owner:Elder):
    lesson=mine(db,owner,lesson_id,True)
    version=snapshot(db,lesson,data.version)
    old=lesson.content
    new={**old,**data.model_dump(exclude={"version","follow_up"}),"version":version}
    before=dict(knowledge.fields(old))
    after=dict(knowledge.fields(new))
    changed={k for k in before.keys()|after.keys() if before.get(k)!=after.get(k)}
    # Reworded passages cannot inherit an old quote, timing or voice permission.
    new["clips"]={k:v for k,v in old.get("clips",{}).items() if k not in changed}
    for ref in list(lesson.sources):
        if ref.field in changed:
            if ref.field in after:
                ref.turn=ref.start=ref.end=ref.quote=None
            else:
                lesson.sources.remove(ref)
    for field in after.keys()-before.keys():
        lesson.sources.append(LessonSource(field=field))
    lesson.content=new
    db.commit()
    return {"version":version}


class Restore(BaseModel):
    version:int=Field(ge=1)


@router.post("/elder/lessons/{lesson_id}/restore/{number}")
def restore(lesson_id:int,number:int,data:Restore,db:DB,owner:Elder):
    lesson=mine(db,owner,lesson_id,True)
    saved=db.get(LessonRevision,(lesson_id,number))
    if not saved:
        raise HTTPException(404,"Revision not found.")
    version=snapshot(db,lesson,data.version)
    lesson.content={**saved.content,"version":version}
    lesson.sources.clear()
    db.flush()
    lesson.sources=[LessonSource(**ref) for ref in saved.sources]
    db.commit()
    return {"version":version}


class Edits(BaseModel):
    title:str=Field(max_length=100)
    category:str=Field(max_length=40)
    steps:list[str]=Field(min_length=3,max_length=3)
    cues:dict[str,str]
    practice:dict[str,str]|None=None
    difficulty:str|None=None
    follow_up:str|None=None
    answer:str|None=None
    revision:int=Field(ge=0)


@router.put("/elder/sessions/{session_id}/edits",status_code=204)
def save_edits(session_id:int,data:Edits,db:DB,owner:Elder):
    from .main import owned
    recording=owned(session_id,owner,db)
    if data.revision!=(recording.draft or {}).get("revision",0):
        raise HTTPException(409,"Draft changed. Reopen it before editing.")
    if len(data.model_dump_json())>24000:
        raise HTTPException(422,"Draft too large.")
    db.merge(WorkInProgress(recording_id=session_id,fields=data.model_dump()))
    db.commit()
