"""Local-only delivery checks. Never contacts a real mailbox or push service."""
import base64
import re
import secrets
import socket
from contextlib import contextmanager
from email import policy
from email.parser import BytesParser
from unittest.mock import patch

from aiosmtpd.controller import Controller
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from requests import Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import alerts
from .db import Delivery


@contextmanager
def capture_mail():
    messages = []
    class Inbox:
        async def handle_DATA(self, server, session, envelope):
            messages.append(BytesParser(policy=policy.default).parsebytes(envelope.content))
            return "250 accepted"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    server=Controller(Inbox(),hostname="127.0.0.1",port=port)
    server.start()
    try:
        with patch.object(alerts,"settings",dict(SMTP_HOST="127.0.0.1",SMTP_PORT=port,
                             SMTP_FROM="alerts@example.com",SMTP_SECURITY="local")):
            yield messages
    finally:
        server.stop()


def subscription():
    def encode(raw):
        return base64.urlsafe_b64encode(raw).decode().rstrip("=")
    key = ec.generate_private_key(ec.SECP256R1()).public_key()
    point = key.public_bytes(serialization.Encoding.X962,serialization.PublicFormat.UncompressedPoint)
    return {"endpoint":"https://fcm.googleapis.com/fcm/send/"+secrets.token_hex(20),
            "keys":{"auth":encode(secrets.token_bytes(16)),"p256dh":encode(point)}}


def check(elder,learner,path,connection):
    with capture_mail() as messages, Session(connection,join_transaction_mode="create_savepoint") as db:
        clients=[elder,learner]
        endpoints=[]
        for client in clients:
            pref=client.get("/api/alerts").raise_for_status().json()
            assert pref["configured"] and not pref["email"] and not pref["push"]
            client.post("/api/alerts/email").raise_for_status()
            assert client.post("/api/alerts/email").status_code==429
            code=re.search(r"\b\d{6}\b",messages[-1].get_content())[0]
            assert client.post("/api/alerts/email/verify",json={"code":str((int(code)+1)%1000000).zfill(6)}).status_code==400
            client.post("/api/alerts/email/verify",json={"code":code}).raise_for_status()
            assert client.post("/api/alerts/email/verify",json={"code":code}).status_code==400
            sub=subscription()
            endpoints.append(sub["endpoint"])
            assert client.put("/api/alerts/push",json=dict(sub,endpoint="https://example.com/test")).status_code==422
            client.put("/api/alerts/push",json=sub).raise_for_status()
            pref=client.get("/api/alerts").json()
            assert pref["email"] and pref["push"]
        learner.post(path,json={"text":"Private test question"}).raise_for_status()
        q=elder.get("/api/elder/questions").json()[0]
        elder.post(f"/api/elder/questions/{q['id']}/answer",json={"text":"Private answer"}).raise_for_status()
        ids=[c.get("/api/notifications").json()["items"][0]["id"] for c in clients]
        assert len(db.scalars(select(Delivery).where(Delivery.notification_id.in_(ids))).all())==4
        calls=[]
        def transport(url,headers,data,**kw):
            assert headers.get("authorization") or headers.get("Authorization")
            assert b"Private" not in data and b"question" not in data
            calls.append(url)
            response=Response()
            response.status_code=[503,201,410][len(calls)-1]
            response._content=b""
            return response
        with patch.object(alerts.DirectSession,"post",side_effect=transport):
            for i in range(4):
                assert alerts.deliver_one(db,ids)
            retry=db.scalar(select(Delivery).where(Delivery.notification_id.in_(ids)))
            assert retry and retry.attempts==1 and retry.due>0
            retry.due=0
            db.commit()
            assert alerts.deliver_one(db,ids)
            assert not alerts.deliver_one(db,ids)
        assert calls==[endpoints[0],endpoints[1],endpoints[0]]
        assert not elder.get("/api/alerts").json()["push"]
        assert len(messages)==4
        for client,msg in zip(clients,messages[2:]):
            assert str(msg["To"])==client.get("/api/auth/me").json()["email"]
            assert "Private" not in msg.get_content() and "#notifications" in msg.get_content()
            client.delete("/api/alerts/email").raise_for_status()
            client.delete("/api/alerts/push").raise_for_status()
            pref=client.get("/api/alerts").json()
            assert not pref["push"] and not pref["email"]
        print("Both roles passed local SMTP verification and alerts, encrypted Web Push with simulated HTTP responses, retries, expired devices and opt-out.")
