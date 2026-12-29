"""Opt-in Web Push and verified email alerts. Delivery jobs commit with the Q&A."""
import base64
import json
import logging
import os
import re
import secrets
import smtplib
import ssl
import time
from email.message import EmailMessage
from functools import lru_cache

import requests
from cryptography.hazmat.primitives import serialization as pem
from cryptography.hazmat.primitives.asymmetric import ec
from dotenv import dotenv_values
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field
from pywebpush import webpush, WebPushException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .auth import COOKIE, DB, User, digest
from .db import HERE, Account, PendingUpload, Delivery, EmailAlert, LoginSession, Notification, PushDevice
from .languages import language
from .announcements import LINES

VERIFICATION = {
    "as": [
        "ইমেইল প্ৰমাণীকৰণ",
        "আপোনাৰ Andaaza কোডটো হ'ল {code}। ই ১০ মিনিটত ম্যাদ উকলি যাব। যদি আপুনি সতৰ্কবাণীৰ বাবে অনুৰোধ কৰা নাছিল, তেন্তে ইয়াক আওকাণ কৰক।"
    ],
    "gu": [
        "ઈમેલ ચકાસણી",
        "તમારો Andaaza કોડ {code} છે. તે 10 મિનિટમાં સમાપ્ત થઈ જશે. જો તમે એલર્ટની વિનંતી ન કરી હોય તો આને અવગણો."
    ],
    "kn": [
        "ಇಮೇಲ್ ಪರಿಶೀಲನೆ",
        "ನಿಮ್ಮ Andaaza ಕೋಡ್ {code} ಆಗಿದೆ. ಇದು 10 ನಿಮಿಷಗಳಲ್ಲಿ ಮುಕ್ತಾಯಗೊಳ್ಳುತ್ತದೆ. ನೀವು ಎಚ್ಚರಿಕೆಗಳನ್ನು ಕೇಳದಿದ್ದರೆ ಇದನ್ನು ನಿರ್ಲಕ್ಷಿಸಿ."
    ],
    "ml": [
        "ഇമെയിൽ പരിശോധന",
        "നിങ്ങളുടെ Andaaza കോഡ് {code} ആണ്. ഇത് 10 മിനിറ്റിനുള്ളിൽ അവസാനിക്കും. നിങ്ങൾ അലർട്ടുകൾ ആവശ്യപ്പെട്ടിട്ടില്ലെങ്കിൽ ഇത് അവഗണിക്കുക."
    ],
    "mr": [
        "ईमेल पडताळणी",
        "तुमचा Andaaza कोड {code} आहे. तो १० मिनिटांत कालबाह्य होईल. जर तुम्ही अलर्टची विनंती केली नसेल तर याकडे दुर्लक्ष करा."
    ],
    "or": [
        "ଇମେଲ୍ ଯାଞ୍ଚ",
        "ଆପଣଙ୍କର Andaaza କୋଡ୍ ହେଉଛି {code}। ଏହା ୧୦ ମିନିଟରେ ଶେଷ ହୋଇଯିବ। ଯଦି ଆପଣ ଆଲର୍ଟ ପାଇଁ ଅନୁରୋଧ କରିନାହାଁନ୍ତି, ତେବେ ଏହାକୁ ଅଣଦେଖା କରନ୍ତୁ।"
    ],
    "pa": [
        "ਈਮੇਲ ਵੈਰੀਫਿਕੇਸ਼ਨ",
        "ਤੁਹਾਡਾ Andaaza ਕੋਡ {code} ਹੈ। ਇਹ 10 ਮਿੰਟਾਂ ਵਿੱਚ ਖਤਮ ਹੋ ਜਾਵੇਗਾ। ਜੇਕਰ ਤੁਸੀਂ ਅਲਰਟ ਦੀ ਮੰਗ ਨਹੀਂ ਕੀਤੀ ਸੀ ਤਾਂ ਇਸਨੂੰ ਨਜ਼ਰਅੰਦਾਜ਼ ਕਰ ਦਿਓ।"
    ],
    "te": [
        "ఈమెయిల్ ధృవీకరణ",
        "మీ Andaaza కోడ్ {code}. ఇది 10 నిమిషాల్లో గడువు ముగుస్తుంది. మీరు అలర్ట్‌లను అడగకపోతే దీన్ని పట్టించుకోకండి."
    ]
}

