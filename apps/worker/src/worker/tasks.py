from collections.abc import Iterator
from contextlib import contextmanager

from repo_db import create_engine, create_session_factory
from repo_queue import EXAMPLE_TASK_NAME
from repo_queue.contracts import (
    AGENT_TASK_NAME,
    DISCOVERY_TASK_NAME,
    DISPATCH_TASK_NAME,
    RUN_TASK_NAME,
    AgentDelivery,
    DiscoveryDelivery,
    RunDelivery,
)
from sqlalchemy.orm import Session, sessionmaker

from worker.agent import process_agent
from worker.app import celery_app, settings
from worker.discovery import process_discovery
from worker.dispatch import dispatch_discovery, dispatch_due
from worker.processors import process_example_job
from worker.run import advance


@celery_app.task(name=EXAMPLE_TASK_NAME)  # type: ignore[untyped-decorator]
def run_example_job(payload: object) -> dict[str, str]:
    result = process_example_job(payload)
    return result.model_dump(mode="json", by_alias=True)


@contextmanager
def sessions() -> Iterator[sessionmaker[Session]]:
    engine = create_engine(settings.database_url)
    try:
        yield create_session_factory(engine)
    finally:
        engine.dispose()


@celery_app.task(name=DISPATCH_TASK_NAME, ignore_result=True)  # type: ignore[untyped-decorator]
def dispatch_production() -> None:
    if settings.production_enabled:
        with sessions() as factory:
            dispatch_due(factory, celery_app)
            dispatch_discovery(factory, celery_app)


@celery_app.task(  # type: ignore[untyped-decorator]
    name=DISCOVERY_TASK_NAME,
    acks_late=True,
    reject_on_worker_lost=True,
    ignore_result=True,
    time_limit=40,
)
def run_discovery(payload: object) -> None:
    job = DiscoveryDelivery.model_validate(payload)
    if settings.production_enabled:
        with sessions() as factory:
            process_discovery(factory, settings, job.operation_id)


@celery_app.task(  # type: ignore[untyped-decorator]
    name=RUN_TASK_NAME,
    acks_late=True,
    reject_on_worker_lost=True,
    ignore_result=True,
    time_limit=540,
)
def run_production(payload: object) -> None:
    job = RunDelivery.model_validate(payload)
    if settings.production_enabled:
        with sessions() as factory:
            advance(factory, settings, job.run_id)


@celery_app.task(  # type: ignore[untyped-decorator]
    name=AGENT_TASK_NAME,
    acks_late=True,
    reject_on_worker_lost=True,
    ignore_result=True,
    time_limit=205,
)
def run_agent_task(payload: object) -> None:
    job = AgentDelivery.model_validate(payload)
    if settings.production_enabled:
        with sessions() as factory:
            process_agent(factory, settings, job.task_id)
