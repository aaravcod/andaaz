"""Short, generic Bulbul alerts. The read flag is independent of playback."""
import secrets
import time
from hashlib import sha256
from threading import Lock

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import sarvam
from .auth import DB, Owner
from .db import Account, AnnouncementAudio, AnnouncementSetting, Announced, Notification, ReplyAudio
from .languages import language

router = APIRouter(prefix="/api/announcements")
LINES = {
    "question": {
        "en": "A learner sent you a question.",
        "hi": "एक विद्यार्थी ने आपको सवाल भेजा है।",
        "hinglish": "Ek learner ne aapko sawaal bheja hai.",
        "ta": "ஒரு மாணவர் உங்களுக்கு ஒரு கேள்வி அனுப்பியுள்ளார்.",
        "bn": "একজন শিক্ষার্থী আপনাকে একটি প্রশ্ন পাঠিয়েছেন।",
        "te": "ఒక అభ్యాసకుడు మీకు ఒక ప్రశ్నను పంపారు.",
        "mr": "एका शिकणाऱ्याने तुम्हाला प्रश्न पाठवला आहे.",
        "gu": "એક શીખનારે તમને પ્રશ્ન મોકલ્યો છે.",
        "kn": "ಒಬ್ಬ ಕಲಿಯುವವರು ನಿಮಗೆ ಒಂದು ಪ್ರಶ್ನೆಯನ್ನು ಕಳುಹಿಸಿದ್ದಾರೆ.",
        "ml": "ഒരു പഠിതാവ് നിങ്ങൾക്ക് ഒരു ചോദ്യം അയച്ചിട്ടുണ്ട്.",
        "pa": "ਇੱਕ ਸਿੱਖਣ ਵਾਲੇ ਨੇ ਤੁਹਾਨੂੰ ਇੱਕ ਸਵਾਲ ਭੇਜਿਆ ਹੈ।",
        "or": "ଜଣେ ଶିକ୍ଷାର୍ଥୀ ଆପଣଙ୍କୁ ଏକ ପ୍ରଶ୍ନ ପଠାଇଛନ୍ତି।",
        "as": "এজন শিক্ষানবিচে আপোনালৈ এটা প্ৰশ্ন পঠিয়াইছে।"
    },
    "reply": {
        "en": "Your teacher answered your question.",
        "hi": "आपके शिक्षक ने आपके सवाल का जवाब दिया है।",
        "hinglish": "Aapke teacher ne aapke sawaal ka jawaab diya hai.",
        "ta": "உங்கள் ஆசிரியர் உங்கள் கேள்விக்குப் பதிலளித்துள்ளார்.",
        "bn": "আপনার শিক্ষক আপনার প্রশ্নের উত্তর দিয়েছেন।",
        "te": "మీ ఉపాధ్యాయుడు మీ ప్రశ్నకు సమాధానం ఇచ్చారు.",
        "mr": "तुमच्या शिक्षकाने तुमच्या प्रश्नाचे उत्तर दिले आहे.",
        "gu": "તમારા શિક્ષકે તમારા પ્રશ્નનો જવાબ આપ્યો છે.",
        "kn": "ನಿಮ್ಮ ಶಿಕ್ಷಕರು ನಿಮ್ಮ ಪ್ರಶ್ನೆಗೆ ಉತ್ತರಿಸಿದ್ದಾರೆ.",
        "ml": "നിങ്ങളുടെ അധ്യാപകൻ നിങ്ങളുടെ ചോദ്യത്തിന് മറുപടി നൽകി.",
        "pa": "ਤੁਹਾਡੇ ਅਧਿਆਪਕ ਨੇ ਤੁਹਾਡੇ ਸਵਾਲ ਦਾ ਜਵਾਬ ਦਿੱਤਾ ਹੈ।",
        "or": "ଆପଣଙ୍କ ଶିକ୍ଷକ ଆପଣଙ୍କ ପ୍ରଶ୍ନର ଉତ୍ତର ଦେଇଛନ୍ତି।",
        "as": "আপোনাৰ শিক্ষকে আপোনাৰ প্ৰশ্নৰ উত্তৰ দিছে।"
    },
    "voice": {
        "en": "Your teacher sent a voice reply.",
        "hi": "आपके शिक्षक ने आवाज़ में जवाब भेजा है।",
        "hinglish": "Aapke teacher ne voice reply bheja hai.",
        "ta": "உங்கள் ஆசிரியர் குரல் பதிவாகப் பதில் அனுப்பியுள்ளார்.",
        "bn": "আপনার শিক্ষক কণ্ঠবার্তায় উত্তর দিয়েছেন।",
        "te": "మీ ఉపాధ్యాయుడు వాయిస్ రిప్లైని పంపారు.",
        "mr": "तुमच्या शिक्षकाने आवाजात उत्तर पाठवले आहे.",
        "gu": "તમારા શિક્ષકે વૉઇસ રિપ્લાય મોકલ્યો છે.",
        "kn": "ನಿಮ್ಮ ಶಿಕ್ಷಕರು ಧ್ವನಿ ಸಂದೇಶದ ಮೂಲಕ ಉತ್ತರವನ್ನು ಕಳುಹಿಸಿದ್ದಾರೆ.",
        "ml": "നിങ്ങളുടെ അധ്യാപകൻ ഒരു വോയ്‌സ് മറുപടി അയച്ചിട്ടുണ്ട്.",
        "pa": "ਤੁਹਾਡੇ ਅਧਿਆਪਕ ਨੇ ਆਵਾਜ਼ ਰਾਹੀਂ ਜਵਾਬ ਭੇਜਿਆ ਹੈ।",
        "or": "ଆପଣଙ୍କ ଶିକ୍ଷକ ଏକ ଭଏସ୍ ରିପ୍ଲାଏ ପଠାଇଛନ୍ତି।",
        "as": "আপোনাৰ শিক্ষকে এটা ভইচ ৰিপ্লাই পঠিয়াইছে।"
    },
    "questions": {
        "en": "You have new learner questions.",
        "hi": "विद्यार्थियों के नए सवाल आए हैं।",
        "hinglish": "Learners ke naye sawaal aaye hain.",
        "ta": "மாணவர்களிடமிருந்து புதிய கேள்விகள் வந்துள்ளன.",
        "bn": "শিক্ষার্থীদের নতুন প্রশ্ন এসেছে।",
        "te": "మీకు కొత్త అభ్యాసకుల ప్రశ్నలు ఉన్నాయి.",
        "mr": "तुमच्याकडे शिकणाऱ्यांचे नवीन प्रश्न आहेत.",
        "gu": "તમારી પાસે શીખનારાઓના નવા પ્રશ્નો છે.",
        "kn": "ನಿಮಗೆ ಕಲಿಯುವವರ ಹೊಸ ಪ್ರಶ್ನೆಗಳಿವೆ.",
        "ml": "നിങ്ങൾക്ക് പുതിയ പഠിതാക്കളുടെ ചോദ്യങ്ങളുണ്ട്.",
        "pa": "ਤੁਹਾਡੇ ਕੋਲ ਸਿੱਖਣ ਵਾਲਿਆਂ ਦੇ ਨਵੇਂ ਸਵਾਲ ਹਨ।",
        "or": "ଆପଣଙ୍କ ପାଖରେ ନୂଆ ଶିକ୍ଷାର୍ଥୀଙ୍କ ପ୍ରଶ୍ନ ଅଛି।",
        "as": "আপোনাৰ ওচৰত নতুন শিক্ষানবিচৰ প্ৰশ্ন আছে।"
    },
    "replies": {
        "en": "You have new replies from your teachers.",
        "hi": "आपके शिक्षकों के नए जवाब आए हैं।",
        "hinglish": "Aapke teachers ke naye replies aaye hain.",
        "ta": "உங்கள் ஆசிரியர்களிடமிருந்து புதிய பதில்கள் வந்துள்ளன.",
        "bn": "আপনার শিক্ষকদের কাছ থেকে নতুন উত্তর এসেছে।",
        "te": "మీ ఉపాధ్యాయుల నుండి మీకు కొత్త సమాధానాలు వచ్చాయి.",
        "mr": "तुमच्याकडे शिक्षकांकडून नवीन उत्तरे आली आहेत.",
        "gu": "તમારી પાસે તમારા શિક્ષકો તરફથી નવા જવાબો છે.",
        "kn": "ನಿಮ್ಮ ಶಿಕ್ಷಕರಿಂದ ನಿಮಗೆ ಹೊಸ ಉತ್ತರಗಳಿವೆ.",
        "ml": "നിങ്ങളുടെ അധ്യാപകരിൽ നിന്ന് പുതിയ മറുപടികൾ വന്നിട്ടുണ്ട്.",
        "pa": "ਤੁਹਾਡੇ ਅਧਿਆਪਕਾਂ ਵੱਲੋਂ ਨਵੇਂ ਜਵਾਬ ਆਏ ਹਨ।",
        "or": "ଆପଣଙ୍କ ପାଖରେ ଶିକ୍ଷକମାନଙ୍କଠାରୁ ନୂଆ ଉତ୍ତର ଅଛି।",
        "as": "আপোনাৰ শিক্ষকসকলৰ পৰা নতুন ৰিপ্লাই আহিছে।"
    }
}
locks = {kind: Lock() for kind in LINES}


