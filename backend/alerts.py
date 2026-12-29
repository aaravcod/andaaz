"""Opt-in Web Push alerts. Delivery jobs commit with the Q&A."""
import base64
import json
import logging
import os
import re
import time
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
from .db import HERE, PendingUpload, Delivery, LoginSession, Notification, PushDevice
from .languages import language
from .announcements import LINES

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


@router.get("")
def preferences(request:Request, db:DB, user:User):
    device = db.get(PushDevice,digest(request.cookies[COOKIE]))
    return {"publicKey":public_key(),"push":bool(device)}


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
    if not job.device:  # Retire legacy mailbox jobs without sending.
        return
    session = db.get(LoginSession,job.device)
    dest = db.get(PushDevice,job.device)
    if not dest or not session or session.account_id!=notice.recipient or session.expires<=time.time():
        return
    push(dest,notice.id,LINES[notice.kind][dest.locale])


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
