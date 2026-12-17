from datetime import datetime
from sqlalchemy import (
    String, Text, DateTime, ForeignKey, UniqueConstraint, CheckConstraint, Index, func,
)
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base

class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    # unique because two people shouldn't be able to sign up with the same email
    email: Mapped[str] = mapped_column(String(255), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class Supply(Base):
    __tablename__ = "supplies"
    # one person can't have two supplies with the same name but two different
    # people can both have "gloves"
    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_supplies_user_name"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    name: Mapped[str] = mapped_column(String(200))
    unit: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class StockMovement(Base):
    __tablename__ = "stock_movements"
    __table_args__ = (
        # a movement of zero means nothing and is almost certainly a bug
        CheckConstraint("delta <> 0", name="ck_movements_delta_not_zero"),
        # the same key can't be used twice by one user. this is what makes retries safe
        UniqueConstraint("user_id", "idempotency_key", name="uq_movements_user_key"),
        # stock is a sum over a supply's movements and this keeps that lookup quick
        Index("ix_movements_supply", "supply_id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    supply_id: Mapped[int] = mapped_column(ForeignKey("supplies.id"))
    # positive when stock comes in and negative when it's used
    delta: Mapped[int]
    reason: Mapped[str] = mapped_column(String(200))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

class ImportJob(Base):
    __tablename__ = "import_jobs"
    __table_args__ = (
        # a typo in a status would make a job invisible to the worker forever
        CheckConstraint(
            "status in ('queued', 'running', 'done', 'failed')",
            name="ck_import_jobs_status",
        ),
        # the worker looks for queued and expired jobs on every poll
        Index("ix_import_jobs_status", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    csv_text: Mapped[str] = mapped_column(Text)
    rows_total: Mapped[int]
    attempts: Mapped[int] = mapped_column(default=0)
    # while a worker has the job nobody else touches it until this time passes
    locked_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
