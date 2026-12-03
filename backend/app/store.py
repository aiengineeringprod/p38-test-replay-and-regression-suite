"""Durable check runs in PostgreSQL.

One row per check. The unique (tenant, idempotency key) constraint makes replay of a request safe,
and the stored fingerprint rejects a reused key with a different payload. A check still in progress
past the stale window means the harness stopped before its terminal write, so it is reconciled to
unknown_outcome and never reported as a pass.
"""
from __future__ import annotations  # defers annotations: a class in this module defines a method named list

from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from sqlalchemy import DateTime, String, UniqueConstraint, func, select, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from .contracts import CheckRun, DomainError, ErrorInfo


class Base(DeclarativeBase):
    pass


class CheckRunRow(Base):
    __tablename__ = "check_runs"
    __table_args__ = (
        UniqueConstraint("tenant_id", "idempotency_key", name="uq_check_idempotency"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    tenant_id: Mapped[str] = mapped_column(String(80), index=True)
    idempotency_key: Mapped[str] = mapped_column(String(128))
    fingerprint: Mapped[str] = mapped_column(String(64))
    kind: Mapped[str] = mapped_column(String(16))
    status: Mapped[str] = mapped_column(String(24))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    record: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Store:
    def __init__(self, url: str, stale_after_seconds: float = 300.0):
        self.engine: AsyncEngine = create_async_engine(url, pool_pre_ping=True)
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)
        self.stale_after = stale_after_seconds

    async def initialize(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    async def ready(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()

    async def begin(self, run: CheckRun, fingerprint: str) -> tuple[CheckRun, bool]:
        row = CheckRunRow(
            id=str(run.id),
            tenant_id=run.tenant_id,
            idempotency_key=run.idempotency_key,
            fingerprint=fingerprint,
            kind=run.kind,
            status=run.status,
            created_at=run.created_at,
            record=run.model_dump(mode="json"),
        )
        try:
            async with self.sessions() as session, session.begin():
                session.add(row)
            return run, True
        except IntegrityError:
            async with self.sessions() as session:
                existing = (
                    await session.execute(
                        select(CheckRunRow).where(
                            CheckRunRow.tenant_id == run.tenant_id,
                            CheckRunRow.idempotency_key == run.idempotency_key,
                        )
                    )
                ).scalar_one()
            if existing.fingerprint != fingerprint:
                raise DomainError(
                    409, "IDEMPOTENCY_CONFLICT", "Idempotency-Key was used with a different payload"
                ) from None
            return await self._reconcile(existing), False

    async def finish(self, run: CheckRun) -> None:
        async with self.sessions() as session, session.begin():
            row = await session.get(CheckRunRow, str(run.id))
            if row is None:
                raise DomainError(500, "INTERNAL_FAILURE", "Check record disappeared")
            row.status = run.status
            row.record = run.model_dump(mode="json")

    async def get(self, check_id: UUID | str, tenant_id: str) -> CheckRun:
        async with self.sessions() as session:
            row = await session.get(CheckRunRow, str(check_id))
        if row is None or row.tenant_id != tenant_id:
            raise DomainError(404, "CHECK_NOT_FOUND", "No check with that ID in this tenant")
        return await self._reconcile(row)

    async def list(self, tenant_id: str, limit: int = 20) -> list[CheckRun]:
        async with self.sessions() as session:
            rows = (
                (
                    await session.execute(
                        select(CheckRunRow)
                        .where(CheckRunRow.tenant_id == tenant_id)
                        .order_by(CheckRunRow.created_at.desc())
                        .limit(limit)
                    )
                )
                .scalars()
                .all()
            )
        return [CheckRun.model_validate(row.record) for row in rows]

    async def _reconcile(self, row: CheckRunRow) -> CheckRun:
        run = CheckRun.model_validate(row.record)
        age = (datetime.now(UTC) - run.created_at).total_seconds()
        if run.status != "in_progress" or age <= self.stale_after:
            return run
        run.status = "unknown_outcome"
        run.completed_at = datetime.now(UTC)
        run.error = ErrorInfo(
            category="unknown_remote_outcome",
            code="HARNESS_INTERRUPTED",
            message="Harness stopped before a terminal write; outcome is unknown",
            retryable=False,
        )
        async with self.sessions() as session, session.begin():
            stored = await session.get(CheckRunRow, row.id)
            if stored is not None and stored.status == "in_progress":
                stored.status = run.status
                stored.record = run.model_dump(mode="json")
        return run
