"""Live browser checks with synthetic samples piped into the microphone stream."""
import base64
import tempfile
import json
from contextlib import nullcontext
from playwright.sync_api import expect


def run(page,fixture):
    events=[]
    page.on("websocket", lambda ws: ws.on("framereceived",lambda packet: events.append(json.loads(packet)["type"])))
    page.set_default_timeout(10000)
    page.on("pageerror",lambda err: print("Chrome error:",err))
    page.on("response",lambda r: print("HTTP error",r.url,r.status)
            if r.status>=400 and not r.url.endswith("/me") else None)
    page.goto("http://127.0.0.1:8484/")
    page.evaluate("""() => {
        window.streams=[]
        navigator.mediaDevices.getUserMedia=async ()=>{
          const ac=new AudioContext()
          await ac.resume()
          const dest=ac.createMediaStreamDestination()
          window.streams.push({ac,dest,track:dest.stream.getAudioTracks()[0]})
          return dest.stream
        }
    }""")
    def click(label):
        page.get_by_role("button",name=label,exact=True).click()
    def signup(role):
        click("Sign up")
        click(role)
        page.get_by_label("Display name").fill("Test "+role)
        page.get_by_label("Email",exact=True).fill(role+"@example.com")
        page.get_by_label("Password",exact=True).fill("testing accounts only")
        click("Create account")
    def phase(name):
        page.wait_for_function("""name => {
            const state=document.querySelector('.liveVoice[open] small')?.textContent || ''
            return [name, 'Paused', 'Finished'].some(x=>state.includes(x))
        }""",arg=name,timeout=85000)
        assert name in page.locator(".liveVoice[open] small").inner_text().lower().title(),page.locator(".liveVoice[open]").inner_text()
    def released():
        assert page.evaluate("streams.every(x=>x.track.readyState==='ended')")
    def say(sample, endpoint):
        with tempfile.TemporaryDirectory() as tmp:
            path,_=fixture(tmp,sample)
            wav=base64.b64encode(path.read_bytes()).decode()
        phase("Listening")
        with (page.expect_response(lambda r:r.url.endswith(endpoint), timeout=95000) if endpoint else nullcontext()) as result:
            page.evaluate("""async wav=>{
               const {ac,dest,track}=streams.at(-1)
               if(!track.enabled)throw Error("microphone muted")
               const src=ac.createBufferSource()
               src.buffer=await ac.decodeAudioData(Uint8Array.from(atob(wav),c=>c.charCodeAt(0)).buffer)
               src.connect(dest)
               src.start()
            }""",wav)
        if not endpoint:
            return
        assert result.value.ok,result.value.text()[:200]
        data=result.value.json()
        print(sample, (data if "verdict" in data else None) or data.get("sources") or data.get("draft",{}).get("follow_up") or data.get("text"))
        return data
    signup("Learner")
    click("Start lesson")
    click("Hands-free practice")
    phase("Speaking")
    assert page.evaluate("streams.at(-1).track.enabled")
    click("Pause")
    phase("Paused")
    released()
    click("Resume")
    results=[]
    for sample in ("wrong","partial","reason"):
        results.append(say(sample,"/practice")["verdict"])
    assert results==["incorrect","partial","correct"],results
    phase("Finished")
    released()
    click("Done")
    expect(page.get_by_role("button",name="Hands-free conversation",exact=True)).to_be_visible()
    click("Hands-free conversation")
    assert say("explain","/companion")["supported"]
    say("stop",None)
    expect(page.locator(".liveVoice[open]")).to_have_count(0,timeout=10000)
    released()
    click("Close")
    page.locator(".profile summary").click()
    click("Log out")
    signup("Elder")
    click("Share a skill")
    click("Hands-free interview")
    assert say("initial","/process")["draft"]["follow_up"]
    response=say("reply","/interview")
    assert response["takes"][0]["turn"]==1 and "interview.0" in response["previews"],list(response["previews"])
    assert "thumb" in response["draft"]["interview"][0]["answer"].lower()
    click("Stop")
    released()
    expect(page.get_by_text("Approve and publish")).to_be_visible()
    print("WebSocket events",events.count("partial"),events.count("done"))
    assert "partial" in events and events.count("done")==7
    print("Hands-free Chrome test passed")
