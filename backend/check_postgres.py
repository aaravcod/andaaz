"""Run an account and Q&A check inside a PostgreSQL transaction that is rolled back."""
import secrets
import sys
import json
from contextlib import nullcontext
from unittest.mock import patch
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy import select

from .auth import database
from .db import Account, LoginSession, initialize
from .create_admin import create_admin
from .main import app


def stream_check(client, connection):
    import tempfile
    import time
    import wave
    from array import array
    from .smoke import speech_fixture
    from .streaming import RATE, as_wav

    with tempfile.TemporaryDirectory() as folder:
        path, _ = speech_fixture(folder)
        with wave.open(str(path)) as source:
            assert source.getsampwidth()==2 and source.getnchannels()==1
            rate = source.getframerate()
            samples = array("h",source.readframes(source.getnframes()))
    clip = array("h",(samples[i*rate//RATE] for i in range(len(samples)*RATE//rate))).tobytes()
    block = clip + bytes(32000)
    audio = block*(1+32*32000//len(block))
    def session(*args,**kwargs):
        return Session(connection, join_transaction_mode="create_savepoint", expire_on_commit=False)
    with patch("backend.streaming.Session",session):
        with client.websocket_connect("/api/voice/record?locale=en",headers={"origin":"http://testserver"}) as ws:
            for start in range(0,len(audio),3200):
                ws.send_bytes(audio[start:start+3200])
                time.sleep(.1)
            ws.send_text("end")
            events=[]
            while True:
                result=ws.receive_json()
                events.append(result["type"])
                assert result["type"]!="error"
                if result["type"]=="done":
                    break
    assert "partial" in events and events.count("segment")>=2
    saved=result["session"]
    assert "soil" in saved["transcript"].lower()
    assert client.get("/api/elder/sessions").json()[0]==saved
    assert client.get(f"/api/elder/sessions/{saved['id']}/audio").content==as_wav(audio)
    print("Stream duration",len(audio)/32000,"seconds. Partials",events.count("partial"),
          "segments",events.count("segment"),"PostgreSQL transcript and audio round-trip passed.")


def voice_check(client,learner):
    import tempfile
    import wave
    from array import array
    from .smoke import speech_fixture
    from .streaming import RATE, as_wav

    def sample(name):
        with tempfile.TemporaryDirectory() as folder:
            path,_ = speech_fixture(folder,name)
            with wave.open(str(path)) as src:
                rate = src.getframerate()
                samples = array("h",src.readframes(src.getnframes()))
        return as_wav(array("h",(samples[i*rate//RATE] for i in range(len(samples)*RATE//rate))).tobytes())

    headers={"Content-Type":"audio/wav"}
    initial, reply = sample("initial"),sample("reply")
    key = client.post("/api/elder/sessions",headers=headers,content=initial).raise_for_status().json()["id"]
    base = f"/api/elder/sessions/{key}"
    draft = client.post(base+"/process").raise_for_status().json()
    print("Opening timed fields",list(draft["previews"]))
    assert draft["previews"]
    take = client.post("/api/transcribe",headers={**headers,"X-Interview-Session":str(key),
                      "X-Interview-Index":"0"},content=reply).raise_for_status().json()
    text = take["text"]
    assert "thumb" in text.lower()
    start = text.lower().index("if ")
    quote = text[start:]
    practice=dict(situation="How do you know?",correct=quote,alternative="Keep watering",explanation=quote)
    # Use a fixed rubric to guarantee the test exercises an interview excerpt.
    rebuilt = dict(title="Soil",category="Gardening",steps=draft["draft"]["steps"],practice=practice)
    with patch("backend.sarvam.chat",return_value=json.dumps(rebuilt)):
        result=client.post(base+"/interview",json={"take":take["take"],"index":0,
                           "answer":text,"finish":True}).raise_for_status().json()
    field="practice.explanation"
    print("Answer timed fields",list(result["previews"]))
    meta=result["previews"][field]
    assert meta["turn"]==1 and meta["start"]>0
    expected=as_wav(reply[44+meta["start"]*2:44+meta["end"]*2])
    assert client.get(base+"/takes/1").content==reply
    assert client.get(base+"/preview/"+field).content==expected
    assert learner.get(base+"/preview/"+field).status_code==403
    payload=dict(rebuilt,steps=["Fill","Plant","Water"],allow_excerpts=True,voice_clips=[field])
    lesson=client.post(base+"/publish",json=payload).raise_for_status().json()
    path=f"/api/lessons/{lesson['id']}"
    assert learner.get(path+"/clips/"+field).content==expected
    assert learner.get(path+"/clips/practice.correct").status_code==404
    assert learner.get(base+"/takes/1").status_code==403
    assert learner.get(path).json()["clips"]=={field:meta}
    print("PostgreSQL approved feedback matches original PCM",meta["start"]/RATE,meta["end"]/RATE)


def narration_check(client,learner):
    from .streaming import as_wav
    import wave
    import io
    title="Narration "+secrets.token_hex(4)
    session=client.post("/api/elder/sessions",headers={"Content-Type":"audio/wav"},
                        content=as_wav(bytes(32000))).raise_for_status().json()
    item=client.post(f"/api/elder/sessions/{session['id']}/publish",json={
        "title":title,"category":"Other","steps":["Fold the paper gently.","कागज़ को धीरे से मोड़िए।",
                                                  "Paper ko dheere se fold karein."]}).raise_for_status().json()
    for locale,step in zip(("en","hi","hinglish"),item["steps"]):
        headers={"X-Andaaza-Language":locale}
        body={"lesson_id":item["id"],"text":step}
        first=learner.post("/api/speech",json=body,headers=headers).raise_for_status()
        assert first.headers["X-Narration-Cache"]=="miss"
        with wave.open(io.BytesIO(first.content)) as wav:
            assert wav.getnframes()>0
            print(locale,"Bulbul",round(wav.getnframes()/wav.getframerate(),2),"seconds")
        with patch("backend.sarvam.speak",side_effect=AssertionError("Unexpected second synthesis")):
            replay=client.post("/api/speech",json=body,headers=headers).raise_for_status()
        assert replay.headers["X-Narration-Cache"]=="hit" and replay.content==first.content
    print("PostgreSQL narration replay passed in all three languages.")


def notification_check(client, learner, path):
    import tempfile
    import wave
    from array import array
    from .smoke import speech_fixture
    from .streaming import RATE, as_wav
    with tempfile.TemporaryDirectory() as folder:
        file,_=speech_fixture(folder,"reply")
        with wave.open(str(file)) as src:
            rate=src.getframerate()
            samples=array("h",src.readframes(src.getnframes()))
    audio=as_wav(array("h",(samples[i*rate//RATE] for i in range(len(samples)*RATE//rate))).tobytes())
    feed="/api/notifications"
    before=learner.get(feed).json()["unread"]
    text="When should I stop watering the soil?"
    q=learner.post(path,json={"text":text}).raise_for_status().json()
    alert=client.get(feed).json()["items"][0]
    assert alert["question_id"]==q["id"] and not alert["seen"]
    key=str(q["id"])
    voice="/api/questions/"+key+"/voice"
    base="/api/elder/questions/"+key
    note=client.post(base+"/voice",content=audio,headers={"Content-Type":"audio/wav"}).raise_for_status().json()
    assert "thumb" in note["transcript"].lower()
    assert learner.get(voice).status_code==404 and client.get(voice).content==audio
    client.post(base+"/answer",json=dict(text=note["transcript"],voice_token=note["token"],publish_voice=True)).raise_for_status()
    assert client.get(feed).json()["unread"]==0
    alert=learner.get(feed).json()
    assert alert["unread"]==before+1 and alert["items"][0]["voice"]
    assert learner.get(voice).content==audio
    lesson=path.removesuffix("/questions")
    result=learner.post(lesson+"/companion",json={"text":"How do I know when to stop watering?"}).raise_for_status().json()
    assert any(s.get("voice_reply")==q["id"] and s["text"]==note["transcript"] for s in result["sources"])
    learner.post(feed+"/"+str(alert["items"][0]["id"])+"/read").raise_for_status()
    assert learner.get(feed).json()["unread"]==before
    print("Sarvam transcription and companion retrieval, PostgreSQL voice bytes, notifications and read state passed.")


def library_check(elder,learner,path):
    lesson=path.removesuffix("/questions")
    edit=lesson.replace("/api/","/api/elder/")
    initial=elder.get(lesson).raise_for_status().json()
    assert initial["editable"] and not learner.get(lesson).json()["editable"]
    assert learner.get(edit+"/history").status_code==403
    token="unpublished"+secrets.token_hex(6)
    pending=learner.post(path,json={"text":token}).raise_for_status().json()
    def find():
        return learner.get("/api/search",params={"q":token}).raise_for_status().json()
    assert not find()
    elder.post(f"/api/elder/questions/{pending['id']}/answer",json={"text":"Published answer"}).raise_for_status()
    assert find()[0]["id"]==initial["id"]
    learner.put(lesson+"/tip",json={"field":"steps.0","saved":True}).raise_for_status()
    assert {"id":initial["id"],"field":"steps.0"} in learner.get("/api/tips").json()
    token="changed"+secrets.token_hex(6)
    body={**initial,"version":1,"steps":[token,*initial["steps"][1:]]}
    elder.patch(edit,json=body).raise_for_status()
    assert elder.patch(edit,json=body).status_code==409
    assert find()[0]["field"]=="steps.0"
    changed=learner.get(lesson).json()
    assert changed["trace"]["steps.0"]["kind"]=="edit" and "steps.0" not in changed["clips"]
    assert elder.get(edit+"/history").json()["history"][0]["content"]["steps"]==initial["steps"]
    elder.post(edit+"/restore/1",json={"version":2}).raise_for_status()
    assert not find()
    assert learner.get(lesson).json()["trace"]==initial["trace"]
    print("PostgreSQL search, private questions, tip bookmarks, revisions, stale edit and source restoration passed.")


def announcement_check(elder,learner,path):
    import io
    import wave
    route="/api/announcements"
    for client in (elder,learner):
        items=client.get("/api/notifications").json()["items"]
        if items:
            client.post("/api/notifications/read-all",json={"through":max(i["id"] for i in items)}).raise_for_status()
        client.put(route,json={"enabled":True}).raise_for_status()
    q=learner.post(path,json={"text":"Test announcement?"}).raise_for_status().json()
    for client,kind in [(elder,"question"),(learner,"reply")]:
        if kind=="reply":
            elder.post(f"/api/elder/questions/{q['id']}/answer",json={"text":"Test reply"}).raise_for_status()
        before=client.get("/api/notifications").json()
        assert before["pending_voice"]
        claim=client.post(route+"/claim").raise_for_status().json()
        assert claim["kind"]==kind and client.post(route+"/claim").status_code==204
        for locale in ("en","hi","hinglish"):
            def get_audio():
                return client.post(route+"/audio/"+kind,headers={"X-Andaaza-Language":locale}).raise_for_status()
            audio=get_audio()
            with wave.open(io.BytesIO(audio.content)) as wav:
                assert wav.getnframes()>wav.getframerate()/2
            cached=get_audio()
            assert cached.headers["X-Narration-Cache"]=="hit" and cached.content==audio.content
            print(kind,locale,audio.headers["X-Narration-Cache"],"then cache hit")
        client.post(route+"/finish",json={"token":claim["token"],"played":True}).raise_for_status()
        after=client.get("/api/notifications").json()
        assert not after["pending_voice"] and after["unread"]==before["unread"]
        assert client.post(route+"/claim").status_code==204
    print("PostgreSQL announcement preferences, audio cache and playback receipts passed.")


def five_minute_check(client):
    from .streaming import MAX_PCM, as_wav
    wav = as_wav(bytes(MAX_PCM))
    path = "/api/elder/sessions"
    response = client.post(path, headers={"Content-Type":"audio/wav"},content=wav)
    key = response.raise_for_status().json()["id"]
    assert client.get(f"{path}/{key}/audio").content==wav
    print("Five-minute WAV PostgreSQL round-trip passed.")


def check():
    engine = app.state.engine
    assert engine.name == "postgresql"
    initialize(engine)
    with engine.connect() as connection:
        transaction = connection.begin()

        def override():
            with Session(connection, join_transaction_mode="create_savepoint",
                         expire_on_commit=False) as db:
                yield db

        app.dependency_overrides[database] = override
        suffix = secrets.token_hex(10)
        password = secrets.token_urlsafe(22)
        try:
            admin = TestClient(app, headers={"X-Andaaza":"1"})
            admin_email = f"admin-{suffix}@example.com"
            with Session(connection, join_transaction_mode="create_savepoint") as setup:
                create_admin(setup, admin_email, password)
            admin.post("/api/auth/login",json=dict(email=admin_email,password=password)).raise_for_status()
            before = admin.get("/api/admin/dashboard").raise_for_status().json()["activity"][-1]
            client = TestClient(app, headers={"X-Andaaza":"1"})
            for role in ("learner", "elder"):
                email = f"{role}-{suffix}@example.com"
                credentials = dict(email=email,password=password)
                client.post("/api/auth/signup", json=dict(credentials,role=role,name=role)).raise_for_status()
                stored = connection.scalar(select(Account.password_hash).where(Account.email == email))
                assert stored.startswith("$argon2id$")
                cookie = client.cookies.get("andaaza_session")
                assert not connection.scalar(select(LoginSession.digest).where(LoginSession.digest==cookie))
                client.post("/api/auth/logout").raise_for_status()
                assert client.get("/api/auth/me").status_code == 401
                assert client.post("/api/auth/login",json=credentials).json()["role"] == role
                assert client.get("/api/admin/dashboard").status_code == 403
                if role == "learner":
                    from .main import DEMO_LOCALES
                    for locale, lessons in DEMO_LOCALES.items():
                        sample=client.get("/api/lessons/1",headers={"X-Andaaza-Language":locale}).raise_for_status().json()
                        expected=lessons["The art of bhunao"]
                        for key in ("title","steps","practice","cues"):
                            assert sample[key]==expected[key], (locale,key)
                    print("PostgreSQL localized lessons passed for",len(DEMO_LOCALES),"translations.")
                    client.patch("/api/lessons/1/learning",json={"step":2}).raise_for_status()
                    assert client.get("/api/elder/sessions").status_code == 403
                    client.post("/api/auth/logout").raise_for_status()
                else:
                    with patch("backend.sarvam.transcribe",return_value="A private test recording"):
                        result = client.post("/api/elder/voice-start",content=b"OggS"+bytes(40),
                                         headers={"Content-Type":"audio/ogg"})
                    result.raise_for_status()
                    clip = result.json()["session"]["id"]
                    draft = dict(title="Example", category="Other", steps=["First","Second","Third"],
                                 follow_up="How do you know?")
                    transcript = "First fold the paper. Press the crease. Open the paper slowly."
                    with patch("backend.sarvam.generate", return_value=(transcript, draft)):
                        client.post(f"/api/elder/sessions/{clip}/process").raise_for_status()
                    review = f"/api/admin/sessions/{clip}"
                    assert admin.get(review).status_code == 404
                    client.patch(f"/api/elder/sessions/{clip}/review",json={"shared":True}).raise_for_status()
                    assert admin.get(review).json()["transcript"] == transcript
                    assert next(s for s in admin.get("/api/admin/sessions").json() if s["id"]==clip)["status"]=="Shared"
                    sample = dict(draft,steps=["fold the paper","Press the crease","Open the paper slowly"],
                                  knowledge={"tips":["I feel it."]})
                    with (nullcontext() if "--live" in sys.argv else patch("backend.sarvam.chat",return_value=json.dumps(sample))):
                        rebuilt = client.post(f"/api/elder/sessions/{clip}/interview",
                                json={"index":0,"answer":"I feel it.","finish":True}).raise_for_status().json()["draft"]
                    print("Extraction", rebuilt.get("revision"), sorted(rebuilt["trace"]))
                    assert rebuilt.get("revision")==1 and all(rebuilt["steps"])
                    interview = client.get("/api/elder/sessions").json()[0]["draft"]["interview"]
                    assert interview[0]["answer"] == "I feel it."
                    practice = dict(situation="How do you check?",correct="Touch it",alternative="Guess",explanation="Check the texture.")
                    published = client.post(f"/api/elder/sessions/{clip}/publish",json={
                        "title":"Test", "interview":interview,"practice":practice, "category":"Other", "steps":rebuilt["steps"],
                        "selected":[f"{k}.{i}" for k,v in rebuilt["knowledge"].items() for i in range(len(v))]})
                    published.raise_for_status()
                    path = "/api/lessons/"+str(published.json()["id"])+"/questions"
            learner = TestClient(app,headers={"X-Andaaza":"1"})
            learner.post("/api/auth/login",json={"email":f"learner-{suffix}@example.com",
                                                  "password":password}).raise_for_status()
            assert learner.get("/api/lessons/1").json()["step"]==2
            trace = learner.get(path.removesuffix("/questions")).json()["trace"]
            assert trace["interview.0"]["turn"]==1
            for i in range(3):
                ref=trace[f"steps.{i}"]
                assert [transcript,"I feel it."][ref["turn"]][ref["start"]:ref["end"]]==ref["quote"]
            with patch("backend.sarvam.chat",return_value='{"supported":true,"sources":[4]}'):
                match = learner.post(path.replace("/questions","/companion"),json={"text":"How?"}).json()
                assert match["sources"][0]["text"] == "I feel it."
            with patch("backend.sarvam.chat",return_value='{"action":"matches","reason":"matches","quote":"touch","reason_quote":"texture"}'):
                grade = learner.post(path.replace("/questions","/practice"),json={"text":"I touch it to check texture."}).json()
                assert grade["verdict"] == "correct" and grade["explanation"] == practice["explanation"]
            learner.post(path,json={"text":"What sign?"}).raise_for_status()
            q = client.get("/api/elder/questions").json()[0]
            admin.put(f"/api/admin/questions/{q['id']}",json={"priority":True}).raise_for_status()
            assert client.get("/api/elder/questions").json()[0]["priority"]
            client.post(f"/api/elder/questions/{q['id']}/answer",json={"text":"Texture"}).raise_for_status()
            assert learner.get(path).json()["questions"][0]["answer"]=="Texture"
            base = path.removesuffix("/questions")
            learner.patch(base+"/learning",json={"step":3,"saved":True}).raise_for_status()
            for rating in (2,4):
                learner.post(base+"/feedback",json={"rating":rating,"comment":suffix}).raise_for_status()
            assert [row["rating"] for row in admin.get("/api/admin/feedback").json() if row["comment"]==suffix]==[4]
            assert admin.get(review).status_code == 404
            sources = admin.get(base.replace("/api/","/api/admin/")).json()["sources"]
            assert any(row["text"]=="Texture" for row in sources)
            data = admin.get("/api/admin/dashboard?days=90").raise_for_status().json()
            lesson = next(row for row in data["lessons"] if row["recording"]==clip)
            assert [lesson[k] for k in ("saved","starts","completed","average","ratings")]==[1,1,1,4,1]
            assert len(data["activity"])==90
            for k in ("correct","supported","completed","asked","answered","published"):
                assert data["activity"][-1][k]==before.get(k,0)+1
            five_minute_check(client)
            if "--library" in sys.argv:
                library_check(client,learner,path)
            if "--announcements" in sys.argv:
                announcement_check(client,learner,path)
            if "--alerts" in sys.argv:
                from .alert_check import check as check_alerts
                check_alerts(client,learner,path,connection)
            if "--notifications" in sys.argv:
                notification_check(client, learner, path)
            if "--narration" in sys.argv:
                narration_check(client,learner)
            if "--voice" in sys.argv:
                voice_check(client,learner)
            if "--stream" in sys.argv:
                stream_check(client,connection)
            if "--library" in sys.argv:
                for account in (client,learner):
                    address=account.get("/api/auth/me").json()["email"]
                    recovery=account.post("/api/auth/recovery-key",json={"password":password}).raise_for_status().json()["key"]
                    changed={"email":address,"password":secrets.token_urlsafe(22)}
                    payload={**changed,"key":recovery}
                    account.post("/api/auth/reset",json=payload).raise_for_status()
                    assert account.get("/api/auth/me").status_code==401
                    assert account.post("/api/auth/reset",json=payload).status_code==400
                    account.post("/api/auth/login",json=changed).raise_for_status()
                print("Both roles passed PostgreSQL account recovery, key invalidation and login.")
        finally:
            transaction.rollback()
            app.dependency_overrides.pop(database)
        assert not connection.scalar(select(Account.id).where(Account.email==email))
        assert not connection.scalar(select(Account.id).where(Account.email==admin_email))
        print("PostgreSQL accounts, permissions, interview, practice, companion, Q&A priority, review, feedback and dashboard analytics passed. Test data rolled back.")


if __name__ == "__main__":
    check()
