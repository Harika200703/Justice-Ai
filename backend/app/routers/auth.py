import hmac
import secrets
import time
from collections import deque
from datetime import datetime, timedelta, timezone
from threading import Lock

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, status
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import get_db
from app.models import User
from app.schemas import AuthRequest, TokenResponse, UserResponse
from app.security import create_access_token, get_current_user, hash_password, password_binding, pwd_context, verify_password
from app.services.email_service import send_reset_email

router = APIRouter(prefix="/api/auth", tags=["authentication"])


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=1, max_length=4096)
    new_password: str = Field(min_length=8, max_length=128)


# Basic bounded, per-process recovery rate limiter. Use a shared limiter
# before running multiple workers/instances in production.
_attempts = {}
_lock = Lock()
_WINDOW = 900
_MAX_BUCKETS = 10000
_GENERIC = "If an account exists for that email, a password reset link will be sent."


def allow_attempt(key, limit):
    now = time.monotonic()
    with _lock:
        if len(_attempts) >= _MAX_BUCKETS:
            for old_key in list(_attempts):
                if not _attempts[old_key] or _attempts[old_key][-1] <= now - _WINDOW:
                    del _attempts[old_key]
            if key not in _attempts and len(_attempts) >= _MAX_BUCKETS:
                return False
        bucket = _attempts.setdefault(key, deque())
        while bucket and bucket[0] <= now - _WINDOW:
            bucket.popleft()
        if len(bucket) >= limit:
            return False
        bucket.append(now)
        return True


def client_key(request):
    return request.client.host if request.client else "unknown"


@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(payload: AuthRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    if db.query(User).filter(User.email == email).first():
        raise HTTPException(409, "An account with this email already exists.")
    user = User(email=email, password_hash=hash_password(payload.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(409, "An account with this email already exists.")
        raise HTTPException(500, "Could not create account.")
    db.refresh(user)
    return UserResponse(id=user.id, email=user.email)


@router.post("/login", response_model=TokenResponse)
def login(payload: AuthRequest, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    user = db.query(User).filter(User.email == email).first()
    if user is None:
        pwd_context.dummy_verify()
        raise HTTPException(401, "Incorrect email or password.")
    if not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Incorrect email or password.")
    return TokenResponse(access_token=create_access_token(user.id, user.password_hash))


@router.get("/me", response_model=UserResponse)
def me(user: User = Depends(get_current_user)):
    return UserResponse(id=user.id, email=user.email)


@router.post("/forgot-password", status_code=202)
def forgot_password(payload: ForgotPasswordRequest, request: Request, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    email = str(payload.email).strip().lower()
    # Return the same message for unknown accounts and throttled requests.
    if not allow_attempt(("forgot-ip", client_key(request)), 15):
        return {"message": _GENERIC}
    if not allow_attempt(("forgot-global",), 60):
        return {"message": _GENERIC}
    if not allow_attempt(("forgot-email", email), 3):
        return {"message": _GENERIC}
    user = db.query(User).filter(User.email == email).first()
    if user is not None:
        now = datetime.now(timezone.utc)
        token = jwt.encode({"sub": str(user.id), "iss": "justice-ai", "aud": "justice-ai-password-reset", "iat": now,
                            "exp": now + timedelta(minutes=15), "jti": secrets.token_urlsafe(32),
                            "pv": password_binding(user, "reset-v1")}, settings.jwt_secret, algorithm="HS256")
        background_tasks.add_task(send_reset_email, email, token)
    return {"message": _GENERIC}


@router.post("/reset-password")
def reset_password(payload: ResetPasswordRequest, request: Request, db: Session = Depends(get_db)):
    if not allow_attempt(("reset-ip", client_key(request)), 20):
        raise HTTPException(429, "Too many attempts. Please try again later.")
    invalid = HTTPException(400, "This reset link is invalid, expired or already used. Request a new link.")
    try:
        claims = jwt.decode(payload.token, settings.jwt_secret, algorithms=["HS256"], issuer="justice-ai", audience="justice-ai-password-reset",
                            options={"require_exp": True, "require_iat": True, "require_sub": True, "require_iss": True, "require_aud": True, "require_jti": True})
        user_id = int(claims["sub"])
        if user_id <= 0 or not isinstance(claims.get("pv"), str):
            raise ValueError("Invalid reset token")
    except (JWTError, ValueError, TypeError, KeyError):
        raise invalid
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not hmac.compare_digest(claims["pv"], password_binding(user, "reset-v1")):
        raise invalid
    old_hash = user.password_hash
    new_hash = hash_password(payload.new_password)
    # Atomic compare-and-update prevents reuse even for simultaneous requests.
    updated = db.query(User).filter(User.id == user_id, User.password_hash == old_hash).update({User.password_hash: new_hash}, synchronize_session=False)
    if updated != 1:
        db.rollback()
        raise invalid
    db.commit()
    return {"message": "Password reset successful. Sign in with your new password."}
