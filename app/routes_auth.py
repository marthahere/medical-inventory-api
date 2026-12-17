from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from app.db import get_db
from app.errors import AppError
from app.models import User
from app.schemas import RegisterIn, LoginIn
from app.security import hash_password, check_password, make_token

router = APIRouter(prefix="/auth", tags=["auth"])

@router.post("/register", status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    email = body.email.lower()
    email_taken = AppError(409, "email_taken", "that email already has an account", "email")

    if db.scalar(select(User).where(User.email == email)):
        raise email_taken

    user = User(email=email, password_hash=hash_password(body.password))
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        # somebody registered this exact email between our check and the insert
        db.rollback()
        raise email_taken
    return {"id": user.id, "email": user.email}

@router.post("/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == body.email.lower()))
    # same message whether the email doesn't exist or the password is wrong
    # that way nobody can use login to find out who has an account
    if user is None or not check_password(body.password, user.password_hash):
        raise AppError(401, "invalid_credentials", "email or password is wrong")
    return {"access_token": make_token(user.id), "token_type": "bearer"}
