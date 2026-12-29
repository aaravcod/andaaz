"""Optional browser smoke test using Chrome with synthetic audio and an isolated database."""
import argparse
import base64
import os
import subprocess
import tempfile
import threading
import time
import wave
from unittest.mock import patch
from contextlib import nullcontext
from pathlib import Path

import uvicorn
from playwright.sync_api import sync_playwright, expect

from .main import app
from .db import connect
from .sarvam import configured


def speech_fixture(folder, sample="initial"):
    """Use Windows speech synthesis instead of recording a real microphone."""
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", """
        $ErrorActionPreference = 'Stop'
        Add-Type -AssemblyName System.Speech
        $voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
        $voice.SetOutputToWaveFile((Join-Path (Get-Location) 'sample.wav'))
        $samples = @{
          initial = 'First, fill a pot with soil. Next, plant the basil seeds just below the surface. Finally, water gently until the soil feels damp.'
          reply = 'I press the soil gently. If it sticks to my thumb, I stop watering.'
          question = 'When should I stop watering the soil?'
          explain = 'What happens to the smell of the spices when the food is ready?'
          wrong = 'I would add the next ingredient right now because the oil is visible.'
          partial = 'I would keep stirring and wait.'
          reason = 'Because the raw smell needs to change to a toasted aroma.'
          stop = 'Stop conversation.'
        }
        $voice.Speak($samples[$env:ANDAAZA_SAMPLE])
        $voice.Dispose()
    """], check=True, cwd=folder, env={**os.environ,"ANDAAZA_SAMPLE":sample})
    path = Path(folder) / "sample.wav"
    with wave.open(str(path)) as wav:
        duration = wav.getnframes() / wav.getframerate()
    assert 2 < duration < 25
    return path, int(duration * 1000) + 700


def check(page, live=False, duration=1300):
    page.set_default_timeout(6000)
    page.on("pageerror", lambda err: print("Browser error", err))
    page.on("response", lambda r: print(r.status,r.url) if r.status >= 400 else None)
    page.goto("http://127.0.0.1:8484/")
    button = lambda text: page.get_by_role("button", name=text, exact=True)
    def call(label, endpoint):
        with page.expect_response(lambda r:r.url.endswith(endpoint),timeout=90000) as response:
            button(label).first.click()
        assert response.value.ok, response.value.text()[:250]
        return response.value

    def dictate(sample, label):
        # Pipe a synthetic sample into Chrome's real MediaRecorder.
        with tempfile.TemporaryDirectory() as folder:
            path, ms = speech_fixture(folder, sample)
            page.evaluate("""async wav => {
              const ac = new AudioContext()
              const buffer=await ac.decodeAudioData(Uint8Array.from(atob(wav),c=>c.charCodeAt(0)).buffer)
              navigator.mediaDevices.getUserMedia = async () => {
                await ac.resume()
                const node=ac.createBufferSource(), dest=ac.createMediaStreamDestination()
                node.buffer=buffer
                node.connect(dest)
                node.start(ac.currentTime+.15)
                return dest.stream
              }
            }""",base64.b64encode(path.read_bytes()).decode())
        button(label).click()
        button("Stop and transcribe").wait_for()
        page.wait_for_timeout(ms)
        result=call("Stop and transcribe","/transcribe").json()["text"]
        print(sample, result)
        return result

    def signup(role):
        button("Sign up").click()
        button(role).click()
        page.get_by_label("Display name").fill("Test "+role)
        page.get_by_label("Email",exact=True).fill(role+"@example.com")
        page.get_by_label("Password",exact=True).fill("testing accounts only")
        button("Create account").click()

    def logout():
        page.locator(".profile summary").click()
        button("Log out").click()

    def login(role):
        page.get_by_label("Email",exact=True).fill(role+"@example.com")
        page.get_by_label("Password",exact=True).fill("testing accounts only")
        button("Log in").click()

    signup("Learner")
    button("Save The art of bhunao").first.click()
    button("Start lesson").click()
    button("Next step").click()
    expect(page.locator("dialog small").first).to_have_text("Step 2 of 3")
    page.reload()
    expect(button("Save The art of bhunao").first).to_have_attribute("aria-pressed","true")
    button("Continue lesson").click()
    expect(page.locator("dialog small").first).to_have_text("Step 2 of 3")
    expect(button("Not yet")).to_have_attribute("aria-pressed","true")
    button("Changing").click()
    expect(page.locator(".signs .act")).to_have_text("Scrape the bottom often.")
    button("Ready").click()
    expect(page.locator(".signs .act")).to_have_text("Add the next ingredient.")
    page.get_by_text("Add the next ingredient now.",exact=False).click()
    expect(page.get_by_text("Try again",exact=True)).to_be_visible()
    button("Close").click()
    logout()
    signup("Elder")
    button("Share a skill").click()
    button("Start recording").click()
    stop = page.get_by_role("button", name="Stop recording")
    stop.wait_for()
    page.wait_for_timeout(duration)
    stop.click()
    button("Save privately").click()

    if live:
        with page.expect_response(lambda r: r.url.endswith("/process"), timeout=135000) as result:
            button("Send to Sarvam for a draft").click()
        response = result.value
        assert response.ok, response.text()[:250]
        draft = response.json()["draft"]
        print("Sensory cues:",draft["cues"],"Interview:",draft["follow_up"],"Decision:",draft["practice"])
        assert set(draft["cues"])=={"touch"} and draft["follow_up"] and draft["practice"]
        page.get_by_text("Read transcript").click()
        transcript = page.locator("#studio details").filter(has=page.get_by_text("Read transcript",exact=True)).locator("p").inner_text()
        print("Transcript:", transcript)
        assert "soil" in transcript.lower()
        title = page.get_by_label("Lesson title").input_value()
        steps = page.locator("textarea[name=steps]").evaluate_all("els => els.map(el => el.value)")
        print("Draft:", title, steps)
        assert title and len(steps) == 3 and all(steps)
        first = steps[0]
        assert call("Listen with Sarvam","/speech").body()[:4]==b"RIFF"
        reply=dictate("reply","Record answer with Sarvam")
        assert "thumb" in reply.lower()
        next_draft=call("Save and continue","/interview").json()["draft"]
        print("Adaptive question:",next_draft["follow_up"])
        assert next_draft["follow_up"] and next_draft["follow_up"]!=draft["follow_up"]
        page.get_by_label("Your interview answer").fill("I wait until the soil dries before watering again.")
        final=call("Save and finish","/interview").json()
        result=final["draft"]
        assert final["takes"][0]["turn"]==1
        assert "interview.0" in final["previews"]
        assert len(result["interview"])==2 and not result["follow_up"]
        assert result["revision"]==1 and all(result["steps"])
        title, first=result["title"],result["steps"][0]
        page.locator("input[name=excerpts]").check()
        for box in page.locator("input[name=selected]").all():
            box.check()
        page.locator("input[name=approved]").first.check()
        page.locator(".clipReview summary").click()
        page.locator("input[name=voice_clip][value='interview.0']").check()
        if "practice.explanation" in final["previews"]:
            page.locator("input[name=voice_clip][value='practice.explanation']").check()

    else:
        title, first = "A test skill", "Try number 1"
        page.get_by_label("Lesson title").fill(title)
        for i in range(3):
            page.get_by_label(f"Step {i+1}", exact=True).fill(f"Try number {i+1}")
        preview=call("Listen to draft","/speech")
        assert preview.headers["x-narration-cache"]=="private"
        assert preview.request.post_data_json["text"]==title
        button("Stop audio").click()
    button("Approve and publish").click()
    page.get_by_text(title, exact=True).click()
    page.locator("audio").first.evaluate("el => el.play()")
    expect(page.get_by_text(first, exact=True).first).to_be_visible()
    button("Close").click()
    logout()
    login("Learner")
    page.get_by_text(title,exact=True).click()
    if live:
        page.locator("audio[src$='/clips/interview.0']").first.evaluate("el => el.play()")
        if "practice.explanation" in final["previews"]:
            page.locator(".choice").filter(has_text=result["practice"]["alternative"]).first.click()
            page.wait_for_function("document.querySelector('.practice .feedback .originalClip audio')?.currentTime>0")
            print("Original feedback played")
        dictate("question","Record question with Sarvam")
        found=call("Ask companion","/companion").json()
        print("Evidence:",found)
        assert found["supported"]
        assert call("Listen with Sarvam","/speech").body()[:4]==b"RIFF"
        page.get_by_label("Question",exact=True).fill("How many grams of fertilizer per week?")
        missing=call("Ask companion","/companion").json()
        print("Unsupported question:",missing)
        assert not missing["supported"] and not missing["sources"]
        page.locator(".conversation .turn").last.get_by_role("button",name="Send to Test Elder").click()
    else:
        page.get_by_label("Question",exact=True).fill("What should I check?")
        button("Send to Test Elder").click()
    expect(page.get_by_text("Waiting for the elder\u2019s reply")).to_be_visible()
    page.get_by_text("Rate this lesson",exact=True).click()
    button("4 out of 5").click()
    page.get_by_label("Comment or correction (optional)").fill("The steps were clear.")
    button("Save feedback").click()
    expect(page.get_by_text("Feedback saved")).to_be_visible()
    button("Close").click()
    logout()
    login("Admin")
    expect(page.get_by_text("Admin dashboard")).to_be_visible()
    expect(page.locator(".stats")).to_contain_text("1 learner · 1 elder")
    page.get_by_role("navigation").get_by_text("Questions").click()
    button("Prioritize").click()
    expect(button("Remove priority")).to_be_visible()
    button("Log out").click()
    login("Elder")
    button("Questions").click()
    expect(page.locator(".inbox small")).to_contain_text("Priority")
    if not live:
        assert call("Listen with Sarvam","/speech").headers["x-narration-cache"]=="private"
        button("Stop audio").click()
    teacher_reply="I use no fertilizer at all." if live else "Check the texture."
    page.get_by_label("Your answer").fill(teacher_reply)
    if not live:
        assert call("Preview answer","/speech").headers["x-narration-cache"]=="private"
        button("Stop audio").click()
    button("Add answer to lesson").click()
    expect(page.get_by_text("No unanswered questions yet.")).to_be_visible()
    logout()
    login("Learner")
    page.get_by_text(title,exact=True).click()
    expect(page.get_by_text(teacher_reply)).to_be_visible()
    if live:
        page.get_by_label("Question",exact=True).fill("Do you use any fertilizer?")
        result=call("Ask companion","/companion").json()
        assert any(item["text"]==teacher_reply for item in result["sources"])
        print("Teacher reply retrieval passed")
    button("Close").click()
    logout()
    login("Admin")
    expect(page.get_by_text("Daily activity")).to_be_visible()
    button("Practice").click()
    page.get_by_label("Activity period").select_option("30")
    expect(page.locator(".column")).to_have_count(30)
    expect(page.get_by_text("Free-form attempts only.",exact=False)).to_be_visible()
    button("Sessions").click()
    button("Review lesson").click()
    expect(page.locator(".adminReview")).to_contain_text(teacher_reply)
    expect(page.locator(".adminReview")).to_contain_text(first)
    if not live:
        assert call("Listen to lesson","/speech").headers["x-narration-cache"]=="miss"
        button("Stop audio").click()
    button("Close review").click()
    button("Feedback").click()
    page.get_by_label("Filter").select_option("4 stars")
    expect(page.locator(".entry")).to_contain_text("The steps were clear.")
    page.set_viewport_size({"width":375,"height":812})
    for section in ["Lessons","Overview","Questions","Sessions","Feedback"]:
        page.get_by_role("navigation").get_by_text(section,exact=True).click()
        page.locator(".panel").first.wait_for()
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), section
        assert page.locator("nav").evaluate("n => n.scrollWidth <= n.clientWidth")
        if section=="Lessons":
            page.get_by_label("Search",exact=True).fill(title)
            expect(page.locator("tbody tr")).to_have_count(1)
    button("Log out").click()
    expect(button("Log in")).to_be_visible()
    print("Chrome learner, elder, admin, feedback, review, charts and mobile layout passed")


def check_alerts(context,live):
    import re
    from .alert_check import capture_mail
    origin="http://127.0.0.1:8484"
    with capture_mail() as messages:
        context.grant_permissions(["notifications"],origin=origin)
        page=context.new_page()
        page.set_viewport_size({"width":375,"height":812})
        page.set_default_timeout(10000)
        context.request.post(origin+"/api/auth/signup",headers={"X-Andaaza":"1"},
            data=dict(name="Test learner",email="test@example.com",role="learner",password="testing accounts only"))
        page.goto(origin+"/#notifications")
        page.get_by_text("Push and email alerts").click()
        def click(text):
            page.get_by_role("button",name=text,exact=True).click()
        click("Send verification code")
        field=page.locator(".alertSettings input")
        field.wait_for()
        field.fill(re.search(r"\b\d{6}\b",messages[0].get_content())[0])
        click("Verify and enable")
        click("Turn off email")
        expect(page.get_by_text("Send verification code")).to_be_visible()
        assert page.evaluate("document.documentElement.scrollWidth<=innerWidth")
        if live:
            click("Enable push")
            page.wait_for_selector('.alertSettings [role=alert],.alertSettings button:has-text("Turn off push")',timeout=45000)
            if page.locator('.alertSettings [role=alert]').count():
                raise AssertionError(page.locator('.alertSettings [role=alert]').inner_text())
        page.evaluate("async()=>{await navigator.serviceWorker.register('/alerts-sw.js');await navigator.serviceWorker.ready}")
        worker=context.service_workers[0]
        page.close()
        worker.evaluate("""async()=>{
          const event=new PushEvent('push',{data:JSON.stringify({id:42,body:'Test alert'})})
          let pending
          event.waitUntil=p=>{pending=p}
          self.dispatchEvent(event)
          await pending
          const notes=await self.registration.getNotifications()
          if(!notes.some(n=>n.body==='Test alert')) throw Error('Missing background notification')
          notes.forEach(n=>n.close())
        }""")
        print("Mobile settings, local inbox verification, opt-out and simulated push with the tab closed passed.")
        if live:
            from . import alerts
            from .db import PushDevice
            from sqlalchemy import select
            from sqlalchemy.orm import Session
            from pywebpush import WebPushException
            with Session(app.state.engine) as db:
                device=db.scalars(select(PushDevice)).one()
                try:
                    alerts.push(device,43,"Andaaza delivery test")
                except WebPushException as exc:
                    raise AssertionError(getattr(exc.response,"status_code",None)) from None
            print("Chrome push provider accepted the test alert.")
            worker.evaluate("""async()=>{
              for(let i=0;i<60;i++){
                const notes=await self.registration.getNotifications()
                if(notes.some(n=>n.body==='Andaaza delivery test')){
                  notes.forEach(n=>n.close())
                  return
                }
                await new Promise(resolve=>setTimeout(resolve,300))
              }
              throw Error('Background delivery timed out')
            }""")
            page=context.new_page()
            page.goto(origin+"/#notifications")
            page.get_by_text("Push and email alerts").click()
            click("Turn off push")
            expect(page.get_by_text("Enable push")).to_be_visible()
            print("Live Web Push delivered with the app tab closed. Browser opt-out passed.")


def check_library(browser):
    from .streaming import as_wav
    url="http://127.0.0.1:8484"
    elder=browser.new_page()
    learner=browser.new_page(viewport={"width":375,"height":812})
    errors=[]
    for page,role in [(elder,"elder"),(learner,"learner")]:
        page.set_default_timeout(7000)
        page.on("pageerror",lambda e:errors.append(str(e)))
        assert page.request.post(url+"/api/auth/signup",headers={"X-Andaaza":"1"},
            data=dict(role=role,name=role,email=role+"@example.com",password="a temporary test phrase")).ok
    def click(page,label):
        page.get_by_role("button",name=label,exact=True).click()
    assert elder.request.post(url+"/api/elder/sessions",data=as_wav(bytes(32000)),
        headers={"X-Andaaza":"1","Content-Type":"audio/wav"}).ok
    elder.goto(url)
    click(elder,"Share a skill")
    elder.get_by_text("Recording #",exact=False).first.click()
    elder.locator('input[name=title]').fill("Garden edits")
    elder.locator('textarea[name=steps]').first.fill("Press the soil gently")
    click(elder,"Save edits and finish for now")
    elder.get_by_text("Garden edits →").wait_for()
    elder.reload()
    click(elder,"Share a skill")
    elder.get_by_text("Garden edits →").click()
    expect(elder.locator('textarea[name=steps]').first).to_have_value("Press the soil gently")
    elder.locator('textarea[name=steps]').nth(1).fill("Wait")
    elder.locator('textarea[name=steps]').nth(2).fill("Water")
    click(elder,"Approve and publish")
    elder.get_by_text("Garden edits",exact=True).click()
    elder.on("dialog",lambda d:d.accept())
    elder.locator(".editLesson > summary").click()
    elder.locator('.editLesson textarea[name=steps]').first.fill("Watch the nasturtium")
    click(elder,"Publish changes")
    expect(elder.locator(".editLesson > summary")).to_contain_text("v2")
    learner.goto(url)
    click(learner,"Search lessons")
    learner.get_by_placeholder("Search skills or teachers").fill("nasturtium")
    expect(learner.locator(".searchExcerpt")).to_contain_text("nasturtium")
    learner.get_by_text("Garden edits",exact=True).click()
    click(learner,"Save tip")
    expect(learner.get_by_text("Remove tip")).to_be_visible()
    learner.reload()
    click(learner,"Saved")
    expect(learner.locator(".savedTip")).to_contain_text("nasturtium")
    click(learner,"My learning")
    expect(learner.locator(".pathway > button")).to_contain_text("Garden edits")
    elder.locator(".editLesson > summary").click()
    elder.locator(".editLesson > details > summary").click()
    click(elder,"Restore version")
    expect(elder.locator(".editLesson > summary")).to_contain_text("v3")
    expect(elder.locator("dialog > section > p").filter(has_text="Press the soil gently")).to_be_visible()
    learner.locator(".profile summary").click()
    click(learner,"Recovery key")
    learner.locator(".recovery [name=password]").fill("a temporary test phrase")
    click(learner,"Create recovery key")
    key=learner.locator(".recovery code").inner_text()
    click(learner,"Close")
    other=browser.new_page()
    other.goto(url)
    click(other,"Forgot password?")
    other.locator(".recovery [name=email]").fill("learner@example.com")
    other.locator(".recovery [name=key]").fill(key)
    other.locator(".recovery [name=password]").fill("another test phrase")
    click(other,"Reset password")
    expect(other.locator(".recovery [role=status]")).to_contain_text("Password changed")
    assert learner.request.get(url+"/api/auth/me").status==401
    assert other.request.post(url+"/api/auth/reset",headers={"X-Andaaza":"1"},
        data=dict(email="learner@example.com",password="another test phrase",key=key)).status==400
    print("Recovery, session revocation and one-time use passed.")
    assert not errors,errors
    print("Chrome passed resuming partial edits, revision, search, mobile tip bookmarks and restore.")


def check_notifications(browser,live,announcements=False):
    from .streaming import as_wav
    url="http://127.0.0.1:8484"
    elder=browser.new_page()
    learner=browser.new_page(viewport={"width":375,"height":812})
    errors=[]
    def post(page,path,**kwargs):
        result=page.request.post(url+"/api/"+path,headers={"X-Andaaza":"1",**kwargs.pop("headers",{})},**kwargs)
        assert result.ok,result.status
        return result.json()
    def click(page,label):
        page.get_by_role("button",name=label,exact=True).click()
    for page,role in [(elder,"elder"),(learner,"learner")]:
        page.set_default_timeout(16000)
        page.on("pageerror",lambda error:errors.append(str(error)))
        post(page,"auth/signup",data=dict(name="Test "+role,email=role+"@example.com",
             role=role,password="testing accounts only"))
    key=post(elder,"elder/sessions",data=as_wav(bytes(32000)),headers={"Content-Type":"audio/wav"})["id"]
    post(elder,f"elder/sessions/{key}/publish",data=dict(title="Garden test",category="Gardening",
         steps=["Fill the pot","Plant basil","Water gently"]))
    elder.goto(url)
    learner.goto(url)
    played=[]
    if announcements:
        for page in (elder,learner):
            page.on("response",lambda resp:played.append(resp.url.split("/")[-1]) if "/announcements/audio/" in resp.url else None)
            page.evaluate("""()=>{
              window.sawStop=false
              new MutationObserver(()=>{
                if(document.querySelector('.voiceBanner')?.innerText.includes('Stop announcement')) window.sawStop=true
              }).observe(document.body,{childList:true,subtree:true})
            }""")
            click(page,"Notifications")
            page.get_by_label("Voice announcements").click()
            expect(page.get_by_label("Voice announcements")).to_be_checked()
            click(page,"Close")
    def heard(page,kind):
        page.wait_for_function("window.sawStop",timeout=45000 if live else 12000)
        expect(page.locator(".voiceBanner")).to_have_count(0,timeout=20000)
        page.wait_for_function("""async()=> (await (await fetch('/api/notifications')).json()).pending_voice===false""")
        assert played[-1]==kind
    click(elder,"Questions")
    learner.get_by_text("Garden test",exact=True).click()
    learner.get_by_label("Question",exact=True).fill("When should I stop watering?")
    click(learner,"Send to Test elder")
    expect(elder.locator(".inbox form")).to_have_count(1,timeout=12000)
    expect(elder.locator(".bell span")).to_have_text("1",timeout=12000)
    if announcements:
        heard(elder,"question")
    click(elder,"New · Mark as read")
    expect(elder.locator(".bell span")).to_have_count(0)
    click(elder,"Notifications")
    elder.locator(".noticeItem").click()
    expect(elder.locator(".bell span")).to_have_count(0)
    click(elder,"Record voice note")
    stop=elder.get_by_role("button",name="Stop recording")
    stop.wait_for()
    elder.wait_for_timeout(11000 if live else 1100)
    with elder.expect_response(lambda r:r.url.endswith("/voice") and r.request.method=="POST",timeout=80000) as upload:
        stop.click()
    assert upload.value.ok,upload.value.status
    note=upload.value.json()
    assert "thumb" in note["transcript"].lower(),note["transcript"]
    expect(learner.locator(".discussion audio")).to_have_count(0)
    elder.get_by_role("checkbox").check()
    if announcements:
        learner.evaluate("""async()=>{
          const audio=document.createElement('audio')
          audio.src=document.querySelector('dialog audio[controls]').src
          audio.id='busy-audio'
          audio.loop=true
          document.body.appendChild(audio)
          await audio.play()
        }""")
    click(elder,"Add answer to lesson")
    expect(learner.locator(".discussion")).to_contain_text(note["transcript"],timeout=14000)
    if announcements:
        expect(learner.locator(".bell span")).to_have_text("1",timeout=12000)
        learner.wait_for_timeout(3000)
        assert played==["question"]
        learner.evaluate("document.getElementById('busy-audio').pause()")
        heard(learner,"voice")
    learner.locator(".discussion audio").evaluate("audio=>audio.play()")
    expect(learner.locator(".discussion")).to_contain_text("New · Mark as read",timeout=12000)
    click(learner,"Close")
    expect(learner.locator(".bell span")).to_have_text("1",timeout=12000)
    learner.reload()
    expect(learner.locator(".bell span")).to_have_text("1")
    if announcements:
        assert not learner.request.get(url+"/api/notifications").json()["pending_voice"]
        assert played==["question","voice"]
        print("Browser voice announcements passed for both roles, including audio deferral and reload.")
    click(learner,"Notifications")
    learner.locator(".noticeItem").click()
    expect(learner.locator(".discussion audio")).to_be_visible()
    expect(learner.locator(".bell span")).to_have_count(0)
    assert learner.evaluate("document.documentElement.scrollWidth<=innerWidth")
    assert not errors,errors
    print("Two Chrome accounts passed automatic inbox, voice reply, live discussion, mobile alerts, persisted unread and deep links.")


def check_narration(page):
    page.set_default_timeout(30000)
    errors=[]
    page.on("pageerror",lambda err:errors.append(str(err)))
    page.add_init_script("""window.played=[]
        const play=HTMLMediaElement.prototype.play
        HTMLMediaElement.prototype.play=function(){
          const promise=play.call(this)
          promise.then(()=>window.played.push(this),()=>{})
          return promise
        }""")
    page.goto("http://127.0.0.1:8484/")
    button=lambda name:page.get_by_role("button",name=name,exact=True).first
    def narrate(name,expected):
        before=page.evaluate("played.length")
        with page.expect_response(lambda r:r.url.endswith("/speech"),timeout=80000) as event:
            button(name).click()
        response=event.value
        assert response.ok and response.body()[:4]==b"RIFF"
        assert response.headers["x-narration-cache"]==expected
        page.wait_for_function("n=>played.length>n",arg=before)
        assert page.evaluate("played.filter(p=>!p.ended&&!p.paused).length<=1")
    button("Sign up").click()
    button("Learner").click()
    page.get_by_label("Display name").fill("Narration test")
    page.get_by_label("Email",exact=True).fill("narration@example.com")
    page.get_by_label("Password",exact=True).fill("testing accounts only")
    button("Create account").click()
    button("Start lesson").click()
    narrate("Listen","miss")
    button("Pause").click()
    assert page.evaluate("played.at(-1).paused")
    button("Resume").click()
    page.wait_for_function("!played.at(-1).paused")
    button("Stop audio").click()
    narrate("Listen","hit")
    button("Next step").click()
    page.wait_for_function("played.at(-1).paused")
    page.get_by_label("Narration speed").select_option("1.25")
    narrate("Listen to lesson","miss")
    assert page.evaluate("played.at(-1).playbackRate")==1.25
    page.wait_for_function("document.querySelector('dialog .narrationPlayer p')?.innerText.startsWith('2 /')",timeout=55000)
    button("Stop audio").click()
    narrate("Hear the change","miss")
    expect(page.locator(".sign.glowing")).to_contain_text("wet and bright red")
    expect(button("Not yet")).to_have_attribute("aria-pressed","true")
    narrate("Hear the scenario","miss")
    expect(page.locator(".sign.glowing")).to_have_count(0)
    wrong=page.locator(".choice").filter(has_text="Add the next ingredient")
    with page.expect_response(lambda r:r.url.endswith("/speech"),timeout=80000) as event:
        wrong.click()
    assert event.value.ok and "toasted aroma" in event.value.request.post_data_json["text"]
    page.wait_for_function("document.querySelector('.practice .feedback .read')?.innerText.includes('Pause')")
    button("Close").click()
    page.wait_for_function("played.every(el=>el.paused||el.ended)")
    assert not errors,errors
    print("Chrome lesson, speed, pause/resume, cache, sensory cue, practice feedback and cleanup passed")


def check_recorder(page, duration):
    page.set_default_timeout(30000)
    page.goto("http://127.0.0.1:8484/")
    def click(label):
        page.get_by_role("button",name=label,exact=True).click()
    click("Sign up")
    click("Elder")
    page.get_by_label("Display name").fill("Test Elder")
    page.get_by_label("Email",exact=True).fill("teacher@example.com")
    page.get_by_label("Password",exact=True).fill("testing accounts only")
    click("Create account")
    click("Share a skill")
    click("Live recording")
    page.get_by_role("button",name="Stop recording").wait_for()
    page.wait_for_timeout(duration)
    expect(page.locator(".liveCaption")).to_be_visible(timeout=15000)
    page.get_by_role("button",name="Stop recording").click()
    expect(page.locator("#studio")).to_contain_text("soil",timeout=30000)
    page.wait_for_function("document.querySelector('#studio audio[controls]')?.duration>2")
    page.reload()
    click("Share a skill")
    page.get_by_role("button",name="Recording #").click()
    expect(page.locator("#studio")).to_contain_text("soil")
    print("Chrome live captions, private audio playback and transcript after reload passed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true",
                        help="Send synthetic speech to Sarvam using API credits (Windows)")
    parser.add_argument("--hands-free",action="store_true")
    parser.add_argument("--languages",action="store_true")
    parser.add_argument("--language-ui",action="store_true")
    parser.add_argument("--recorder",action="store_true")
    parser.add_argument("--narration",action="store_true")
    parser.add_argument("--notifications",action="store_true")
    parser.add_argument("--announcements",action="store_true")
    parser.add_argument("--alerts",action="store_true")
    parser.add_argument("--library",action="store_true")
    options=parser.parse_args()
    if options.announcements:
        options.notifications=True
    live=options.live
    if (options.languages or options.hands_free or options.recorder) and not live:
        parser.error("Voice checks require --live")
    if live and not options.alerts and not configured():
        raise SystemExit("SARVAM_API_KEY is missing.")
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as p:
        flags = ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"]
        duration = 1300
        if live and not options.alerts and not options.hands_free and not options.languages and not options.narration:
            sample, duration = speech_fixture(folder,"reply" if options.notifications else "initial")
            flags.append(f"--use-file-for-fake-audio-capture={sample}%noloop")
        app.state.engine = connect(f"sqlite:///{Path(folder)/'demo.db'}")
        from .streaming import as_wav
        speech= nullcontext() if live else patch("backend.sarvam.speak",return_value=as_wav(bytes(64000)))
        server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8484, log_level="error"))
        thread = threading.Thread(target=server.run, daemon=True)
        thread.start()
        try:
            for _ in range(100):
                if server.started:
                    break
                time.sleep(.05)
            assert server.started
            if options.alerts:
                with p.chromium.launch_persistent_context(str(Path(folder)/"chrome"),channel="chrome",
                        ignore_default_args=["--disable-background-networking"] if live else []) as context:
                    check_alerts(context,live)
                raise SystemExit(0)
            browser = p.chromium.launch(channel="chrome", args=flags)
            try:
                if options.library:
                    check_library(browser)
                elif options.notifications:
                    with speech, (nullcontext() if live else patch("backend.sarvam.transcribe",return_value="When it sticks to my thumb.")):
                        check_notifications(browser,live,options.announcements)
                elif options.narration:
                    with speech:
                        check_narration(browser.new_page())
                elif options.recorder:
                    check_recorder(browser.new_page(),duration)
                elif options.languages or options.language_ui:
                    from .language_check import run
                    run(browser.new_page(), ui_only=options.language_ui)
                elif options.hands_free:
                    from .voice_check import run
                    run(browser.new_page(),speech_fixture)
                else:
                    from .create_admin import create_admin
                    from sqlalchemy.orm import Session
                    with Session(app.state.engine) as db:
                        create_admin(db, "admin@example.com", "testing accounts only")
                    with speech:
                        check(browser.new_page(), live, duration)
            finally:
                for ctx in browser.contexts:
                    ctx.close()
                browser.close()
        finally:
            server.should_exit = True
            thread.join(12)
            app.state.engine.dispose()
