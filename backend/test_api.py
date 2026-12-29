import os
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from backend.main import app
from backend.db import connect
from backend.auth import attempts
from backend.create_admin import create_admin
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

HEADERS = {"X-Andaaza": "1"}
DRAFT = {"category":"Other", "title":"Fold paper", "steps":["Fold","Press","Open"]}


class ApiTests(unittest.TestCase):
    def setUp(self):
        attempts.clear()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        old_engine = app.state.engine
        self.addCleanup(setattr, app.state, "engine", old_engine)
        app.state.engine = connect(f"sqlite:///{Path(folder.name)/'test.db'}")
        self.a = self.enterContext(TestClient(app, headers=HEADERS))
        self.b = self.enterContext(TestClient(app, headers=HEADERS))
        self.c = self.enterContext(TestClient(app, headers=HEADERS))
        for client, role, name in [(self.a,'elder','Nila'),(self.b,'learner','Asha'),(self.c,'elder','Dev')]:
            self.assertEqual(client.get('/api/lessons').status_code,401)
            result=client.post('/api/auth/signup',json=dict(role=role,name=name,
                  email=name+'@example.com',password='a test phrase here'))
            self.assertEqual(result.status_code,201)
            self.assertEqual(result.json()['role'],role)
            self.assertEqual(len(client.get("/api/lessons").json()["lessons"]), 4)

    def test_multipart_five_minute_audio(self):
        from uuid import uuid4
        from backend.main import PART_SIZE
        from backend.streaming import as_wav, MAX_PCM
        wav = as_wav(bytes(MAX_PCM))
        token = str(uuid4())
        url = '/api/elder/uploads/'+token+'/'
        h = {'Content-Type':'audio/wav'}
        self.assertEqual(self.b.put(url+'0', headers=h, content=wav[:10]).status_code, 403)
        self.assertEqual(self.a.put(url+'0', headers=h, content=wav[:10]).status_code, 400)
        for offset in (0, PART_SIZE):
            self.a.put(url+str(offset), headers=h, content=wav[offset:offset+PART_SIZE]).raise_for_status()
        h.update({'X-Upload-Token':token, 'X-Upload-Size':str(len(wav))})
        tail = wav[2*PART_SIZE:]
        def finish(client):
            return client.post('/api/elder/sessions', headers=h, content=tail)
        self.assertEqual(finish(self.c).status_code,409)
        session = finish(self.a).raise_for_status().json()
        self.assertEqual(finish(self.a).status_code,409)
        audio = f"/api/elder/sessions/{session['id']}/audio"
        self.assertEqual(self.b.get(audio).status_code,404)
        self.assertEqual(self.a.get(audio).content, wav)

    def admin(self):
        client = self.enterContext(TestClient(app, headers=HEADERS))
        auth = dict(email="admin@example.com", password="testing accounts only")
        with Session(app.state.engine) as db:
            create_admin(db, **auth)
        client.post("/api/auth/login", json=auth).raise_for_status()
        return client

    def test_admin_access(self):
        anon = self.enterContext(TestClient(app, headers=HEADERS))
        credentials = dict(email="Nila@example.com", password="testing accounts only")
        self.assertEqual(anon.post("/api/auth/signup", json=dict(credentials, role="admin", name="X")).status_code, 422)
        with self.assertRaises(IntegrityError), Session(app.state.engine) as db:
            create_admin(db, **credentials)
        for path in ("dashboard", "sessions", "sessions/1", "lessons/1", "questions", "feedback"):
            for client, code in ((anon,401), (self.a,403), (self.b,403)):
                self.assertEqual(client.get("/api/admin/"+path).status_code,code)
        self.assertEqual(self.b.put("/api/admin/questions/1",json={"priority":True}).status_code,403)

    def test_review_permissions(self):
        admin = self.admin()
        url = self.upload()
        review = url.replace("elder","admin")
        with patch("backend.sarvam.generate", return_value=("Private transcript", dict(DRAFT, shared=True))):
            self.a.post(url+"/process").raise_for_status()
        self.assertEqual(admin.get(review).status_code,404)
        self.assertNotIn("Fold",admin.get("/api/admin/sessions").text)
        self.assertEqual(self.c.patch(url+"/review",json={"shared":True}).status_code,404)
        for enabled in (True, False, True):
            self.a.patch(url+"/review", json={"shared":enabled}).raise_for_status()
            self.assertEqual(admin.get(url+"/audio").status_code,200 if enabled else 404)
            self.assertEqual(self.b.get(url+"/audio").status_code,404)
            self.assertEqual(admin.get(review).status_code,200 if enabled else 404)
            if enabled:
                self.assertEqual(admin.get(review).json()["transcript"], "Private transcript")
        self.a.post(url+"/publish",json=DRAFT).raise_for_status()
        self.assertEqual(admin.get(review).status_code,404)
        item = admin.get("/api/admin/lessons/5").json()
        self.assertNotIn("transcript",item)
        self.assertEqual(item["sources"][0]["text"],"Fold")

    def test_analytics(self):
        admin = self.admin()
        url = "/api/lessons/5"
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        for step in (0,1,3,3):
            self.b.patch(url+"/learning",json={"step":step,"saved":True}).raise_for_status()
        for rating in (0,6,True):
            self.assertEqual(self.b.post(url+"/feedback",json={"rating":rating}).status_code,422)
        for rating in (3,5):
            self.b.post(url+"/feedback",json={"rating":rating,"comment":"Clear"}).raise_for_status()
        self.assertEqual(self.b.get(url+"/feedback").json()["rating"],5)
        self.assertEqual(self.a.post(url+"/feedback",json={"rating":2}).status_code,403)
        rows = admin.get("/api/admin/feedback").json()
        self.assertEqual(len(rows),1)
        self.assertNotIn("learner",rows[0])
        for question in ("Private text","Another"):
            self.b.post(url+"/questions",json={"text":question}).raise_for_status()
        path = "/api/admin/questions"
        self.assertNotIn("Private text",admin.get(path).text)
        for flag in (True,False,True):
            admin.put(path+"/1", json={"priority":flag}).raise_for_status()
            self.assertEqual(self.a.get("/api/elder/questions").json()[0]["id"],1 if flag else 2)
        self.a.post("/api/elder/questions/1/answer",json={"text":"OK"}).raise_for_status()
        self.assertEqual(admin.put(path+"/1",json={"priority":True}).status_code,404)
        stats=admin.get("/api/admin/dashboard?days=30").json()
        self.assertEqual([stats[k] for k in ("learners","elders","sessions","pending","answered")],[1,2,1,1,1])
        self.assertEqual(len(stats["activity"]),30)
        self.assertEqual([stats["activity"][-1][k] for k in ("started","completed","published","asked","answered")],[1,1,1,2,1])
        self.assertEqual([stats["lessons"][0][k] for k in ("starts","completed","saved","ratings","average")],[1,1,1,1,5])
        self.assertEqual(admin.get("/api/admin/dashboard?days=999").status_code,422)

    def test_long_capture(self):
        from backend.streaming import MAX_PCM, as_wav
        from backend.sarvam import transcribe
        raw=b"\x11\x01"*(MAX_PCM//2)
        wav=as_wav(raw)
        headers={"Content-Type":"audio/wav"}
        url="/api/elder/sessions"
        self.assertEqual(self.a.post(url,headers=headers,content=wav+b"xx").status_code,413)
        clip=self.a.post(url,headers=headers,content=wav).raise_for_status().json()
        self.assertEqual(self.a.get(url+"/"+str(clip["id"])+"/audio").content,wav)
        with patch("backend.sarvam.transcribe_clip",return_value="part") as stt:
            transcript=transcribe(wav,"audio/wav")
            self.assertEqual(len(transcript.split()),stt.call_count)
            self.assertTrue(all(len(call.args[0])<=32000*28+44 for call in stt.call_args_list))
            self.assertEqual(b"".join(call.args[0][44:] for call in stt.call_args_list),raw)

    def test_socket_permissions(self):
        from starlette.websockets import WebSocketDisconnect
        anon=self.enterContext(TestClient(app,headers=HEADERS))
        for client,origin,mode in [(anon,"testserver","turn"),(self.a,"other","record"),
                                   (self.b,"testserver","record"),(self.b,"testserver","capture")]:
            with self.assertRaises(WebSocketDisconnect):
                with client.websocket_connect("/api/voice/"+mode,headers={"Origin":"http://"+origin}):
                    self.fail("Voice connection should have been rejected")

    @patch.dict(os.environ,SARVAM_API_KEY="test-only")
    def test_socket_transcript(self):
        import asyncio
        import threading
        disconnected=threading.Event()
        from contextlib import asynccontextmanager
        @asynccontextmanager
        async def fake(locale, detect=False):
            class Provider:
                def __init__(self):
                    self.queue=asyncio.Queue()
                async def send(self,data):
                    if isinstance(data,bytes):
                        self.queue.put_nowait('{"event":"transcript.partial","text":"Fold"}')
                    else:
                        self.queue.put_nowait('{"event":"transcript.final","text":"Fold the paper."}')
                        self.queue.put_nowait('{"event":"session.end"}')
                async def __aiter__(self):
                    while True:
                        yield await self.queue.get()
            try:
                yield Provider()
            finally:
                disconnected.set()
        with patch("backend.streaming.upstream",fake):
            for client,mode in [(self.a,"record"),(self.b,"turn"),(self.a,"capture")]:
                with client.websocket_connect("/api/voice/"+mode,headers={"origin":"http://testserver"}) as ws:
                    ws.send_bytes(bytes(3200))
                    self.assertEqual(ws.receive_json()["type"],"partial")
                    if mode=="capture":
                        ws.close()
                        self.assertTrue(disconnected.wait(3))
                        continue
                    ws.send_text("end")
                    self.assertEqual(ws.receive_json()["type"],"segment")
                    result=ws.receive_json()
                    self.assertEqual(result["text"],"Fold the paper.")
                    self.assertEqual("session" in result,mode=="record")
                    self.assertEqual(ws.receive()["type"],"websocket.close")
                    disconnected.clear()
        self.assertEqual(len(self.a.get("/api/elder/sessions").json()),1)

    def test_original_voice(self):
        from backend import sarvam
        from backend.streaming import as_wav
        from backend.db import VoiceTake
        from starlette.testclient import TestClient
        import json
        url=self.upload()
        with patch("backend.sarvam.generate",return_value=("Fold press open",dict(DRAFT,follow_up="How?"))):
            self.a.post(url+"/process").raise_for_status()
        words=[dict(text=value,start=i/4,end=(i+1)/4) for i,value in enumerate(["Private.","Press","lightly.","Secret."])]
        speech=sarvam.Transcript("Private. Press lightly. Secret.",words)
        raw=b"".join(bytes([i,0])*4000 for i in range(4))
        headers={"Content-Type":"audio/wav","X-Interview-Session":"1","X-Interview-Index":"0"}
        with patch("backend.sarvam.transcribe",return_value=speech):
            def dictate(client):
                return client.post("/api/transcribe",content=as_wav(raw),headers=headers)
            self.assertEqual(dictate(self.c).status_code,404)
            self.assertEqual(dictate(self.b).status_code,403)
            old=dictate(self.a).json()["take"]
            token=dictate(self.a).json()["take"]
        turn=dict(index=0,answer=str(speech),finish=True,take=old)
        self.assertEqual(self.a.post(url+"/interview",json=turn).status_code,409)
        exercise=dict(situation="What next?",correct="Press",alternative="Skip",explanation="Press lightly.")
        with patch("backend.sarvam.chat",return_value=json.dumps(dict(DRAFT,practice=exercise))):
            saved=self.a.post(url+"/interview",json=dict(turn,take=token)).raise_for_status().json()
        field="practice.explanation"
        self.assertEqual(saved["previews"][field]["turn"],1)
        expected=as_wav(raw[8000:24000])
        self.assertEqual(self.a.get(url+"/preview/"+field).content,expected)
        self.assertEqual(self.c.get(url+"/takes/1").status_code,404)
        self.assertEqual(self.c.get(url+"/preview/"+field).status_code,404)
        self.assertEqual(self.a.get(url+"/takes/1").content,as_wav(raw))
        publish=dict(DRAFT,practice=exercise,allow_excerpts=True,voice_clips=[field])
        for change in (dict(voice_clips=["forged"]),dict(allow_excerpts=False),
                       dict(practice=dict(exercise,explanation="Other"))):
            self.assertEqual(self.a.post(url+"/publish",json={**publish,**change}).status_code,422)
        lesson=self.a.post(url+"/publish",json=publish).raise_for_status().json()
        self.assertNotIn("Private.",str(lesson))
        self.assertNotIn("Secret.",str(lesson))
        path="/api/lessons/5/clips/"
        self.assertEqual(self.b.get(path+field+"?start=0&end=16000").content,expected)
        self.assertEqual(self.b.get(path+"interview.0").status_code,404)
        self.assertEqual(self.b.get(path+"practice.correct").status_code,404)
        self.assertEqual(TestClient(app).get(path+field).status_code,401)
        with Session(app.state.engine) as db:
            self.assertEqual(db.get(VoiceTake,(1,1)).words,words)

    def test_voice_alignment(self):
        from backend.voice import aligned,bounds
        from backend.db import VoiceTake
        words=[dict(text="मिट्टी",start=0,end=.25),dict(text="नम",start=.26,end=.45)]
        take=VoiceTake(transcript="मिट्टी नम",words=words)
        self.assertEqual(bounds(aligned(take),0,len(take.transcript),16000),(0,7200))
        words[1]["start"]=None
        self.assertIsNone(bounds(aligned(take),0,len(take.transcript),16000))
        take.transcript="मिट्टी नहीं नम"
        self.assertEqual(aligned(take),[])

    def test_learning_path(self):
        path="/api/learning-path"
        choice="/api/lessons/1/practice-choice"
        self.assertEqual(self.a.get(path).status_code,403)
        self.assertEqual(self.b.get(path).json()[0]["stage"],"start")
        self.b.patch("/api/lessons/1/learning",json={"step":3}).raise_for_status()
        self.assertEqual(self.b.get(path).json()[0]["stage"],"decide")
        for n,expected in enumerate(["signs","explain"]):
            self.b.post(choice,json={"version":1,"correct":bool(n)}).raise_for_status()
            next_step=self.b.get(path).json()[0]
            self.assertEqual(next_step["stage"],expected)
            self.assertEqual(next_step["attempts"],n+1)
        self.assertEqual(self.b.post(choice,json={"version":2,"correct":True}).status_code,409)
        with patch("backend.sarvam.evaluate",return_value={"verdict":"correct"}):
            self.b.post("/api/lessons/1/practice",json={"text":"Private answer"}).raise_for_status()
        self.assertEqual(self.b.get(path).json()[-1]["stage"],"mastered")
        from datetime import timedelta
        from backend.db import today
        with patch("backend.pathways.today",return_value=today()+timedelta(days=8)):
            self.assertEqual(self.b.get(path).json()[0]["stage"],"review")

    def test_learning(self):
        url = "/api/lessons/1"
        for change in ({"step":2}, {"saved":True}):
            self.assertEqual(self.b.patch(url+"/learning",json=change).status_code, 200)
        self.assertEqual(self.b.get(url).json()["step"], 2)
        self.assertTrue(self.b.get(url).json()["saved"])
        self.assertFalse(self.a.get(url).json()["saved"])
        self.assertIsNone(self.a.get(url).json()["step"])
        self.assertEqual(self.b.patch(url+"/learning", json={"step":4}).status_code,422)

    def upload(self):
        result = self.a.post("/api/elder/sessions",content=b"OggS"+bytes(40),
                             headers={"Content-Type":"audio/ogg"})
        self.assertEqual(result.status_code,201)
        return "/api/elder/sessions/"+str(result.json()["id"])

    @patch.dict(os.environ, SARVAM_API_KEY="")
    def test_publication(self):
        url = self.upload()
        self.assertEqual(self.b.get(url+"/audio").status_code,404)
        self.assertEqual(self.b.get("/api/elder/sessions").status_code,403)
        self.assertEqual(self.b.delete(url).status_code,403)
        self.assertEqual(self.a.post(url+"/process").status_code,503)
        data = dict(DRAFT, teacher="Forged name")
        self.assertEqual(self.b.post(url+"/publish",json=data).status_code,403)
        self.assertEqual(self.a.post(url+"/publish",json={}).status_code,422)
        self.assertEqual(self.a.post(url+"/publish",json=data).status_code,201)
        self.assertEqual(self.a.post(url+"/publish",json=data).status_code,409)
        self.assertEqual(self.b.get(url+"/audio").status_code,200)
        self.assertEqual(self.b.get("/api/lessons/5").json()["teacher"],"Nila")
        self.assertEqual(self.a.get("/api/elder/sessions").json(),[])

    @patch.dict(os.environ, SARVAM_API_KEY="test-placeholder")
    def test_draft(self):
        url = self.upload()
        import json
        with patch("backend.sarvam.httpx.Client") as factory:
            post = factory.return_value.__enter__.return_value.post
            request = httpx.Request("POST","https://example.org")
            post.side_effect = [
                httpx.Response(200, request=request, json={"transcript":"Fold press open"}),
                httpx.Response(200, request=request, json={"choices":[{"message":{"content":json.dumps(DRAFT)}}]})
            ]
            for _ in range(2):
                self.assertEqual(self.a.post(url+"/process").json()["draft"]["steps"], DRAFT["steps"])
            self.assertEqual(post.call_count,2)
        self.assertEqual(self.a.delete(url).status_code,204)
        self.assertEqual(self.a.get(url+"/audio").status_code,404)
        self.assertEqual(self.a.post("/api/elder/sessions",content=b"bad").status_code,415)


    def test_auth(self):
        auth = "/api/auth/"
        creds = {"email":"NILA@example.com","password":"a test phrase here"}
        old = self.a.cookies.get("andaaza_session")
        self.assertEqual(self.a.post(auth+"signup",json=dict(creds,name="Other",role="learner")).status_code,409)
        self.assertEqual(self.a.post(auth+"logout").status_code,204)
        self.assertEqual(self.a.get(auth+"me",headers={"Cookie":"andaaza_session="+old}).status_code,401)
        self.assertEqual(self.a.post(auth+"login",json=dict(creds,password="invalid password")).status_code,401)
        self.assertEqual(self.a.post(auth+"login",json=creds).json()["role"],"elder")
        self.assertNotEqual(old,self.a.cookies.get("andaaza_session"))
        self.assertEqual(self.a.patch("/api/lessons/1/learning",json={"saved":True}).status_code,403)
        self.assertEqual(self.b.post("/api/elder/sessions",content=b"x").status_code,403)
        self.assertEqual(self.a.post(auth+"logout",headers={"X-Andaaza":"0"}).status_code,403)
        self.assertNotIn("abc123",self.a.post(auth+"signup",json=dict(creds,password="abc123")).text)

    def test_announcements(self):
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        path="/api/lessons/5/questions"
        base="/api/announcements"
        for _ in range(2):
            self.b.post(path,json={"text":"Private question"}).raise_for_status()
        def claim():
            return self.a.post(base+"/claim").raise_for_status()
        self.assertEqual(claim().status_code,204)
        self.a.put(base,json={"enabled":True}).raise_for_status()
        batch=claim().json()
        self.assertEqual(batch["kind"],"questions")
        self.assertEqual(claim().status_code,204)
        body=dict(token=batch["token"],played=True)
        self.assertEqual(self.c.post(base+"/finish",json=body).status_code,409)
        self.a.post(base+"/finish",json=dict(body,played=False)).raise_for_status()
        batch=claim().json()
        self.assertEqual(self.a.post(base+"/finish",json=body).status_code,409)
        self.b.post(path,json={"text":"Another question"}).raise_for_status()
        self.a.post(base+"/finish",json=dict(token=batch["token"],played=True)).raise_for_status()
        self.assertEqual(claim().json()["kind"],"question")
        self.a.put(base,json={"enabled":False}).raise_for_status()
        self.assertEqual(claim().status_code,204)
        self.assertEqual(self.a.get("/api/notifications").json()["unread"],3)

    def test_announcement_audio(self):
        url="/api/announcements/audio/"
        with patch("backend.sarvam.speak",return_value=b"audio") as voice:
            self.assertEqual(self.a.post(url+"invalid").status_code,404)
            self.assertEqual(self.a.post(url+"voice").content,b"audio")
            self.assertEqual(self.b.post(url+"voice").headers["X-Narration-Cache"],"hit")
            voice.assert_called_once_with("Your teacher sent a voice reply.")
            self.b.post(url+"voice",headers={"X-Andaaza-Language":"hi"}).raise_for_status()
            self.assertEqual(voice.call_count,2)

    def test_request_driven_alerts(self):
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        with patch.object(app.state, "serverless", True), patch("backend.alerts.drain") as drain:
            q=self.b.post("/api/lessons/5/questions",json={"text":"When?"}).raise_for_status().json()
            self.a.post(f"/api/elder/questions/{q['id']}/answer",json={"text":"Now."}).raise_for_status()
            self.b.get("/api/notifications").raise_for_status()
            self.assertEqual(drain.call_count,3)

    def test_notifications(self):
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        path="/api/lessons/5/questions"
        feed="/api/notifications"
        first=self.b.post(path,json={"text":"When?"}).raise_for_status().json()
        snapshot=self.a.get(feed).json()
        self.assertEqual(snapshot["unread"],1)
        item=snapshot["items"][0]
        self.assertEqual(item["question_id"],first["id"])
        self.assertNotIn("learner",item)
        for other in (self.b,self.c):
            self.assertEqual(other.get(feed).json(),dict(items=[],unread=0))
            self.assertEqual(other.post(f"{feed}/{item['id']}/read").status_code,404)
        self.b.post(path,json={"text":"How?"}).raise_for_status()
        self.a.post(feed+"/read-all",json={"through":item["id"]}).raise_for_status()
        self.assertEqual(self.a.get(feed).json()["unread"],1)
        self.a.post("/api/elder/questions/2/answer",json={"text":"Press."}).raise_for_status()
        self.assertEqual(self.a.get(feed).json()["unread"],0)
        reply=self.b.get(feed).json()["items"][0]
        self.assertTrue(reply["answered"])
        self.assertEqual(reply["kind"],"reply")
        self.assertEqual(self.a.post("/api/elder/questions/2/answer",json={"text":"Again."}).status_code,404)
        self.assertEqual(self.b.get(feed).json()["unread"],1)
        for _ in range(2):
            self.b.post(f"{feed}/{reply['id']}/read").raise_for_status()
        self.assertEqual(self.b.get(feed).json()["unread"],0)

    def test_voice_replies(self):
        from backend.streaming import as_wav
        from backend.db import ReplyAudio
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        path="/api/lessons/5/questions"
        audio=as_wav(bytes(32000))
        def record(client,id=1):
            return client.post(f"/api/elder/questions/{id}/voice",content=audio,headers={"Content-Type":"audio/wav"})
        with patch("backend.sarvam.transcribe",return_value="Private draft") as stt:
            self.b.post(path,json={"text":"When?"}).raise_for_status()
            self.assertEqual(record(self.b).status_code,403)
            self.assertEqual(record(self.c).status_code,404)
            stt.assert_not_called()
            old=record(self.a).raise_for_status().json()
            url="/api/questions/1/voice"
            self.assertEqual(self.a.get(url).content,audio)
            for client in (self.b,self.c,self.admin()):
                self.assertEqual(client.get(url).status_code,404)
                self.assertNotIn("Private draft",client.get(path).text)
            base="/api/elder/questions/1"
            self.a.delete(base+"/voice/"+old["token"]).raise_for_status()
            self.assertEqual(self.a.get(url).status_code,404)
            note=record(self.a).json()
            body=dict(text="A correction",voice_token=old["token"],publish_voice=True)
            self.assertEqual(self.a.post(base+"/answer",json=body).status_code,409)
            self.a.post(base+"/answer",json=dict(body,voice_token=note["token"],publish_voice=False)).raise_for_status()
            self.assertEqual(self.b.get(url).status_code,404)
            with Session(app.state.engine) as db:
                self.assertIsNone(db.get(ReplyAudio,1))
            self.b.post(path,json={"text":"How?"}).raise_for_status()
            note=record(self.a,2).json()
            self.a.post("/api/elder/questions/2/answer",json=dict(body,voice_token=note["token"])).raise_for_status()
            self.assertEqual(self.b.get("/api/questions/2/voice").content,audio)
            self.assertEqual(record(self.a,2).status_code,404)
            self.assertTrue(self.b.get(path).json()["questions"][1]["voice"])
            self.assertNotIn("Private draft",self.b.get(path).text)
            self.assertEqual(TestClient(app).get("/api/questions/2/voice").status_code,401)

    def test_older_reply_retrieval(self):
        from backend.db import Lesson
        from backend.main import evidence_for
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        for i in range(15):
            text="When do I crease paper?" if i==1 else "Other question "+str(i)
            self.b.post("/api/lessons/5/questions",json={"text":text}).raise_for_status()
        for i in [*range(2,16),1]:
            self.a.post(f"/api/elder/questions/{i}/answer",json={"text":f"Reply {i}"}).raise_for_status()
        with Session(app.state.engine) as db:
            sources=evidence_for(db.get(Lesson,5),db,"When do I crease paper?")
            self.assertEqual(sources[3]["text"],"Reply 1")
            self.assertIn("Reply 2",[s["text"] for s in sources])

    def test_question(self):
        url=self.upload()
        self.assertEqual(self.c.get(url+"/audio").status_code,404)
        self.assertEqual(self.c.post(url+"/publish",json=DRAFT).status_code,404)
        self.a.post(url+"/publish",json=DRAFT).raise_for_status()
        path="/api/lessons/5/questions"
        inbox="/api/elder/questions"
        self.b.post(path,json={"text":"When?"}).raise_for_status()
        self.assertEqual(self.c.get(inbox).json(),[])
        self.assertEqual(self.c.get(path).json()["questions"],[])
        self.assertEqual(self.a.get(inbox).json()[0]["question"],"When?")
        reply=inbox+"/1/answer"
        self.assertEqual(self.c.post(reply,json={"text":"Wrong"}).status_code,404)
        self.assertEqual(self.b.post(reply,json={"text":"Wrong"}).status_code,403)
        self.a.post(reply,json={"text":"When dry."}).raise_for_status()
        self.assertEqual(self.b.get(path).json()["questions"][0]["answer"],"When dry.")
        self.assertEqual(self.a.get(inbox).json(),[])

    def test_grounding(self):
        from backend.sarvam import grounded_draft
        import json
        raw = dict(DRAFT, cues={"touch":"soil feels damp","smell":"an earthy smell"})
        draft = grounded_draft(json.dumps(raw),"Stop when the soil feels damp.")
        self.assertEqual(draft["cues"],{"touch":"soil feels damp"})

    def test_interview_resume_and_approval(self):
        from backend import sarvam
        url = self.upload()
        initial = dict(DRAFT, follow_up="How do you know?", cues={})
        with patch.object(sarvam, "generate", return_value=("Fold the edges", initial)):
            self.a.post(url+"/process").raise_for_status()
        turn = dict(index=0, answer="When the edges feel smooth.")
        for client, status in [(self.b,403),(self.c,404)]:
            self.assertEqual(client.post(url+"/interview", json=turn).status_code,status)
        with patch.object(sarvam,"chat",return_value='{"question":"What if they catch?", "cues":{"touch":"feel smooth","smell":"spices"}}') as ai:
            response=self.a.post(url+"/interview",json=turn)
            response.raise_for_status()
            draft=response.json()["draft"]
            self.assertEqual(draft["cues"],{"touch":"feel smooth"})
            self.assertEqual(ai.call_args.args[1]["turns"][0]["answer"],turn["answer"])
            self.assertEqual(self.a.post(url+"/interview",json=turn).status_code,409)
            self.assertEqual(ai.call_count,1)
        self.assertEqual(self.a.get("/api/elder/sessions").json()[0]["draft"],draft)
        with patch.object(sarvam,"chat",return_value="invalid"):
            result=self.a.post(url+"/interview",json=dict(index=1,answer="Private answer",finish=True))
            self.assertTrue(result.json()["draft"]["needs_retry"])
        self.assertIsNone(result.json()["draft"]["follow_up"])
        published=self.a.post(url+"/publish",json=dict(DRAFT, interview=draft["interview"])).json()
        self.assertEqual(published["interview"],draft["interview"])
        self.assertNotIn("Private answer",str(published))
        self.assertEqual(self.a.post(url+"/interview",json=turn).status_code,409)

    def test_knowledge_sources(self):
        import json
        url = self.upload()
        transcript = "मिट्टी को दबाएँ। मिट्टी नम लगे तो रुकें।"
        answer = "Wait until dry. My private name is Dev."
        model = dict(DRAFT, steps=["मिट्टी को दबाएँ", "मिट्टी नम लगे तो रुकें", "invented"],
                     follow_up="When?", difficulty="Intermediate",
                     knowledge={"warnings":["invented"],"tips":["Wait until dry","invented"]},
                     gaps=["Private gap?"], cues={"touch":"नम लगे"})
        with patch("backend.sarvam.transcribe",return_value=transcript), patch("backend.sarvam.chat",return_value=json.dumps(model)):
            first=self.a.post(url+"/process").json()["draft"]
            self.assertEqual(first["knowledge"],{})
            self.assertEqual(first["steps"][2],"")
            self.assertEqual(self.c.post(url+"/extract").status_code,404)
            rebuilt=self.a.post(url+"/interview",json={"index":0,"answer":answer,"finish":True}).json()["draft"]
        self.assertEqual(rebuilt["knowledge"],{"tips":["Wait until dry"]})
        self.assertEqual(rebuilt["trace"]["knowledge.tips.0"]["turn"],1)
        data=dict(DRAFT,steps=[first["steps"][0],"Teacher correction","Finish"],selected=["tips.0"],
                  revision=1,trace={"steps.1":{"quote":"Forged"}})
        for payload,status in [(data,422),(dict(data,revision=0),409),(dict(data,selected=["tips.8"]),422)]:
            self.assertEqual(self.a.post(url+"/publish",json=payload).status_code,status)
        self.a.post(url+"/publish",json=dict(data,allow_excerpts=True)).raise_for_status()
        item=self.b.get("/api/lessons/5").json()
        self.assertEqual(item["trace"]["steps.1"],{"kind":"edit"})
        ref=item["trace"]["steps.0"]
        self.assertEqual(transcript[ref["start"]:ref["end"]],ref["quote"])
        self.assertNotIn("private",str(item).lower())
        self.assertNotIn("Forged",str(item))
        with patch("backend.sarvam.chat",return_value='{"supported":true,"sources":[4]}'):
            found=self.b.post("/api/lessons/5/companion",json={"text":"When?"}).json()
            self.assertEqual(found["sources"][0]["source"]["turn"],1)

    def test_companion_evidence(self):
        from backend import sarvam
        url=self.upload()
        path="/api/lessons/5"
        self.a.post(url+"/publish",json=DRAFT).raise_for_status()
        self.b.post(path+"/questions",json={"text":"Private question"}).raise_for_status()
        data={"text":"What should I do first?", "history":["Where to begin?"]}
        with patch.object(sarvam,"chat",return_value='{"supported":true,"sources":[1],"text":"fake"}') as ai:
            self.assertEqual(self.a.post(path+"/companion",json=data).status_code,403)
            found=self.b.post(path+"/companion",json=data).json()
            self.assertEqual(found["sources"],[{"id":1,"label":"Step 1","text":"Fold"}])
            self.assertNotIn("Private question",str(ai.call_args))
            self.assertEqual(ai.call_args.args[1]["previous_questions"],data["history"])
            for output in ['{"supported":true,"sources":[999]}','{"supported":false,"sources":[1]}']:
                ai.return_value=output
                self.assertEqual(self.b.post(path+"/companion",json=data).json(),
                                 {"supported":False,"sources":[]})
            ai.return_value='invalid'
            self.assertEqual(self.b.post(path+"/companion",json=data).status_code,502)
            self.assertEqual(len(self.a.get("/api/elder/questions").json()),1)

    def test_published_narration(self):
        from backend.db import LessonAudio
        from backend import sarvam
        from sqlalchemy import select
        from fastapi import HTTPException
        url="/api/speech"
        self.a.post(self.upload()+"/publish",json=DRAFT).raise_for_status()
        body={"lesson_id":5,"text":"Fold"}
        self.assertEqual(TestClient(app,headers=HEADERS).post(url,json=body).status_code,401)
        with patch.object(sarvam,"speak",side_effect=HTTPException(502,"Failed")):
            self.assertEqual(self.b.post(url,json=body).status_code,502)
        with patch.object(sarvam,"speak",return_value=b"sample") as speak:
            def cached(client,data,locale="en"):
                return client.post(url,json=data,headers={"X-Andaaza-Language":locale}).raise_for_status().headers["X-Narration-Cache"]
            self.assertEqual(cached(self.b,body),"miss")
            self.assertEqual(cached(self.a,body),"hit")
            self.assertEqual(speak.call_count,1)
            self.assertEqual(cached(self.a,body,"hi"),"miss")
            self.assertEqual(cached(self.b,body,"hinglish"),"miss")
            self.assertEqual(cached(self.b,dict(body,text="Private notes")),"private")
            self.assertEqual(cached(self.a,{"text":"Fold"}),"private")
            self.b.post("/api/lessons/5/questions",json={"text":"My private question"}).raise_for_status()
            question=dict(body,text="My private question")
            self.assertEqual(cached(self.a,question),"private")
            self.a.post("/api/elder/questions/1/answer",json={"text":"After folding."}).raise_for_status()
            self.assertEqual(cached(self.b,question),"miss")
            self.assertEqual(cached(self.b,question),"hit")
            with Session(app.state.engine) as db:
                self.assertEqual(len(db.scalars(select(LessonAudio)).all()),4)

    def test_speech(self):
        import base64
        from backend import sarvam
        with patch.object(sarvam,"request_sarvam") as call:
            call.return_value={"audios":[base64.b64encode(b"RIFF1234WAVEcontent").decode()]}
            result=self.a.post("/api/speech",json={"text":"How did you know?"})
            self.assertEqual(result.headers["content-type"],"audio/wav")
            self.assertEqual(result.content,b"RIFF1234WAVEcontent")
            call.return_value={"audios":["invalid"]}
            self.assertEqual(self.b.post("/api/speech",json={"text":"test"}).status_code,502)

    def test_followup_quote_must_match_both_turns(self):
        import json
        from backend import sarvam
        from backend.practice import DEMOS
        practice=DEMOS["The art of bhunao"]["practice"]
        previous="I would keep stirring and wait."
        current="Because the raw smell needs to change to a toasted aroma."
        joined=f"{previous} {current}"
        with patch.object(sarvam,"chat") as chat:
            for quote,reason,verdict in [
                (joined,"raw smell needs to change","correct"),
                (joined,"invented reason","unclear"),
                (joined,"keep stirring","unclear"),
                (previous,"raw smell","correct"),
                (previous.rstrip("."),"raw smell","correct"),
                (previous,"stirring and wait","unclear"),
                (previous,"invented reason","unclear"),
                ("A different decision. "+current,"raw smell","unclear"),
            ]:
                chat.return_value=json.dumps(dict(action="matches",reason="matches",
                                                   quote=quote,reason_quote=reason))
                result=sarvam.evaluate(practice,current,previous)
                self.assertEqual(result["verdict"],verdict)
                self.assertEqual(result["quote"],reason if verdict=="correct" else "")

    def test_practice(self):
        import json
        from backend import sarvam
        path="/api/lessons/1/practice"
        self.assertEqual(self.a.post(path,json={"text":"answer"}).status_code,403)
        self.assertEqual(self.b.post(path,json={"text":"  "}).status_code,422)
        self.assertEqual(self.b.post("/api/lessons/999/practice",json={"text":"answer"}).status_code,404)
        with patch.object(sarvam,"chat") as chat:
            for action,reason,quote,expected in [
                ("matches","matches","stir","correct"),
                ("matches","missing","stir","partial"),
                ("missing","matches","stir","partial"),
                ("conflicts","matches","stir","incorrect"),
                ("matches","conflicts","stir","incorrect"),
                ("unsupported","unsupported","","unclear"),
                ("matches","matches","invented words","unclear")]:
                chat.return_value=json.dumps(dict(action=action,reason=reason,quote=quote,reason_quote="smells raw"))
                data=self.b.post(path,json={"text":"I stir because it smells raw","previous":"I wait","correct":"made up"}).json()
                self.assertEqual(data["verdict"],expected)
                self.assertNotIn("made up",str(chat.call_args))
                self.assertEqual(chat.call_args.args[1]["previous_partial_answer"],"I wait")
                self.assertIn("toasted",data["explanation"])
            chat.return_value=json.dumps(dict(action="matches",reason="matches",quote="stir",reason_quote="smells raw"))
            self.assertEqual(self.b.post(path,json={"text":"I stir"}).json()["verdict"],"partial")
            chat.return_value='{"verdict":"correct"}'
            self.assertEqual(self.b.post(path,json={"text":"I stir"}).status_code,502)

    def test_hands_free_start(self):
        from backend import sarvam
        def submit(client):
            return client.post("/api/elder/voice-start",content=b"OggS"+bytes(40),
                               headers={"Content-Type":"audio/ogg"})
        with patch.object(sarvam,"transcribe",side_effect=["Stop conversation.","Fold the paper."]) as stt:
            self.assertEqual(submit(self.b).status_code,403)
            self.assertNotIn("session",submit(self.a).json())
            self.assertEqual(self.a.get("/api/elder/sessions").json(),[])
            clip=submit(self.a).json()["session"]
            self.assertEqual(clip["transcript"],"Fold the paper.")
            with patch.object(sarvam,"chat",return_value='{"category":"Other","title":"Fold","steps":["A","B","C"]}'):
                self.a.post("/api/elder/sessions/"+str(clip["id"])+"/process").raise_for_status()
            self.assertEqual(stt.call_count,2)

    def test_locales(self):
        import json
        from backend.languages import command
        for word, action in [('रुको।','pause'), ('Dobara bolo!', 'repeat'), ('Band karo.', 'stop'),
                             ('மீண்டும் சொல்லுங்கள்.', 'repeat'), ('காத்திருங்கள்', 'pause'), ('நிறுத்துங்கள்', 'stop'),
                             ('আবার বলুন।', 'repeat'), ('একটু থামুন', 'pause'), ('বন্ধ করুন', 'stop')]:
            self.assertEqual(command(word),action)
        url = '/api/lessons/1'
        for lang,mode,code,title,pause in [
            ('hi','transcribe','hi-IN','मसाला','रुको।'),
            ('hinglish','translit','hi-IN','Masala','ruko'),
            ('ta','transcribe','ta-IN','மசாலா','காத்திருங்கள்.'),
            ('bn','transcribe','bn-IN','মশলা','একটু থামুন।'),
            ('te','transcribe','te-IN','మసాలా','కాసేపు ఆగండి'),
            ('mr','transcribe','mr-IN','मसाला','थोडं थांबा'),
            ('gu','transcribe','gu-IN','મસાલો','થોડી વાર થોભો'),
            ('kn','transcribe','kn-IN','ಮಸಾಲೆ','ಸ್ವಲ್ಪ ಕಾಯಿರಿ'),
            ('ml','transcribe','ml-IN','മസാല','അൽപ്പം കാത്തിരിക്കൂ'),
            ('pa','transcribe','pa-IN','ਮਸਾਲਾ','ਥੋੜ੍ਹਾ ਰੁਕੋ'),
            ('or','transcribe','od-IN','ମସଲା','ଟିକେ ଅପେକ୍ଷା କରନ୍ତୁ'),
            ('as','transcribe','as-IN','মচলা','অলপ ৰওক'),
        ]:
            headers = {'X-Andaaza-Language':lang}
            item=self.b.get(url,headers=headers).json()
            self.assertIn(title,item['title'])
            with patch('backend.sarvam.httpx.Client') as factory:
                post=factory.return_value.__enter__.return_value.post
                post.return_value=httpx.Response(200,request=httpx.Request('POST','https://example.com'),
                                                json={'transcript':pause})
                with patch.dict(os.environ,SARVAM_API_KEY='placeholder'):
                    response=self.b.post('/api/transcribe',headers={**headers,'Content-Type':'audio/wav'},
                                         content=b'RIFF1234WAVE'+bytes(60))
                self.assertEqual(response.json()['command'],'pause')
                self.assertEqual(post.call_args.kwargs['data']['mode'],mode)
                self.assertEqual(post.call_args.kwargs['data']['language_code'],code)
            with patch('backend.sarvam.chat',return_value=json.dumps({'supported':True,'sources':[4]})):
                found=self.b.post(url+'/companion',json={'text':'smell?'},headers=headers).json()['sources'][0]
                self.assertEqual(found['translation'],item['cues']['smell'])
                self.assertEqual(found['text'],self.b.get(url).json()['cues']['smell'])
        self.assertEqual(self.b.get(url).json()['title'],'The art of bhunao')
        self.assertEqual(self.b.get(url,headers={'X-Andaaza-Language':'bad'}).status_code,400)

    def test_spoken_language_detection(self):
        from backend.languages import input_locale
        self.assertEqual(input_locale("or",realtime=True), "or-IN")
        self.assertEqual(input_locale("or",realtime=True,detect=True), "auto")
        with patch('backend.sarvam.httpx.Client') as factory, patch.dict(os.environ,SARVAM_API_KEY='test'):
            post=factory.return_value.__enter__.return_value.post
            post.return_value=httpx.Response(200,request=httpx.Request('POST','https://example.com'),
                                            json={'transcript':'ఆపండి'})
            for flag,expected in [('1','unknown'),('0','mr-IN')]:
                headers={'X-Andaaza-Language':'mr','X-Andaaza-Detect-Speech':flag,'Content-Type':'audio/wav'}
                reply=self.b.post('/api/transcribe',headers=headers,content=b'RIFF1234WAVE'+bytes(60))
                self.assertEqual(reply.json()['command'],'stop')
                self.assertEqual(post.call_args.kwargs['data']['language_code'],expected)

    def test_regional_strings_and_prompts(self):
        import json,re
        from backend.languages import LANGUAGES,command
        from backend.announcements import LINES
        from backend.alerts import ALERT_FOOTER,VERIFICATION
        phrases=json.loads((Path(__file__).parents[1]/'frontend/phrases.json').read_text(encoding='utf8'))
        for text in LINES.values():
            self.assertEqual(set(text),set(LANGUAGES))
        self.assertEqual(set(ALERT_FOOTER),set(LANGUAGES))
        for code in ('te','mr','gu','kn','ml','pa','or','as'):
            self.assertIn('{code}',VERIFICATION[code][1])
            for key,values in phrases.items():
                self.assertTrue(values.get(code), (key,code))
                self.assertEqual(re.findall(r'{[a-z]+}',key),re.findall(r'{[a-z]+}',values[code]))
            hint=phrases['Say “repeat”, “pause” or “stop”.'][code]
            self.assertEqual([command(w) for w in re.findall('“([^”]+)”',hint)],['repeat','pause','stop'])

    def test_assamese_narration(self):
        import base64
        from backend import sarvam
        with patch.object(sarvam,'request_sarvam') as call, patch.object(sarvam,'translate_text',return_value=('How?',)) as translate:
            call.return_value={'audios':[base64.b64encode(b'RIFF1234WAVEcontent').decode()]}
            self.b.post('/api/speech',headers={'X-Andaaza-Language':'as'},json={'text':'কেনেকৈ?'}).raise_for_status()
            translate.assert_called_once_with('en',('কেনেকৈ?',))
            self.assertEqual(call.call_args.args[1]['language_code'],'en-IN')
            self.assertEqual(call.call_args.args[1]['text'],'How?')

    def test_translation_keeps_original(self):
        from backend.languages import translations
        import json
        translations.cache_clear()
        self.addCleanup(translations.cache_clear)
        lesson=self.a.post(self.upload()+'/publish',json=DRAFT).json()
        path='/api/lessons/'+str(lesson['id'])
        values={'0':'कागज़','1':'मोड़ें','2':'दबाएँ','3':'खोलें'}
        with patch('backend.sarvam.chat',return_value=json.dumps(values)) as call:
            for i in range(2):
                translated=self.b.post(path+'/translate',headers={'X-Andaaza-Language':'hi'}).json()
                self.assertEqual(translated['steps'],list(values.values())[1:])
                self.assertEqual(translated['teacher'],lesson['teacher'])
            self.assertEqual(call.call_count,1)
        self.assertEqual(self.b.get(path).json()['steps'],DRAFT['steps'])

    def test_multilingual_draft(self):
        import json
        from backend import sarvam
        text="मिट्टी नम लगे तो पानी बंद करें।"
        for signs in [{"cues":{"touch":"मिट्टी नम लगे","smell":None,"sound":""}},
                      {"touch":"मिट्टी नम लगे","sight":"हरी पत्तियाँ"}]:
            result=sarvam.grounded_draft(json.dumps({**DRAFT,**signs}),text)
            self.assertEqual(result["cues"],{"touch":"मिट्टी नम लगे"})
        url=self.upload()
        with patch.object(sarvam,"transcribe",return_value=text), patch.object(sarvam,"chat") as chat:
            chat.side_effect=['{"steps":[]}',json.dumps(dict(DRAFT,follow_up="कैसे पता चला?"))]
            result=self.a.post(url+"/process",headers={"X-Andaaza-Language":"hi"})
            self.assertEqual(result.json()["draft"]["follow_up"],"कैसे पता चला?")
            self.assertIn("Devanagari",chat.call_args.args[0])

    def test_voice_language_header(self):
        import base64
        from backend import sarvam
        with patch.object(sarvam,"request_sarvam") as call:
            call.return_value={"audios":[base64.b64encode(b"RIFF1234WAVEcontent").decode()]}
            for code,text,lang in [('ta','எப்படித் தெரியும்?','ta-IN'),('bn','কীভাবে বুঝলেন?','bn-IN'),('hi','कैसे पता चला?','hi-IN'),('hinglish','Kaise pata chala?','hi-IN'),('en','How did you know?','en-IN')]:
                self.b.post('/api/speech',headers={'X-Andaaza-Language':code},json={'text':text}).raise_for_status()
                self.assertEqual(call.call_args.args[1]['language_code'],lang)
