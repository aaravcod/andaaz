"""Authenticated 16 kHz mono PCM relay. Keep only finalized elder captures."""
import asyncio
import io
import json
import wave
from contextlib import suppress
from urllib.parse import urlencode

from fastapi import HTTPException, WebSocket, WebSocketDisconnect
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from websockets.asyncio.client import connect
from websockets.exceptions import WebSocketException

from . import auth, sarvam, voice
from .db import Recording
from .languages import input_locale, LANGUAGES, command

RATE = 16000
MAX_SECONDS = 300
MAX_PCM = RATE * 2 * MAX_SECONDS
ENDPOINT = "wss://api.sarvam.ai/speech-to-text-realtime/ws"


def as_wav(pcm):
    output = io.BytesIO()
    with wave.open(output, "wb") as stream:
        stream.setparams((1, 2, RATE, 0, "NONE", "not compressed"))
        stream.writeframes(pcm)
    return output.getvalue()


def identity(ws, capture, expected=None, audio=None, text=None, interview=None):
    # Don't hold a database connection while the user speaks.
    with Session(ws.app.state.engine, expire_on_commit=False) as db:
        user = auth.current(ws, db)
        if (capture and user.role != "elder") or (expected and user.id != expected):
            raise HTTPException(403)
        if audio is None:
            return user.id
        if interview:
            return voice.stage(db,user.id,*interview,as_wav(audio),text)
        recording = Recording(owner=user.id, mime="audio/wav", audio=as_wav(audio), transcript=text)
        voice.original(recording,text)
        db.add(recording)
        db.commit()
        return {"id": recording.id, "transcript": text, "draft": None}


def upstream(locale, detect=False):
    params = urlencode(dict(language_code=input_locale(locale, realtime=True, detect=detect),
                            mode="translit" if locale=="hinglish" else "transcribe",
                            model="saaras:v4", encoding="linear16", sample_rate=RATE,
                            timestamp_granularity="word",stream_type="fast", silence_duration_ms=650))
    return connect(ENDPOINT+"?"+params, additional_headers={"api-subscription-key":sarvam.api_key()},
                   open_timeout=12, close_timeout=2)


async def relay(ws, provider, audio):
    async def send():
        while True:
            packet = await asyncio.wait_for(ws.receive(), 15)
            if packet["type"]=="websocket.disconnect":
                raise WebSocketDisconnect()
            if packet.get("text")=="end" and audio:
                await provider.send('{"event":"end"}')
                return
            chunk = packet.get("bytes")
            if not chunk or len(chunk)%2 or len(chunk)>32000 or len(audio)+len(chunk)>MAX_PCM:
                raise ValueError("Invalid audio")
            audio.extend(chunk)
            await provider.send(chunk)

    async def read():
        parts = []
        words = []
        async for raw in provider:
            event = json.loads(raw)
            kind = event["event"]
            if kind=="error":
                raise ValueError("Provider error")
            if kind=="session.end":
                return sarvam.Transcript(" ".join(parts),words)
            if kind in ("transcript.partial", "transcript.final"):
                text = event["text"].strip()
                if text:
                    if kind=="transcript.final":
                        parts.append(text)
                        words.extend(event.get("words") or [])
                    await ws.send_json({"type":"segment" if kind=="transcript.final" else "partial",
                                        "text":text})
        raise ValueError("Truncated stream")

    sender = asyncio.create_task(send())
    receiver = asyncio.create_task(read())
    try:
        await asyncio.wait([sender, receiver], return_when=asyncio.FIRST_COMPLETED)
        if not sender.done():
            receiver.result()
            raise ValueError("Provider ended early")
        sender.result()
        return await asyncio.wait_for(receiver, 20)
    finally:
        sender.cancel()
        receiver.cancel()
        await asyncio.gather(sender, receiver, return_exceptions=True)


async def stream(ws: WebSocket, mode: str, locale: str = "en",
                 recording: int | None = None, index: int = 0):
    scheme = "https" if ws.url.scheme=="wss" else "http"
    if (ws.headers.get("origin") != scheme+"://"+ws.headers.get("host","")
            or locale not in LANGUAGES or mode not in ("capture", "turn", "record")):
        await ws.close(code=1008)
        return
    interview = (recording,index) if mode=="turn" and recording is not None else None
    capture = mode!="turn" or bool(interview)
    try:
        owner = await run_in_threadpool(identity, ws, capture)
    except HTTPException:
        await ws.close(code=1008)
        return
    await ws.accept()
    audio = bytearray()
    try:
        if not sarvam.configured():
            raise ValueError("No key")
        async with asyncio.timeout(MAX_SECONDS+45):
            async with upstream(locale, detect=ws.query_params.get("detect")=="1") as provider:
                text = await relay(ws, provider, audio)
        if not text:
            raise ValueError("No speech")
        action = command(text) if mode!="record" else None
        result = {"type":"done","text":text,"command":action}
        saved = await run_in_threadpool(identity, ws, capture, owner,
                                        audio if capture and not action else None, text, interview)
        if capture and not action:
            result["take" if interview else "session"] = saved
        await ws.send_json(result)
        await ws.close()
    except WebSocketDisconnect:
        return
    except (HTTPException, WebSocketException, OSError, TimeoutError, ValueError, KeyError):
        with suppress(WebSocketDisconnect, RuntimeError):
            await ws.send_json({"type":"error"})
            await ws.close(code=1011)