def waiting(owner):
    return select(Notification.id).where(
        Notification.recipient==owner, Notification.seen.is_(False),
        ~select(Announced).where(Announced.notification_id==Notification.id).exists())


def status(db,owner):
    setting=db.get(AnnouncementSetting,owner)
    if not setting or not setting.enabled:
        return {}
    return {"announcements":True,"pending_voice":bool(db.scalar(waiting(owner).limit(1)))}


class Preference(BaseModel):
    enabled: bool = Field(strict=True)


@router.put("",status_code=204)
def configure(data:Preference,db:DB,owner:Owner):
    db.get(Account,owner,with_for_update=True)
    row=db.get(AnnouncementSetting,owner,with_for_update=True)
    if not row:
        row=AnnouncementSetting(owner=owner)
        db.add(row)
    row.enabled=data.enabled
    if not data.enabled:
        row.token,row.until,row.batch=None,0,[]
    db.commit()


@router.post("/claim")
def claim(db:DB,owner:Owner):
    # Serialize simultaneous tabs, and recover automatically after a crashed tab.
    row=db.get(AnnouncementSetting,owner,with_for_update=True)
    now=int(time.time())
    if not row or not row.enabled or row.until>now:
        return Response(status_code=204)
    ids=list(db.scalars(waiting(owner).order_by(Notification.id.desc()).limit(500)))
    if not ids:
        return Response(status_code=204)
    notice=db.get(Notification,ids[0])
    kind=notice.kind
    if len(ids)>1:
        kind+="s"
    elif kind=="reply" and db.get(ReplyAudio,notice.question_id):
        kind="voice"
    row.token,row.until,row.batch=secrets.token_hex(16),now+60,ids
    db.commit()
    return {"token":row.token,"kind":kind}


