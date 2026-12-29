"""Opt-in HTTPS staging smoke test. Leaves labelled synthetic demo data for testers."""
import base64
import json
import os
import secrets
import subprocess
import tempfile
import wave
from array import array
from contextlib import ExitStack
from urllib.parse import urlsplit

import httpx
from playwright.sync_api import sync_playwright, expect

from .stage_control import args,env,state,root
from .smoke import speech_fixture
from .streaming import as_wav

url=(state/"url.txt").read_text().strip()
env["STAGE_URL"]=url
assert url.startswith("https://") and urlsplit(url).hostname.endswith(".trycloudflare.com")
access=(state/"access.txt").read_text().strip()
credentials=state/"test-accounts.json"


def accounts():
    if not credentials.exists():
        users={role:{"email":role+"-"+secrets.token_hex(5)+"@example.com","password":secrets.token_urlsafe(24)}
               for role in ("elder","learner","admin")}
        with os.fdopen(os.open(credentials,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"w") as f:
            json.dump(users,f,indent=2)
    return json.loads(credentials.read_text())


def browser_test(user,full):
    with sync_playwright() as p:
        browser=p.chromium.launch(channel="chrome")
        page=browser.new_page(viewport={"width":390,"height":844})
        page.set_default_timeout(25000)
        page.goto(url)
        page.get_by_label("Staging passcode").fill(access)
        page.get_by_role("button",name="Continue to Andaaza").click()
        page.get_by_label("Email",exact=True).fill(user["email"])
        page.get_by_label("Password",exact=True).fill(user["password"])
        page.get_by_role("button",name="Log in",exact=True).click()
        expect(page.locator(".hero")).to_be_visible()
        assert page.evaluate("isSecureContext && document.documentElement.scrollWidth<=innerWidth")
        print("Chrome HTTPS staging gate, login, React and mobile layout passed.")
        if full:
            with tempfile.TemporaryDirectory() as folder:
                sample,_=speech_fixture(folder,"question")
                with wave.open(str(sample)) as audio:
                    rate=audio.getframerate()
                    raw=array("h",audio.readframes(audio.getnframes()))
                pcm=array("h",(raw[i*rate//16000] for i in range(len(raw)*16000//rate))).tobytes()
            result=page.evaluate("""encoded=>new Promise((resolve,reject)=>{
              const ws=new WebSocket('wss://'+location.host+'/api/voice/turn?locale=en')
              const data=Uint8Array.from(atob(encoded),c=>c.charCodeAt(0))
              const timeout=setTimeout(()=>{ws.close();reject(Error("Stream timed out"))},45000)
              ws.onopen=async()=>{
                for(let i=0;i<data.length&&ws.readyState===1;i+=3200){
                  ws.send(data.slice(i,i+3200))
                  await new Promise(r=>setTimeout(r,100))
                }
                if(ws.readyState===1)ws.send('end')
              }
              ws.onmessage=e=>{
                const msg=JSON.parse(e.data)
                if(msg.type==='done'){clearTimeout(timeout);resolve(msg.text)}
                if(msg.type==='error')reject(Error("Streaming error"))
              }
              ws.onclose=e=>reject(Error('Socket closed '+e.code))
            })""",base64.b64encode(pcm).decode())
            assert "soil" in result.lower() or "water" in result.lower()
            print("WSS through the public hostname and live Sarvam transcription passed.")
        browser.close()


def run(full):
    users=accounts()
    with ExitStack() as stack:
        sessions={}
        for role,user in users.items():
            c=stack.enter_context(httpx.Client(base_url=url,timeout=95,headers={"X-Andaaza":"1","Origin":url}))
            assert c.get("/api/health").status_code==403
            assert c.post("/stage-entry",data={"access":"invalid"}).status_code==403
            gate=c.post("/stage-entry",data={"access":access})
            assert gate.status_code==303,gate.status_code
            assert c.get("/api/health").json()["ready"]
            assert c.get("/api/lessons").status_code==401
            login=c.post("/api/auth/login",json=user)
            if login.status_code==401:
                if role=="admin":
                    program="""import json,sys
from backend.staging import app
from backend.create_admin import create_admin
from sqlalchemy.orm import Session
with Session(app.state.engine) as db:
    create_admin(db,**json.load(sys.stdin))
"""
                    subprocess.run([*args,"exec","-T","app","python","-c",program],
                                   cwd=root,env=env,input=json.dumps(user),text=True,check=True)
                    login=c.post("/api/auth/login",json=user)
                else:
                    login=c.post("/api/auth/signup",json={**user,"role":role,"name":"QA "+role})
            assert login.raise_for_status().json()["role"]==role
            assert all(cookie.secure for cookie in c.cookies.jar)
            assert c.get("/api/admin/dashboard").status_code==(200 if role=="admin" else 403)
            sessions[role]=c
        print("Staging gate, signed-out API restrictions, secure cookies and all three roles passed.")
        elder=sessions["elder"]
        learner=sessions["learner"]
        assert learner.get("/api/lessons").json()["sarvam"]
        browser_test(users["learner"],full)
        title="QA · Basil and damp soil"
        lessons=learner.get("/api/lessons").json()["lessons"]
        lesson=next((l for l in lessons if l["title"]==title and l["teacher"]=="QA elder"),None)
        if full and not lesson:
            with tempfile.TemporaryDirectory() as folder:
                audio=speech_fixture(folder,"initial")[0].read_bytes()
            record=elder.post("/api/elder/sessions",content=audio,headers={"Content-Type":"audio/wav"}).raise_for_status().json()
            path="/api/elder/sessions/"+str(record["id"])
            assert learner.get(path+"/audio").status_code==404
            draft=elder.post(path+"/process").raise_for_status().json()["draft"]
            assert all(draft["steps"]) and "soil" in str(draft["steps"]).lower()
            data=dict(title=title,category="Gardening",steps=draft["steps"],cues=draft["cues"])
            lesson=elder.post(path+"/publish",json=data).raise_for_status().json()
            assert learner.get(path+"/audio").content==audio
            print("Saaras, Sarvam extraction, private draft isolation, publication and original audio passed.")
        assert lesson
        base="/api/lessons/"+str(lesson["id"])
        assert learner.get(base).json()["title"]==title
        assert any(r["id"]==lesson["id"] for r in learner.get("/api/search",params={"q":"basil"}).json())
        if full:
            answer=learner.post(base+"/companion",json={"text":"When should I stop watering the soil?"}).raise_for_status().json()
            assert answer["supported"] and any("damp" in row["text"].lower() for row in answer["sources"])
            unknown=learner.post(base+"/companion",json={"text":"How many millilitres of water per pot?"}).raise_for_status().json()
            assert not unknown["supported"] and not unknown["sources"]
            payload={"lesson_id":lesson["id"],"text":lesson["steps"][0]}
            audio=learner.post("/api/speech",json=payload).raise_for_status().content
            replay=learner.post("/api/speech",json=payload).raise_for_status()
            assert audio.startswith(b"RIFF") and replay.content==audio and replay.headers["X-Narration-Cache"]=="hit"
            print("Grounded companion, Bulbul narration and PostgreSQL replay cache passed.")
            q=learner.post(base+"/questions",json={"text":"QA check: should I add fertilizer?"}).raise_for_status().json()
            assert any(r["question_id"]==q["id"] for r in elder.get("/api/notifications").json()["items"])
            elder.post("/api/elder/questions/"+str(q["id"])+"/answer",json={"text":"I use no fertilizer in this example."}).raise_for_status()
            assert any(r["question_id"]==q["id"] for r in learner.get("/api/notifications").json()["items"])
            learner.patch(base+"/learning",json={"step":1,"saved":True}).raise_for_status()
        assert learner.get(base).json()["saved"]
        assert any(q["answer"] for q in learner.get(base+"/questions").json()["questions"])
        for c in sessions.values():
            c.post("/api/auth/logout").raise_for_status()
            assert c.get("/api/auth/me").status_code==401
        print("Search, lesson, progress, Q&A, persistence and logout passed.")


if __name__=="__main__":
    import sys
    run("--live" in sys.argv)
