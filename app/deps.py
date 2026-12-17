from fastapi import Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.security import read_token

# auto_error is off because we want our own error format instead of fastapi's
bearer = HTTPBearer(auto_error=False)

def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if creds is None:
        raise AppError(401, "not_logged_in", "send your token as Authorization: Bearer <token>")
    user_id = read_token(creds.credentials)
    user = db.get(User, user_id) if user_id else None
    if user is None:
        raise AppError(401, "bad_token", "that token is invalid or expired")
    return user
