# 1. Third-party imports
from fastapi import FastAPI, Depends
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.orm import Session
from datetime import datetime, timezone

# 2. Local application imports
from db import Base, engine, get_db
from models import User
from auth import verify_google_access_token, create_session_token, get_current_user

# 3. Module imports
import models  # noqa: F401 (registers the table)
import os
ALLOWED_ORIGIN = os.environ.get("ALLOWED_ORIGIN", "*")


Base.metadata.create_all(bind=engine)

app = FastAPI(title="Video Speed Controller API")

# The extension calls this API from chrome-extension://<id>.
# We'll lock this down to your real extension id in a later step.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["ALLOWED_ORIGIN"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/health")
def health():
    return {"status": "ok"}

class GoogleLogin(BaseModel):
    access_token: str


def user_out(u: User) -> dict:
    return {"email": u.email, "name": u.name, "plan": u.plan, "trial_uses": u.trial_uses}


@app.post("/auth/google")
def auth_google(body: GoogleLogin, db: Session = Depends(get_db)):
    profile = verify_google_access_token(body.access_token)

    user = db.query(User).filter_by(google_sub=profile["sub"]).first()
    if user is None:
        user = User(
            google_sub=profile["sub"],
            email=profile["email"],
            name=profile.get("name", ""),
        )
        db.add(user)
    else:
        user.name = profile.get("name", user.name)
        user.is_active = True
        user.deactivated_at = None
    db.commit()
    db.refresh(user)

    return {"token": create_session_token(user.id), "user": user_out(user)}


@app.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)


@app.post("/me/deactivate")
def deactivate_me(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    user.is_active = False
    user.deactivated_at = datetime.now(timezone.utc)
    db.commit()
    return {"deactivated": True}