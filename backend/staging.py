"""Entrypoint only for the isolated staging stack. The app has no host ports."""
import os
import secrets
import hashlib
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from starlette.requests import HTTPConnection, Request
from starlette.responses import HTMLResponse, RedirectResponse, Response


def secret(name):
    value=(Path("/run/secrets")/name).read_text(encoding="utf8").strip()
    if not value:
        raise RuntimeError("Missing staging secret: "+name)
    return value


os.environ["DATABASE_URL"]="postgresql+psycopg://stage:"+secret("postgres")+"@db:5432/andaaza_stage"
os.environ["SARVAM_API_KEY"]=secret("sarvam")
access=secret("access").encode()
if len(access)<24:
    raise RuntimeError("Staging passcode too short")
origin=os.environ["APP_URL"].rstrip("/")
host=urlsplit(origin).netloc
if not host or origin!="https://"+host:
    raise RuntimeError("Invalid staging origin")
cookie="__Host-andaaza-stage"
ticket=hashlib.sha256(access+origin.encode()).hexdigest().encode()

from .main import app

HEADERS={"Cache-Control":"private, no-store","X-Robots-Tag":"noindex, nofollow",
         "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'",
         "Referrer-Policy":"same-origin"}
PAGE="""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Andaaza · Staging</title><style>
body{background:#faf6ee;color:#183e34;display:grid;min-height:100svh;margin:0;place-items:center;font:16px/1.5 system-ui}
main{width:min(360px,85vw)}h1{font:700 46px Georgia;margin:0}small{letter-spacing:.13em;color:#994323}
input,button{display:block;margin:10px 0 16px;width:100%;padding:14px;border-radius:12px;font:inherit;box-sizing:border-box}
input{border:1px solid #afbfad}button{background:#215749;color:white;border:0;cursor:pointer}
</style><main><small>PRIVATE STAGING</small><h1>Andaaza</h1>
<p>Use test accounts and sample recordings only.</p>
<form method="post" action="/stage-entry"><label>Staging passcode
<input required type="password" name="access" maxlength="128" autocomplete="off"></label>
<button>Continue to Andaaza</button></form></main></html>"""


async def application(scope,receive,send):
    if scope["type"]=="lifespan":
        return await app(scope,receive,send)
    connection=HTTPConnection(scope)
    valid_host=(connection.headers.get("host")==host and
                connection.headers.get("x-forwarded-proto")=="https")
    authenticated=secrets.compare_digest(connection.cookies.get(cookie,"").encode(),ticket)
    if scope["type"]=="websocket":
        if not valid_host or not authenticated or connection.headers.get("origin")!=origin:
            return await send({"type":"websocket.close","code":1008})
        return await app({**scope,"scheme":"wss"},receive,send)
    if not valid_host:
        response=Response(status_code=403,headers=HEADERS)
    elif scope["path"]=="/stage-entry" and scope["method"]=="POST":
        request=Request(scope,receive)
        response=HTMLResponse(PAGE.replace("<form",'<p role="alert">Invalid passcode.</p><form'),403,headers=HEADERS)
        length=request.headers.get("content-length","")
        if request.headers.get("origin")==origin and length.isdigit() and len(length)<=4 and int(length)<=512:
            raw=(await request.body()).decode("utf8",errors="replace")
            value=parse_qs(raw).get("access",[""])[0].strip().encode()
            if secrets.compare_digest(value,access):
                response=RedirectResponse("/",303,headers=HEADERS)
                response.set_cookie(cookie,ticket.decode(),secure=True,httponly=True,samesite="lax",max_age=86400)
    elif authenticated:
        async def private_send(message):
            if message["type"]=="http.response.start":
                headers=[(k,v) for k,v in message["headers"] if k.lower()!=b"cache-control"]
                message={**message,"headers":[*headers,(b"cache-control",b"private, no-store"),
                                             (b"x-robots-tag",b"noindex, nofollow")]}
            await send(message)
        return await app({**scope,"scheme":"https"},receive,private_send)
    elif scope["path"]=="/" and scope["method"]=="GET":
        response=HTMLResponse(PAGE,headers=HEADERS)
    else:
        response=Response(status_code=403,headers=HEADERS)
    await response(scope,receive,send)