ALERT_FOOTER = {
    "en": "Open Andaaza to read it or change alerts.",
    "hi": "पढ़ने या सूचनाएँ बदलने के लिए Andaaza खोलें।",
    "hinglish": "Padhne ya alerts badalne ke liye Andaaza kholein.",
    "ta": "படிக்க அல்லது அறிவிப்புகளை மாற்ற Andaaza திறக்கவும்.",
    "bn": "পড়তে বা বিজ্ঞপ্তি বদলাতে Andaaza খুলুন।",
    "te": "దీన్ని చదవడానికి లేదా అలర్ట్‌లను మార్చడానికి Andaazaను తెరవండి.",
    "mr": "ते वाचण्यासाठी किंवा अलर्ट बदलण्यासाठी Andaaza उघडा.",
    "gu": "તેને વાંચવા અથવા એલર્ટ બદલવા માટે Andaaza ખોલો.",
    "kn": "ಅದನ್ನು ಓದಲು ಅಥವಾ ಎಚ್ಚರಿಕೆಗಳನ್ನು ಬದಲಾಯಿಸಲು Andaaza ಅನ್ನು ತೆರೆಯಿರಿ.",
    "ml": "ഇത് വായിക്കാനോ അലർട്ടുകൾ മാറ്റാനോ Andaaza തുറക്കുക.",
    "pa": "ਇਸਨੂੰ ਪੜ੍ਹਨ ਜਾਂ ਅਲਰਟ ਬਦਲਣ ਲਈ ਆਂਦਾਜ਼ਾ ਖੋਲ੍ਹੋ।",
    "or": "ଏହାକୁ ପଢ଼ିବା କିମ୍ବା ଆଲର୍ଟ ପରିବର୍ତ୍ତନ କରିବା ପାଇଁ Andaaza ଖୋଲନ୍ତୁ।",
    "as": "ইয়াক পঢ়িবলৈ বা এলাৰ্ট সলনি কৰিবলৈ Andaaza খোলক।"
}

router = APIRouter(prefix="/api/alerts")
settings = {**dotenv_values(HERE.parent / ".env"), **os.environ}
KEY = type(HERE)(settings.get("VAPID_KEY_PATH") or HERE / ".vapid.pem")
log = logging.getLogger(__name__)


@lru_cache
def public_key():
    if not KEY.exists():
        private = ec.generate_private_key(ec.SECP256R1())
        try:
            with os.fdopen(os.open(KEY,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600),"wb") as f:
                f.write(private.private_bytes(pem.Encoding.PEM, pem.PrivateFormat.PKCS8, pem.NoEncryption()))
        except FileExistsError:
            pass
    private = pem.load_pem_private_key(KEY.read_bytes(), password=None)
    raw = private.public_key().public_bytes(pem.Encoding.X962, pem.PublicFormat.UncompressedPoint)
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


def mail_ready():
    return bool(settings.get("SMTP_HOST") and settings.get("SMTP_FROM"))


def mail(address, subject, body):
    host = settings["SMTP_HOST"]
    mode = settings.get("SMTP_SECURITY", "starttls")
    port = int(settings.get("SMTP_PORT") or (465 if mode=="ssl" else 587))
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = settings["SMTP_FROM"], address, subject
    msg.set_content(body)
    context = ssl.create_default_context()
    if mode == "ssl":
        server = smtplib.SMTP_SSL(host, port, timeout=10, context=context)
    elif mode == "starttls" or (mode=="local" and host in ("localhost","127.0.0.1")):
        server = smtplib.SMTP(host, port, timeout=10)
    else:
        raise ValueError("Invalid SMTP security setting")
    with server:
        if mode=="starttls":
            server.starttls(context=context)
        if settings.get("SMTP_USER"):
            server.login(settings["SMTP_USER"], settings["SMTP_PASSWORD"])
        server.send_message(msg)


