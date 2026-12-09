import os
from datetime import datetime, timedelta, timezone

import jwt
import requests
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from db import get_db  # imported first so .env is loaded
from models import User

GOOGLE_CLIENT_ID = os.environ["GOOGLE_CLIENT_ID"]
JWT_SECRET = os.environ["JWT_SECRET"]
JWT_ALG = "HS256"
JWT_DAYS = 30

bearer = HTTPBearer(auto_error=False)


def verify_google_access_token(access_token: str) -> dict:
    """Confirm the token is valid AND was issued for our client ID."""
    try:
        r = requests.get(
            "https://oauth2.googleapis.com/tokeninfo",
            params={"access_token": access_token},
            timeout=10,
        )
        if r.status_code != 200:
            raise HTTPException(401, "Invalid Google token")
        if r.json().get("aud") != GOOGLE_CLIENT_ID:
            raise HTTPException(401, "Token was not issued for this app")

        p = requests.get(
            "https://www.googleapis.com/oauth2/v3/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        if p.status_code != 200:
            raise HTTPException(401, "Could not read Google profile")
    except requests.RequestException:
        raise HTTPException(502, "Could not reach Google")

    profile = p.json()
    if not profile.get("sub") or not profile.get("email"):
        raise HTTPException(401, "Incomplete Google profile")
    if not profile.get("email_verified"):
        raise HTTPException(401, "Email not verified")
    return profile


def create_session_token(user_id: int) -> str:
    payload = {
        "sub": str(user_id),
        "exp": datetime.now(timezone.utc) + timedelta(days=JWT_DAYS),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def get_current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise HTTPException(401, "Not signed in")
    try:
        data = jwt.decode(creds.credentials, JWT_SECRET, algorithms=[JWT_ALG])
    except jwt.PyJWTError:
        raise HTTPException(401, "Session expired or invalid")
    user = db.get(User, int(data["sub"]))
    if user is None:
        raise HTTPException(401, "User not found")
    if not user.is_active:
        raise HTTPException(403, "Account deactivated")
    return user