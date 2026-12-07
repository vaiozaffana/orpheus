import json
from datetime import datetime

from repo_db import create_engine, create_session_factory
from repo_db.models import DiscoveryOperation, ProductionRun, RunDispatch, UsageLedger, utc_now
from sqlalchemy import func, select
from sqlalchemy.engine import Result
from sqlalchemy.orm import Session

from worker.settings import Settings


def counts(rows: Result[tuple[str, int]]) -> dict[str, int]:
    return {str(row["status"]): int(row["total"]) for row in rows.mappings()}


def age(created_at: datetime | None) -> int:
    return max(0, int((utc_now() - created_at).total_seconds())) if created_at else 0


def status(database: Session) -> dict[str, object]:
    pending = ("queued", "running", "cancelling")
    return {
        "runs_by_state": counts(
            database.execute(
                select(ProductionRun.status, func.count().label("total")).group_by(
                    ProductionRun.status
                )
            )
        ),
        "discovery_by_state": counts(
            database.execute(
                select(DiscoveryOperation.status, func.count().label("total")).group_by(
                    DiscoveryOperation.status
                )
            )
        ),
        "oldest_active_run_seconds": age(
            database.scalar(
                select(func.min(ProductionRun.created_at)).where(ProductionRun.status.in_(pending))
            )
        ),
        "due_deliveries": database.scalar(
            select(func.count())
            .select_from(RunDispatch)
            .where(
                RunDispatch.state != "closed",
                RunDispatch.available_at <= utc_now(),
            )
        ),
        "expired_run_leases": database.scalar(
            select(func.count())
            .select_from(ProductionRun)
            .where(
                ProductionRun.status.in_(pending),
                ProductionRun.lease_expires_at <= utc_now(),
            )
        ),
        "unknown_external_operations": database.scalar(
            select(func.count())
            .select_from(UsageLedger)
            .where(
                UsageLedger.status == "outcome_unknown",
            )
        ),
        "resumed_runs": database.scalar(
            select(func.count())
            .select_from(ProductionRun)
            .where(
                ProductionRun.recovery_count > 0,
            )
        ),
    }


def main() -> None:
    engine = create_engine(Settings().database_url)
    try:
        with create_session_factory(engine)() as database:
            print(json.dumps(status(database), sort_keys=True))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
