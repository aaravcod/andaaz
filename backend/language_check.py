"""Live multilingual Chrome check. Uses synthetic Sarvam audio in a temporary DB."""
import base64
import re
import json
from pathlib import Path
from . import sarvam
from .languages import language


SAMPLES = {
    "gu": [
        "કયો સુગંધ તમને જણાવે છે કે મસાલો તૈયાર છે?",
        "હું હલાવતા રહીશ કારણ કે મસાલામાંથી હજુ કાચી વાસ આવે છે.",
        "પહેલા એક વાસણને માટીથી ભરો. પછી તુલસીના બીજ વાવો. હળવેથી પાણી આપો અને જ્યારે માટી ભીની લાગે ત્યારે બંધ કરો."
    ],
    "kn": [
        "ಮಸಾಲೆ ಸಿದ್ಧವಾಗಿದೆ ಎಂದು ಯಾವ ವಾಸನೆ ನಿಮಗೆ ತಿಳಿಸುತ್ತದೆ?",
        "ಮಸಾಲೆ ಇನ್ನೂ ಹಸಿ ವಾಸನೆ ಬರುತ್ತಿರುವುದರಿಂದ ನಾನು ಅದನ್ನು ತಿರುಗಿಸುತ್ತಲೇ ಇರುತ್ತೇನೆ.",
        "ಮೊದಲು ಒಂದು ಮಡಕೆಯಲ್ಲಿ ಮಣ್ಣನ್ನು ತುಂಬಿಸಿ. ನಂತರ ತುಳಸಿ ಬೀಜಗಳನ್ನು ನೆಡಿ. ನಿಧಾನವಾಗಿ ನೀರು ಹಾಕಿ ಮತ್ತು ಮಣ್ಣು ಒದ್ದೆಯಾದಂತೆ ಅನಿಸಿದಾಗ ನಿಲ್ಲಿಸಿ."
    ],
    "ml": [
        "മസാല തയ്യാറായെന്ന് ഏത് മണമാണ് നിങ്ങളെ അറിയിക്കുന്നത്?",
        "മസാലയുടെ പച്ചമണം മാറാത്തതുകൊണ്ട് ഞാൻ അത് ഇളക്കിക്കൊണ്ടിരിക്കും.",
        "ആദ്യം ഒരു പാത്രത്തിൽ മണ്ണ് നിറയ്ക്കുക. ശേഷം തുളസി വിത്തുകൾ നടുക. മൃദുവായി വെള്ളം ഒഴിക്കുക, മണ്ണ് നനഞ്ഞതായി തോന്നുമ്പോൾ നനയ്ക്കുന്നത് നിർത്തുക."
    ],
    "mr": [
        "कोणत्या वासावरून तुम्हाला समजते की मसाला तयार झाला आहे?",
        "मी सतत ढवळत राहीन कारण मसाल्याचा वास अजूनही कच्चा लागत आहे.",
        "प्रथम एका भांड्यात माती भरा. नंतर तुळशीच्या बिया पेरा. हळूवारपणे पाणी द्या आणि माती ओलसर वाटू लागल्यावर थांबवा."
    ],
    "or": [
        "କେଉଁ ଗନ୍ଧରୁ ଜଣାପଡ଼େ ଯେ ମସଲା ପ୍ରସ୍ତୁତ ହୋଇଗଲା?",
        "ମୁଁ ଗୋଳାଉଥିବି କାରଣ ମସଲାରୁ ଏବେ ବି କଞ୍ଚା ଗନ୍ଧ ଆସୁଛି।",
        "ପ୍ରଥମେ ଗୋଟିଏ ମାଟି ପାତ୍ରରେ ମାଟି ଭର୍ତ୍ତି କରନ୍ତୁ। ତାପରେ ତୁଳସୀ ମଞ୍ଜି ଲଗାନ୍ତୁ। ଧୀରେ ଧୀରେ ପାଣି ଦିଅନ୍ତୁ ଏବଂ ମାଟି ଓଦା ଲାଗିଲେ ବନ୍ଦ କରନ୍ତୁ।"
    ],
    "pa": [
        "ਕਿਹੜੀ ਖੁਸ਼ਬੂ ਤੁਹਾਨੂੰ ਦੱਸਦੀ ਹੈ ਕਿ ਮਸਾਲਾ ਤਿਆਰ ਹੈ?",
        "ਮੈਂ ਹਿਲਾਉਂਦਾ ਰਹਾਂਗਾ ਕਿਉਂਕਿ ਮਸਾਲੇ ਵਿੱਚੋਂ ਅਜੇ ਵੀ ਕੱਚੀ ਮਹਿਕ ਆ ਰਹੀ ਹੈ।",
        "ਸਭ ਤੋਂ ਪਹਿਲਾਂ ਇੱਕ ਬਰਤਨ ਮਿੱਟੀ ਨਾਲ ਭਰੋ। ਫਿਰ ਤੁਲਸੀ ਦੇ ਬੀਜ ਬੀਜੋ। ਹਲਕਾ ਜਿਹਾ ਪਾਣੀ ਦਿਓ ਅਤੇ ਜਦੋਂ ਮਿੱਟੀ ਗਿੱਲੀ ਲੱਗੇ ਤਾਂ ਪਾਣੀ ਦੇਣਾ ਬੰਦ ਕਰ ਦਿਓ।"
    ],
    "te": [
        "మసాలా సిద్ధంగా ఉందని ఏ వాసన చెబుతుంది?",
        "మసాలాలో ఇంకా పచ్చి వాసన వస్తోంది కాబట్టి నేను కలుపుతూనే ఉంటాను.",
        "ముందుగా ఒక కుండలో మట్టిని నింపండి. ఆ తర్వాత తులసి గింజలను నాటండి. నెమ్మదిగా నీరు పోయండి, మట్టి తడిగా అనిపించినప్పుడు ఆపేయండి."
    ],
    "ta": [
        "மசாலா தயாரானதும் என்ன மணம் வரும்?",
        "இன்னும் பச்சை வாசனை வருவதால் நான் தொடர்ந்து கிளறுவேன்.",
        "முதலில் தொட்டியில் மண் நிரப்புங்கள். பிறகு துளசி விதைகளை விதையுங்கள். மெதுவாகத் தண்ணீர் ஊற்றுங்கள். மண் ஈரமாக இருக்கும்போது நிறுத்துங்கள்."
    ],
    "bn": [
        "মশলা ভাজা হয়ে গেলে কেমন গন্ধ আসে?",
        "এখনও কাঁচা গন্ধ আসছে বলে আমি নাড়তে থাকব।",
        "প্রথমে টবে মাটি ভরুন। তারপর তুলসীর বীজ দিন। আস্তে আস্তে জল দিন। মাটি ভিজে গেলে থামুন।"
    ],
    "hi": [
        "मसाला तैयार होने पर कैसी खुशबू आती है?",
        "मैं मसाला चलाती रहूँगी क्योंकि अभी भी कच्ची महक आ रही है।",
        "पहले गमले में मिट्टी भरिए। फिर तुलसी के बीज डालिए। हल्का पानी दीजिए और जब मिट्टी नम लगे तब रुक जाइए।"
    ],
    "hinglish": [
        "मसाला ready होने पर smell कैसी होती है?",
        "मैं stir करती रहूँगी क्योंकि अभी भी raw smell आ रही है।",
        "पहले pot में मिट्टी भरिए। फिर basil seeds डालिए। थोड़ा water दीजिए और जब मिट्टी damp लगे तो रुक जाइए।"
    ]
}


