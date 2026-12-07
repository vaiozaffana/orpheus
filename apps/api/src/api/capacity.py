from repo_db.models import DiscoveryOperation, ProductionRun, Project
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

RUNNING = ("queued", "running", "cancelling")


def has_capacity(database: Session, owner: str, *, run: bool, paid: bool) -> bool:
    """The caller holds the owner row lock until the operation is committed."""
    runs = select(ProductionRun.id).where(
        ProductionRun.owner_id == owner, ProductionRun.status.in_(RUNNING)
    )
    discovery = (
        select(DiscoveryOperation.id)
        .join(Project)
        .where(Project.owner_id == owner, DiscoveryOperation.status.in_(("queued", "running")))
    )
    if run and database.scalar(runs.limit(1)) is not None:
        return False
    if not run and database.scalar(discovery.offset(1).limit(1)) is not None:
        return False
    if not paid:
        return True
    paid_discovery = discovery.where(
        or_(
            DiscoveryOperation.request["provider"].as_string() != "fixture",
            DiscoveryOperation.request["planning_connection_id"].as_string().is_not(None),
        )
    )
    return (
        database.scalar(runs.where(ProductionRun.graph_version == "live-v1").limit(1)) is None
        and database.scalar(paid_discovery.limit(1)) is None
    )