class Playback(BaseModel):
    token: str = Field(pattern=r"^[0-9a-f]{32}$")
    played: bool = Field(strict=True)


@router.post("/finish",status_code=204)
def finish(data:Playback,db:DB,owner:Owner):
    row=db.get(AnnouncementSetting,owner,with_for_update=True)
    if not row or not row.token or not secrets.compare_digest(data.token,row.token):
        raise HTTPException(409,"Announcement no longer active.")
    if data.played:
        ids=db.scalars(select(Notification.id).where(Notification.recipient==owner,Notification.id.in_(row.batch)))
        db.add_all(Announced(notification_id=i) for i in ids)
    row.token,row.until,row.batch=None,0,[]
    db.commit()


@router.post("/audio/{kind}")
def audio(kind:str,db:DB,owner:Owner):
    if kind not in LINES:
        raise HTTPException(404,"Unknown announcement.")
    locale=language.get()
    text=LINES[kind]["en" if locale == "as" else locale]
    key=sha256(f"{sarvam.VOICE_MODEL}:{locale}:{text}".encode()).hexdigest()
    db.rollback()
    with locks[kind]:
        cached=db.get(AnnouncementAudio,key)
        if cached:
            return Response(cached.audio,media_type="audio/wav",headers={"X-Narration-Cache":"hit"})
        db.rollback()
        wav=sarvam.speak(text)
        db.add(AnnouncementAudio(digest=key,audio=wav))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            if not db.get(AnnouncementAudio,key):
                raise
    return Response(wav,media_type="audio/wav",headers={"X-Narration-Cache":"miss"})