SCRIPTS = {
    'te':'[అ-హ]', 'mr':'[अ-ह]', 'gu':'[અ-હ]', 'kn':'[ಅ-ಹ]', 'ml':'[അ-ഹ]',
    'pa':'[ਅ-ਹ]', 'or':'[ଅ-ହ]', 'as':'[অ-হ]', 'ta':'[அ-ஹ]', 'bn':'[অ-হ]',
    'hi':'[अ-ह]', 'hinglish':'[a-zA-Z]'
}


def run(page, ui_only=False):
    phrases=json.loads((Path(__file__).parents[1]/"frontend/phrases.json").read_text(encoding="utf8"))
    page.set_default_timeout(10000)
    page.on("pageerror",lambda e: print("Chrome error:",e))
    page.on("response",lambda r: print("HTTP error",r.url,r.status)
            if r.status>=400 and not r.url.endswith("/me") else None)
    page.add_init_script("""(()=>{
      const stop=AudioBufferSourceNode.prototype.stop
      window.interrupts=0
      AudioBufferSourceNode.prototype.stop=function(...args){
        window.interrupts++
        return stop.apply(this,args)
      }
      window.streams=[]
      navigator.mediaDevices.getUserMedia=async ()=>{
        const ac=new AudioContext()
        await ac.resume()
        const dest=ac.createMediaStreamDestination()
        streams.push({ac,dest,track:dest.stream.getAudioTracks()[0]})
        return dest.stream
      }
    })()""")

    def choose(lang):
        page.locator(".language").select_option(lang)
        page.wait_for_selector('html[lang="'+('hi-Latn' if lang=='hinglish' else lang)+'"] .language')

    def signup(role,lang):
        page.locator(".switch button").click()
        page.locator(".roles button").nth(int(role=="elder")).click()
        page.locator("input[name=name]").fill("Test "+role)
        page.locator("input[name=email]").fill(lang+role+"@example.com")
        page.locator("input[name=password]").fill("testing accounts only")
        page.locator("form .green").click()
        page.locator(".hero").wait_for()
        assert page.evaluate('document.body.scrollWidth<=innerWidth')
        print('Signed up',lang,role)

    def logout():
        page.locator(".profile summary").click()
        page.locator(".profile").get_by_role("button",name=phrases["Log out"][lang],exact=True).click()
        page.locator(".switch").wait_for()

    def interrupt(trigger, wav, path, lang):
        speaking=phrases["Speaking"][lang]
        hearing=phrases["Hearing you"][lang]
        before=page.evaluate("interrupts")
        page.locator(trigger).click()
        page.wait_for_function("x=>document.querySelector('.liveVoice[open] small')?.textContent.includes(x)",arg=speaking,timeout=35000)
        with page.expect_response(lambda r:r.url.endswith(path),timeout=100000) as response:
            page.evaluate("""async wav=>{
              const {ac,dest,track}=streams.at(-1)
              if(!track.enabled)throw Error("Mic muted during playback")
              const src=ac.createBufferSource()
              src.buffer=await ac.decodeAudioData(Uint8Array.from(atob(wav),c=>c.charCodeAt(0)).buffer)
              src.connect(dest);src.start()
            }""",base64.b64encode(wav).decode())
            page.wait_for_function("x=>document.querySelector('.liveVoice[open] small')?.textContent.includes(x)",arg=hearing,timeout=3000)
            assert page.evaluate("interrupts")>before, "Speech did not stop playback"
        result=response.value
        assert result.ok,result.text()[:200]
        data=result.json()
        print('Interrupted',lang,path,data.get('sources') or data.get('verdict') or data.get('transcript'))
        page.locator(".liveVoice[open] .actions button").last.click()
        assert page.evaluate("streams.every(s=>s.track.readyState==='ended')")
        return data

    page.goto("http://127.0.0.1:8484/")
    if ui_only:
        lessons=json.loads(Path(__file__).with_name("demo-locales.json").read_text(encoding="utf8"))
        for lang in SCRIPTS:
            page.set_viewport_size({"width":390,"height":844})
            choose(lang)
            for role in ("learner","elder"):
                signup(role,lang)
                title=lessons[lang]["The art of bhunao"]["title"]
                if role=="learner":
                    assert page.locator(".hero h1").inner_text()==title
                    page.locator(".hero .gold").click()
                    page.locator(".freePractice").wait_for()
                else:
                    page.locator(".bar>.green").click()
                    page.locator("#studio").wait_for()
                page.locator("button.close").click()
                page.locator(".profile summary").click()
                pref=page.locator(".detectSpeech input")
                pref.check()
                assert page.evaluate("localStorage.getItem('andaaza-detect-speech')==='1'")
                pref.uncheck()
                page.locator(".profile summary").click()
                logout()
        print("All regional interfaces passed")
        return
    for lang in SAMPLES:
        page.set_viewport_size({"width":390 if lang!="hinglish" else 1280,"height":844})
        choose(lang)
        signup("learner",lang)
        page.locator(".hero .gold").click()
        token=language.set(lang)
        try:
            question,answer,opening=map(sarvam.speak,SAMPLES[lang])
        finally:
            language.reset(token)
        def script_ok(text):
            return bool(re.search(SCRIPTS[lang],text)) and (lang!="hinglish" or not re.search("[अ-ह]",text))
        match=interrupt(".conversation .voiceStart",question,"/companion",lang)
        assert match["supported"] and script_ok(match["sources"][0]["translation"])
        grade=interrupt(".freePractice .voiceStart",answer,"/practice",lang)
        assert grade["verdict"]=="correct",grade
        page.locator("button.close").click()
        logout()
        signup("elder",lang)
        page.locator(".bar>.green").click()
        result=interrupt("#studio .voiceStart",opening,"/process",lang)
        assert script_ok(result["transcript"]),result["transcript"]
        follow=result["draft"]["follow_up"]
        print('Next prompt',follow)
        assert follow and script_ok(follow)
        page.locator("button.close").click()
        logout()
    print("Multilingual interruptions passed")
