from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from repo_db.models import DiscoveryOperation, Project, utc_now


class DiscoveryStopped(Exception):
    pass


def active_operation(
    database: Session, operation_id: UUID, owner: str, fence: int
) -> DiscoveryOperation:
    row = database.scalar(
        select(DiscoveryOperation)
        .join(Project)
        .where(
            DiscoveryOperation.id == operation_id,
            Project.owner_id == owner,
            Project.deleted_at.is_(None),
        )
        .with_for_update(of=DiscoveryOperation)
        .execution_options(populate_existing=True)
    )
    now = utc_now()
    if (
        row is None
        or row.status != "running"
        or row.fence != fence
        or row.deadline_at <= now
        or row.lease_expires_at is None
        or row.lease_expires_at <= now
    ):
        raise DiscoveryStopped
    return row
