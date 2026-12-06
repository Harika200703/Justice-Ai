import hashlib
import hmac
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import get_db
from app.models import User

JWT_ALGORITHM = "HS256"
if len(settings.jwt_secret.encode("utf-8")) < 32 or settings.jwt_secret.strip() in {"CHANGE_ME_BEFORE_RUNNING", "change-me"}:
    raise RuntimeError("Configure a strong JWT_SECRET before starting Justice AI.")
if settings.access_token_expire_minutes <= 0:
    raise RuntimeError("ACCESS_TOKEN_EXPIRE_MINUTES must be positive.")

pwd_context = CryptContext(schemes=["bcrypt_sha256", "bcrypt"], deprecated=["bcrypt"])
bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password):
    return pwd_context.hash(password)


def verify_password(password, hashed):
    try:
        return pwd_context.verify(password, hashed)
    except (ValueError, TypeError):
        return False


def password_binding(user, purpose):
    # Keyed fingerprint, not the password or password hash itself.
    message = f"{purpose}:{user.id}:{user.password_hash}".encode("utf-8")
    return hmac.new(settings.jwt_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()


def create_access_token(user_id, password_hash):
    # Bind access tokens to the current password hash to revoke them on reset.
    from types import SimpleNamespace
    user = SimpleNamespace(id=user_id, password_hash=password_hash)
    now = datetime.now(timezone.utc)
    return jwt.encode({
        "sub": str(user_id), "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_expire_minutes),
        "iss": "justice-ai", "aud": "justice-ai-api",
        "pv": password_binding(user, "access-v1"),
    }, settings.jwt_secret, algorithm=JWT_ALGORITHM)


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme), db: Session = Depends(get_db)):
    unauthorized = HTTPException(401, "Invalid or expired login. Please sign in again.", headers={"WWW-Authenticate": "Bearer"})
    if credentials is None:
        raise unauthorized
    try:
        claims = jwt.decode(credentials.credentials, settings.jwt_secret, algorithms=[JWT_ALGORITHM], issuer="justice-ai", audience="justice-ai-api", options={"require_exp": True, "require_iat": True, "require_sub": True, "require_iss": True, "require_aud": True})
        user_id = int(claims["sub"])
        if user_id <= 0 or not isinstance(claims.get("pv"), str):
            raise ValueError("Invalid token")
    except (JWTError, ValueError, TypeError, KeyError):
        raise unauthorized
    user = db.query(User).filter(User.id == user_id).first()
    if user is None or not hmac.compare_digest(claims["pv"], password_binding(user, "access-v1")):
        raise unauthorized
    return user