@router.get("")
def preferences(request:Request, db:DB, user:User):
    row = db.get(EmailAlert,user.id)
    device = db.get(PushDevice,digest(request.cookies[COOKIE]))
    return {"publicKey":public_key(),"push":bool(device),"email":bool(row and row.enabled),
            "configured":mail_ready(),"pending":bool(row and row.code_hash and row.requested+600>time.time())}


@router.post("/email",status_code=204)
def request_code(db:DB,user:User):
    if not mail_ready():
        raise HTTPException(503,"Email delivery is not configured.")
    db.get(Account,user.id,with_for_update=True)
    row = db.get(EmailAlert,user.id)
    now = int(time.time())
    if row and (row.enabled or now-row.requested<60):
        raise HTTPException(429,"Wait one minute before requesting another code.")
    code = f"{secrets.randbelow(1000000):06d}"
    row = row or EmailAlert(owner=user.id)
    row.locale, row.requested, row.attempts = language.get(), now, 0
    row.code_hash = digest(user.id+code)
    db.add(row)
    db.commit()
    try:
        subject, template = VERIFICATION.get(row.locale, (
            "Email verification",
            "Your Andaaza code is {code}. It expires in 10 minutes. Ignore this if you did not request alerts."
        ))
        mail(user.email, "Andaaza " + subject, template.replace("{code}", code))
    except Exception:
        raise HTTPException(503,"Could not send the email. Check the mail server settings.") from None


class Verification(BaseModel):
    code: str = Field(pattern=r"^[0-9]{6}$")


@router.post("/email/verify",status_code=204)
def verify(data:Verification, db:DB, user:User):
    row = db.get(EmailAlert,user.id,with_for_update=True)
    if not row or not row.code_hash or row.requested+600<=time.time() or row.attempts>=5:
        raise HTTPException(400,"Request a new verification code.")
    if not secrets.compare_digest(row.code_hash,digest(user.id+data.code)):
        row.attempts+=1
        db.commit()
        raise HTTPException(400,"Incorrect verification code.")
    row.enabled, row.code_hash = True, None
    db.commit()


@router.delete("/email",status_code=204)
def unsubscribe(db:DB,user:User):
    row = db.get(EmailAlert,user.id,with_for_update=True)
    if row:
        row.enabled, row.code_hash = False, None
        db.execute(delete(Delivery).where(Delivery.device.is_(None),Delivery.notification_id.in_(
            select(Notification.id).where(Notification.recipient==user.id))))
        db.commit()


class Keys(BaseModel):
    auth: str = Field(pattern=r"^[A-Za-z0-9_-]{22}$")
    p256dh: str = Field(pattern=r"^[A-Za-z0-9_-]{87}$")


class Subscription(BaseModel):
    endpoint: str = Field(max_length=2048)
    keys: Keys


# Only known browser push services. Never follow a subscription URL redirect.
PROVIDERS = re.compile(r"https://(?:fcm\.googleapis\.com|updates\.push\.services\.mozilla\.com|"
                       r"(?:[a-z0-9-]+\.)?push\.apple\.com|[a-z0-9-]+\.notify\.windows\.com)/[!-~]+")


@router.put("/push",status_code=204)
def subscribe(data:Subscription,request:Request,db:DB,user:User):
    if not PROVIDERS.fullmatch(data.endpoint):
        raise HTTPException(422,"Unsupported push provider.")
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(),base64.urlsafe_b64decode(data.keys.p256dh+"="))
    except ValueError:
        raise HTTPException(422,"Invalid browser subscription.") from None
    sid = digest(request.cookies[COOKIE])
    db.execute(delete(PushDevice).where(PushDevice.endpoint==data.endpoint,PushDevice.session_id!=sid))
    db.merge(PushDevice(session_id=sid,endpoint=data.endpoint,keys=data.keys.model_dump(),locale=language.get()))
    db.commit()


