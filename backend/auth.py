import hashlib
import secrets
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerificationError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, EmailStr, Field, StringConstraints
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import Account, Guest, LoginSession

router = APIRouter(prefix="/api/auth")
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex(32))
COOKIE = "andaaza_session"
TTL = 7 * 86400
attempts = defaultdict(deque)
lock = Lock()


def database(request: Request):
    with Session(request.app.state.engine, expire_on_commit=False) as db:
        yield db


DB = Annotated[Session, Depends(database)]


class Credentials(BaseModel):
    email: EmailStr = Field(max_length=254)
    password: str = Field(min_length=12, max_length=128)


class Registration(Credentials):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
    role: Literal["elder", "learner"]


def throttle(request):
    # Single-process local preview. Limit password work before hashing.
    now = time.monotonic()
    with lock:
        recent = attempts[request.client.host]
        while recent and recent[0] < now - 60:
            recent.popleft()
        if len(recent) >= 30:
            raise HTTPException(429, "Too many attempts. Wait a minute and try again.")
        recent.append(now)


def public(account):
    return {"name": account.name, "role": account.role, "email": account.email}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def current(request: Request, db: DB):
    token = request.cookies.get(COOKIE)
    session = db.get(LoginSession, digest(token)) if token else None
    if not session or session.expires <= time.time():
        raise HTTPException(401, "Please log in again.")
    return db.get(Account, session.account_id)


User = Annotated[Account, Depends(current)]


def profile(user: User):
    return user.id


def elder(user: User):
    if user.role != "elder":
        raise HTTPException(403, "An elder account is required.")
    return user.id


def learner(user: User):
    if user.role != "learner":
        raise HTTPException(403, "A learner account is required.")
    return user.id


Owner = Annotated[str, Depends(profile)]
Elder = Annotated[str, Depends(elder)]
Learner = Annotated[str, Depends(learner)]


def issue(db, account, request, response):
    now = int(time.time())
    previous = digest(request.cookies.get(COOKIE, ""))
    db.execute(delete(LoginSession).where(
        (LoginSession.expires <= now) | (LoginSession.digest == previous)))
    token = secrets.token_urlsafe(32)
    db.add(LoginSession(digest=digest(token), account_id=account.id, expires=now + TTL))
    db.commit()
    response.set_cookie(COOKIE, token, httponly=True, secure=request.url.scheme == "https",
                        samesite="strict", max_age=TTL)
    response.delete_cookie("andaaza")
    return public(account)


@router.post("/signup", status_code=201)
def signup(data: Registration, request: Request, response: Response, db: DB):
    throttle(request)
    account = Account(id=secrets.token_hex(32), email=data.email.lower(), role=data.role,
                      name=data.name, password_hash=hasher.hash(data.password))
    try:
        db.add(Guest(token=account.id))
        db.flush()
        db.add(account)
        db.flush()
        return issue(db, account, request, response)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Unable to create this account. Try logging in instead.") from None


@router.post("/login")
def login(data: Credentials, request: Request, response: Response, db: DB):
    throttle(request)
    account = db.scalar(select(Account).where(Account.email == data.email.lower()))
    try:
        hasher.verify(account.password_hash if account else dummy, data.password)
    except VerificationError:
        raise HTTPException(401, "Incorrect email or password.") from None
    if not account:
        raise HTTPException(401, "Incorrect email or password.")
    return issue(db, account, request, response)


@router.get("/me")
def me(user: User):
    return public(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB):
    db.execute(delete(LoginSession).where(
        LoginSession.digest == digest(request.cookies.get(COOKIE, ""))))
    db.commit()
    response.delete_cookie(COOKIE)


class ConfirmPassword(BaseModel):
    password: str = Field(min_length=12,max_length=128)


class Reset(Credentials):
    key: str = Field(min_length=32,max_length=64)


@router.post("/recovery-key")
def recovery_key(data:ConfirmPassword,request:Request,user:User,db:DB):
    from .db import RecoveryKey
    throttle(request)
    account=db.scalar(select(Account).where(Account.id==user.id).with_for_update().execution_options(populate_existing=True))
    if account.role not in ("elder","learner"):
        raise HTTPException(403,"Use the administrator recovery process.")
    try:
        hasher.verify(account.password_hash,data.password)
    except VerificationError:
        raise HTTPException(403,"Incorrect password.") from None
    key=secrets.token_urlsafe(32)
    db.merge(RecoveryKey(owner=account.id,key_hash=digest(key)))
    db.commit()
    return {"key":key}


@router.post("/reset",status_code=204)
def reset_password(data:Reset,request:Request,db:DB):
    from .db import RecoveryKey
    throttle(request)
    account=db.scalar(select(Account).where(Account.email==data.email.lower()).with_for_update())
    row=db.get(RecoveryKey,account.id,with_for_update=True) if account else None
    valid=secrets.compare_digest(row.key_hash if row else "0"*64,digest(data.key.strip()))
    if not valid or not row or account.role not in ("learner","elder"):
        raise HTTPException(400,"Check your email and recovery key.")
    account.password_hash=hasher.hash(data.password)
    db.delete(row)
    db.execute(delete(LoginSession).where(LoginSession.account_id==account.id))
    db.commit()
