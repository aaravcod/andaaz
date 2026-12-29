"""Private original recordings and teacher-approved, sample-bounded excerpts."""
import io
import math
import re
import secrets
import wave

from fastapi import HTTPException, Response
from fastapi.responses import StreamingResponse
from sqlalchemy import select

from .db import Recording, Lesson, VoiceTake
from . import knowledge

RATE = 16000


def frame_count(audio):
    try:
        with wave.open(io.BytesIO(audio)) as stream:
            if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate()) != (1,2,RATE):
                return 0
            count = stream.getnframes()
            return count if len(stream.readframes(count))==2*count else 0
    except (wave.Error, EOFError):
        return 0


def original(recording, text):
    words = getattr(text,"words",None)
    if not words or recording.takes or recording.mime!="audio/wav":
        return
    frames = frame_count(recording.audio)
    if frames:
        recording.takes.append(VoiceTake(turn=0, transcript=str(text), words=words, frames=frames))


def stage(db, owner, session_id, index, audio, text):
    recording = db.get(Recording,session_id,with_for_update=True)
    if not recording or recording.owner!=owner:
        raise HTTPException(404, "Recording not found.")
    draft = recording.draft or {}
    if (not draft.get("follow_up") or index!=len(draft.get("interview",[]))
            or db.scalar(select(Lesson.id).where(Lesson.recording_id==session_id))):
        raise HTTPException(409,"Interview changed. Reopen the recording.")
    frames = frame_count(audio)
    if not frames or frames>60*RATE:
        raise HTTPException(422,"Record up to 60 seconds of mono 16 kHz WAV.")
    take = next((t for t in recording.takes if t.turn==index+1),None)
    if not take:
        take = VoiceTake(turn=index+1)
        recording.takes.append(take)
    take.audio, take.frames, take.transcript = audio, frames, str(text)
    take.words = getattr(text,"words",[])
    take.pending = secrets.token_hex(16)
    db.commit()
    return take.pending


def attach(recording, index, token):
    take = next((t for t in recording.takes if t.turn==index+1),None)
    if token:
        if not take or token!=take.pending:
            raise HTTPException(409,"This answer was replaced. Reopen the interview.")
        take.pending = None
    elif take:
        recording.takes.remove(take)


def aligned(take):
    # Fail closed on missing/reordered words. Character indices refer to the
    # unchanged transcript, never the translation or an edited answer.
    cursor = 0
    result = []
    for word in take.words:
        if not isinstance(word,dict) or not isinstance(word.get("text"),str):
            return []
        value = word["text"].strip()
        if not value:
            return []
        pos = take.transcript.find(value,cursor)
        if pos<0 or take.transcript[cursor:pos].strip():
            return []
        cursor = pos+len(value)
        result.append((pos,cursor,word.get("start"),word.get("end")))
    return result if not take.transcript[cursor:].strip() else []


def bounds(words, start, end, frames):
    matches = [row for row in words if row[0]<end and row[1]>start]
    if not matches or matches[0][0]!=start:
        return None
    last = 0
    for _,_,a,b in matches:
        if not all(isinstance(n,(float,int)) and math.isfinite(n) for n in (a,b)):
            return None
        if not 0<=a<b or a+0.002<last:
            return None
        last = b
    left = round(matches[0][2]*RATE)
    right = round(last*RATE)
    if 0<=left<right<=frames+16:
        return left,min(right,frames)


def previews(recording):
    draft = recording.draft or {}
    turns = draft.get("interview",[])
    texts = knowledge.statements(recording.transcript,turns)
    refs = dict(draft.get("trace",{}))
    for i, turn in enumerate(turns):
        refs[f"interview.{i}"] = dict(turn=i+1,start=0,end=len(turn["answer"]),quote=turn["answer"])
    out = {}
    for take in recording.takes:
        if take.pending or take.turn>=len(texts) or take.transcript!=texts[take.turn]:
            continue
        words = aligned(take)
        for key, ref in refs.items():
            if ref.get("turn")!=take.turn:
                continue
            a,b = ref["start"],ref["end"]
            # Omitted punctuation at the end of a quote is harmless. Never
            # include extra letters from a word extending beyond the quote.
            if b<len(take.transcript) and re.match(r"[\w\u0900-\u0d7f]",take.transcript[b]):
                continue
            span = bounds(words,a,b,take.frames)
            if not span:
                continue
            tail = next((y for x,y,_,_ in words if x<b<=y),None)
            if not tail or re.search(r"[\w\u0900-\u0d7f]",take.transcript[b:tail]):
                continue
            out[key] = dict(turn=take.turn, start=span[0], end=span[1], quote=ref["quote"])
    return out


def review(recording):
    if not recording.draft:
        return {}
    takes = [{"turn":t.turn,"duration":t.frames/RATE,"pending":t.pending,"text":t.transcript}
             for t in recording.takes if t.turn]
    return {"takes":takes,"previews":previews(recording)}


def approved(recording, sources, selected):
    clips = {}
    candidates = previews(recording)
    for key in set(selected):
        candidate = candidates.get(key)
        if not candidate:
            raise HTTPException(422,"Review this recording again before sharing audio.")
        for row in sources:
            # Selected notes and interview answers can be renumbered on publication.
            if (row.field.rsplit(".",1)[0]!=key.rsplit(".",1)[0]
                    or (not key.startswith(("knowledge.","interview.")) and row.field!=key)):
                continue
            if row.turn==candidate["turn"] and row.quote==candidate["quote"]:
                clips[row.field] = candidate
                break
        else:
            raise HTTPException(422,"Approve the matching text or uncheck its voice clip.")
    return clips


def respond(audio, mime="audio/wav"):
    headers={"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
    if len(audio) > 4_000_000:
        chunks = (audio[i:i+65536] for i in range(0, len(audio), 65536))
        return StreamingResponse(chunks, media_type=mime, headers=headers)
    return Response(audio,media_type=mime,headers=headers)


def excerpt(recording, clip):
    from .streaming import as_wav
    if not recording or not clip:
        raise HTTPException(404,"Clip unavailable.")
    take = next((t for t in recording.takes if t.turn==clip["turn"] and not t.pending),None)
    if not take or not 0<=clip["start"]<clip["end"]<=take.frames:
        raise HTTPException(404,"Clip unavailable.")
    audio = recording.audio if not take.turn else take.audio
    with wave.open(io.BytesIO(audio)) as stream:
        stream.setpos(clip["start"])
        return as_wav(stream.readframes(clip["end"]-clip["start"]))