@router.delete("/push",status_code=204)
def disable_push(request:Request,db:DB,user:User):
    db.execute(delete(PushDevice).where(PushDevice.session_id==digest(request.cookies[COOKIE])))
    db.commit()


def enqueue(db, notice):
    db.flush()
    now = int(time.time())
    email = db.get(EmailAlert,notice.recipient)
    if email and email.enabled:
        db.add(Delivery(notification_id=notice.id,due=now))
    sessions = select(PushDevice.session_id).join(LoginSession).where(
        LoginSession.account_id==notice.recipient,LoginSession.expires>now)
    for sid in db.scalars(sessions):
        db.add(Delivery(notification_id=notice.id,device=sid,due=now))


class DirectSession(requests.Session):
    def post(self,*args,**kwargs):
        kwargs["allow_redirects"] = False
        return super().post(*args,**kwargs)


def send(db,job):
    notice = db.get(Notification,job.notification_id)
    user = db.get(Account,notice.recipient)
    if job.device:
        session = db.get(LoginSession,job.device)
        dest = db.get(PushDevice,job.device)
        if not dest or not session or session.account_id!=user.id or session.expires<=time.time():
            return
    else:
        dest = db.get(EmailAlert,user.id)
        if not dest or not dest.enabled:
            return
    body = LINES[notice.kind][dest.locale]
    if not job.device:
        link = (settings.get("APP_URL") or "http://127.0.0.1:8000").rstrip("/")+"/#notifications"
        mail(user.email,"Andaaza · "+body,body+"\n\n"+ALERT_FOOTER[dest.locale]+"\n"+link)
        return
    push(dest,notice.id,body)


def push(dest,notice_id,body):
    with DirectSession() as client:
        webpush(subscription_info={"endpoint":dest.endpoint,"keys":dest.keys},
                data=json.dumps({"id":notice_id,"body":body}),vapid_private_key=str(KEY),
                vapid_claims={"sub":settings.get("VAPID_SUBJECT") or "mailto:admin@example.com"},
                requests_session=client,timeout=10,ttl=3600)


def deliver_one(db, only=None):
    query = select(Delivery).where(Delivery.due<=int(time.time()),Delivery.attempts<5)
    if only is not None:
        query = query.where(Delivery.notification_id.in_(only))
    job = db.scalar(query.order_by(Delivery.due,Delivery.id).limit(1).with_for_update(skip_locked=True))
    if not job:
        return False
    try:
        send(db,job)
    except Exception as exc:
        if isinstance(exc,WebPushException) and getattr(exc.response,"status_code",None) in (404,410):
            db.execute(delete(PushDevice).where(PushDevice.session_id==job.device))
        else:
            job.attempts+=1
            job.due=int(time.time())+30*2**(job.attempts-1)
            log.warning("Alert job %s attempt %s failed (%s)",job.id,job.attempts,type(exc).__name__)
    else:
        db.delete(job)
    db.commit()
    return True


def drain(engine):
    """Bound delivery work to one request. Future inbox polls retry due jobs."""
    try:
        with Session(engine) as db:
            db.execute(delete(PendingUpload).where(PendingUpload.expires <= int(time.time())))
            db.commit()
            for _ in range(5):
                if not deliver_one(db):
                    break
    except Exception as exc:
        log.warning("Alert delivery deferred (%s)", type(exc).__name__)


def worker(engine,stop):
    while not stop.is_set():
        try:
            with Session(engine) as db:
                if deliver_one(db):
                    continue
        except Exception as exc:
            log.warning("Alert worker unavailable (%s)",type(exc).__name__)
        stop.wait(3)
