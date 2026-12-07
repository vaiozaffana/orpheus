from datetime import timedelta
from logging import getLogger
from random import uniform
from uuid import UUID

from celery import Celery
from repo_db.models import AgentTask, DiscoveryOperation, ProductionRun, RunDispatch, utc_now
from repo_queue.contracts import (
    AGENT_TASK_NAME,
    DISCOVERY_TASK_NAME,
    RUN_TASK_NAME,
    AgentDelivery,
    DiscoveryDelivery,
    RunDelivery,
)
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session, sessionmaker

logger = getLogger(__name__)


def dispatch_discovery(factory: sessionmaker[Session], app: Celery) -> None:
    now = utc_now()
    with factory.begin() as database:
        rows = database.scalars(
            select(DiscoveryOperation)
            .where(
                DiscoveryOperation.status.in_(("queued", "running")),
                DiscoveryOperation.dispatch_at <= now,
                or_(
                    DiscoveryOperation.lease_expires_at.is_(None),
                    DiscoveryOperation.lease_expires_at <= now,
                ),
            )
            .order_by(DiscoveryOperation.dispatch_at, DiscoveryOperation.id)
            .limit(16)
            .with_for_update(skip_locked=True)
        ).all()
        ids = [row.id for row in rows]
        for row in rows:
            row.dispatch_at = now + timedelta(seconds=5)
    for operation_id in ids:
        payload = DiscoveryDelivery(operation_id=operation_id).model_dump(mode="json")
        try:
            app.send_task(DISCOVERY_TASK_NAME, kwargs={"payload": payload}, retry=False)
        except Exception as error:
            logger.warning("Discovery %s publish failed: %s", operation_id, type(error).__name__)


def due_deliveries(
    factory: sessionmaker[Session],
) -> list[tuple[str, UUID, UUID | None, int]]:
    now = utc_now()
    with factory.begin() as database:
        rows = database.scalars(
            select(RunDispatch)
            .join(ProductionRun, ProductionRun.id == RunDispatch.run_id)
            .outerjoin(AgentTask, AgentTask.id == RunDispatch.agent_task_id)
            .where(
                RunDispatch.state != "closed",
                RunDispatch.available_at <= now,
                or_(
                    and_(
                        RunDispatch.agent_task_id.is_(None),
                        ProductionRun.status.in_(("queued", "running", "cancelling")),
                        or_(
                            ProductionRun.lease_expires_at.is_(None),
                            ProductionRun.lease_expires_at <= now,
                        ),
                    ),
                    and_(
                        RunDispatch.agent_task_id.is_not(None),
                        ProductionRun.status == "running",
                        AgentTask.status.in_(("submitted", "working")),
                        or_(
                            AgentTask.lease_expires_at.is_(None),
                            AgentTask.lease_expires_at <= now,
                        ),
                    ),
                ),
            )
            .order_by(RunDispatch.available_at, RunDispatch.run_id)
            .limit(16)
            .with_for_update(of=RunDispatch, skip_locked=True)
        ).all()
        for row in rows:
            row.state = "publishing"
            row.attempts += 1
            # A lost publish response or delivery becomes eligible again.
            row.available_at = now + timedelta(seconds=15)
        return [(row.dedupe_key, row.run_id, row.agent_task_id, row.attempts) for row in rows]


def dispatch_due(factory: sessionmaker[Session], app: Celery) -> None:
    for dedupe_key, run_id, agent_task_id, attempt in due_deliveries(factory):
        delivered = False
        try:
            if agent_task_id is None:
                task = RUN_TASK_NAME
                payload = RunDelivery(run_id=run_id).model_dump(mode="json")
            else:
                task = AGENT_TASK_NAME
                payload = AgentDelivery(task_id=agent_task_id).model_dump(mode="json")
            app.send_task(
                task,
                kwargs={"payload": payload},
                retry=False,
            )
            delivered = True
        except Exception as error:
            logger.warning(
                "Run %s publish attempt %d failed: %s", run_id, attempt, type(error).__name__
            )
        with factory.begin() as database:
            row = database.get(RunDispatch, dedupe_key, with_for_update=True)
            if row is None or row.state != "publishing" or row.attempts != attempt:
                continue
            row.state = "published" if delivered else "pending"
            if not delivered:
                delay = min(30, 2 ** min(attempt, 5))
                row.available_at = utc_now() + timedelta(seconds=delay + uniform(0, 1))
