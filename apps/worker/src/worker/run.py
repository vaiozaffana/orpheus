import json
from datetime import timedelta
from logging import getLogger
from uuid import UUID

import psycopg
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.types import Command
from psycopg.rows import dict_row
from repo_db.models import AgentTask, ProductionRun, Project, RunDispatch, utc_now
from repo_db.production import RunStopped, claim_run, finish_run, lock_run
from repo_queue.handoff import ServiceScope
from sqlalchemy.orm import Session, sessionmaker

from worker.graph import FailedAgent, ProductionGraph
from worker.render import RenderFailed
from worker.settings import Settings

logger = getLogger(__name__)
CHECKPOINT_SCHEMA_LOCK = -271245219


def settle(
    factory: sessionmaker[Session], run_id: UUID, fence: int, failure: str | None = None
) -> None:
    with factory.begin() as database:
        run = lock_run(database, run_id)
        if run is None or run.fence != fence or run.status not in ("running", "cancelling"):
            return
        project = database.get(Project, run.project_id)
        if run.cancel_requested or project is None or project.deleted_at is not None:
            finish_run(database, run, "cancelled")
            return
        if run.deadline_at <= utc_now():
            finish_run(database, run, "failed", "run_deadline")
            return
        if failure:
            run.consecutive_failures += 1
            logger.warning(
                "%s",
                json.dumps(
                    {
                        "event": "run.recovery",
                        "run_id": str(run.id),
                        "fence": fence,
                        "attempt_failures": run.consecutive_failures,
                        "error_code": failure,
                    }
                ),
            )
            if failure != "fixture_processing_failed" or run.consecutive_failures >= 3:
                finish_run(database, run, "needs_action", failure)
                return
        else:
            run.consecutive_failures = 0
        run.lease_expires_at = None
        dispatch = database.get(RunDispatch, f"run:{run.id}", with_for_update=True)
        if dispatch is not None:
            dispatch.available_at = utc_now() + timedelta(
                seconds=2**run.consecutive_failures if failure else 3
            )


def run_task_ready(factory: sessionmaker[Session], run_id: UUID, task_id: UUID) -> bool:
    with factory() as database:
        task = database.get(AgentTask, task_id)
        return (
            task is not None
            and task.run_id == run_id
            and task.status in ("completed", "failed", "canceled")
        )


def advance(factory: sessionmaker[Session], settings: Settings, run_id: UUID) -> None:
    if len(settings.internal_secret.get_secret_value().encode()) < 32:
        raise ValueError("The production fixture service secret is required.")
    conn_string = settings.database_url.replace("postgresql+psycopg://", "postgresql://", 1)
    key = int.from_bytes(run_id.bytes[:8], byteorder="big", signed=True)
    with psycopg.connect(
        conn_string, autocommit=True, row_factory=dict_row, connect_timeout=5
    ) as connection:
        advisory = connection.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (key,))
        if not (row := advisory.fetchone()) or not row["acquired"]:
            return
        with factory.begin() as database:
            fence = claim_run(database, run_id)
            if fence is None:
                return
            run = database.get(ProductionRun, run_id)
            assert run is not None
            actor = ServiceScope(role="graph", run_id=run_id, sub=run.owner_id, fence=fence)
            config: RunnableConfig = {
                "configurable": {"thread_id": f"{run_id}:{run.graph_version}:{run.recovery_count}"},
                "recursion_limit": 100,
            }
        logger.info(
            "%s",
            json.dumps(
                {
                    "event": "run.claimed",
                    "run_id": str(run_id),
                    "fence": fence,
                    "graph_version": run.graph_version,
                    "recovery": run.recovery_count,
                }
            ),
        )
        failure = None
        try:
            saver = PostgresSaver(
                connection,
                serde=JsonPlusSerializer(pickle_fallback=False, allowed_msgpack_modules=[]),
            )
            connection.execute("SELECT pg_advisory_lock(%s)", (CHECKPOINT_SCHEMA_LOCK,))
            try:
                saver.setup()
            finally:
                connection.execute("SELECT pg_advisory_unlock(%s)", (CHECKPOINT_SCHEMA_LOCK,))
            graph = ProductionGraph(factory, settings, actor).compile(saver)
            snapshot = graph.get_state(config)
            if snapshot.interrupts:
                waiting = snapshot.interrupts[0].value
                task_id = UUID(waiting["task_id"])
                if run_task_ready(factory, run_id, task_id):
                    graph.invoke(Command(resume=True), config, durability="sync")
            elif snapshot.next:
                graph.invoke(None, config, durability="sync")
            else:
                graph.invoke({"run_id": str(run_id)}, config, durability="sync")
        except RunStopped:
            pass
        except (FailedAgent, RenderFailed) as error:
            failure = str(error) or "fixture_task_failed"
        except Exception as error:
            logger.warning("Run %s attempt failed: %s", run_id, type(error).__name__)
            failure = (
                "live_processing_failed"
                if run.graph_version == "live-v1"
                else "fixture_processing_failed"
            )
        finally:
            settle(factory, run_id, fence, failure)
