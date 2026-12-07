import base64
import json
import os
import socket
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, timedelta
from pathlib import Path
from uuid import uuid4

import pytest
from pydantic import SecretStr
from repo_ai.codex import RunnerReply, RunnerRequest
from repo_ai.config import AiError, seal
from repo_ai.production import LivePlan
from repo_ai.runner import RunnerHandler, execute_cli
from repo_db import Base, create_engine, create_session_factory
from repo_db.models import (
    AgentTask,
    Connection,
    PlanningModelRegistration,
    PreflightPlan,
    ProductionRun,
    Project,
    RunDispatch,
    RunJob,
    ScriptRevision,
    UsageLedger,
    User,
    utc_now,
)
from repo_db.production import claim_run
from repo_queue.fixture import SceneIntent, render_scene
from repo_queue.handoff import Handoff, Skill

from worker import live
from worker.agent import claim_agent, process_agent
from worker.settings import Settings


def setup_task(
    skill: Skill, calls: int = 1, database_url: str = "sqlite:///:memory:"
) -> live.LiveTask:
    engine = create_engine(database_url)
    Base.metadata.create_all(engine)
    factory = create_session_factory(engine)
    settings = Settings(
        ORPHEUS_PRIVATE_AI_ENABLED=True,
        ORPHEUS_PRIVATE_AI_OWNER_ID="operator",
        ORPHEUS_CODEX_BINDING="private-runner",
        ORPHEUS_PLANNING_KEY=SecretStr(base64.b64encode(b"f" * 32).decode()),
    )
    planning = skill == "plan_scenes"
    with factory.begin() as database:
        owner = User(id="operator", name="Operator", email="operator@example.com")
        database.add(owner)
        database.flush()
        planner = Connection(
            id=uuid4(),
            owner_id=owner.id,
            provider="openai_compatible",
            name="Planner",
            base_url="https://example.com/v1",
            model_id="selected-model",
        )
        planner.credential = seal(
            settings, f"{owner.id}:{planner.id}:{planner.base_url}".encode(), "planning-test-key"
        )
        harness = Connection(
            owner_id=owner.id, provider="codex", name="Codex", runtime_binding="private-runner"
        )
        project = Project(owner_id=owner.id, title="Live production")
        database.add_all((planner, harness, project))
        database.flush()
        database.add(
            PlanningModelRegistration(
                connection_id=planner.id,
                revision=1,
                status="configured",
                capabilities={"output_format": "json_schema", "token_limit_field": "max_tokens"},
            )
        )
        script = ScriptRevision(project_id=project.id, revision=1, content="A single scene.")
        database.add(script)
        database.flush()
        limits = LivePlan(
            planning_connection_id=planner.id,
            planning_revision=1,
            execution_connection_id=harness.id,
            execution_revision=1,
            max_planning_tokens=8192,
            max_harness_calls=calls,
            max_harness_seconds=40,
        )
        deadline = utc_now() + timedelta(minutes=5)
        plan = PreflightPlan(
            project_id=project.id,
            script_revision_id=script.id,
            settings={"live": limits.model_dump(mode="json")},
            expires_at=deadline,
            request_hash="a" * 64,
        )
        database.add(plan)
        database.flush()
        run = ProductionRun(
            project_id=project.id,
            owner_id=owner.id,
            plan_id=plan.id,
            status="queued",
            deadline_at=deadline,
            idempotency_key="one-run",
            graph_version="live-v1",
        )
        database.add(run)
        database.flush()
        assert claim_run(database, run.id) == 1
        job = RunJob(run_id=run.id, kind=skill, operation_key="external", input_hash="b" * 64)
        database.add(job)
        database.flush()
        database.add(
            UsageLedger(
                operation_key=job.operation_key,
                provider="openai_compatible" if planning else "codex",
            )
        )
        handoff = Handoff(
            project_id=project.id,
            run_id=run.id,
            operation_id=job.id,
            plan_revision_id=plan.id,
            scene_id=None if planning else uuid4(),
            scene_revision=None if planning else 1,
            skill=skill,
            input_artifact_ids=[script.id],
            expected_output_schema="live-storyboard-v1" if planning else "uss-scene-v1",
            constraints="live-v1",
            budget_reservation_id=job.operation_key,
            deadline_at=deadline.replace(tzinfo=UTC),
            trace_id=run.id,
        )
        task = AgentTask(
            owner_id=owner.id,
            run_id=run.id,
            operation_id=job.id,
            message_id=uuid4(),
            context_id=uuid4(),
            skill=skill,
            request=handoff.model_dump(mode="json"),
            input_hash="c" * 64,
            deadline_at=deadline,
        )
        database.add(task)
        database.flush()
        database.add(
            RunDispatch(
                run_id=run.id,
                agent_task_id=task.id,
                dedupe_key=f"agent:{task.id}",
            )
        )
        claimed = claim_agent(database, task.id)
        assert claimed is not None
    return live.LiveTask(factory, settings, claimed, limits, handoff)


def test_postgres_serializes_budget_across_two_agent_tasks() -> None:
    database_url = os.getenv("M5_BUDGET_DATABASE_URL")
    if not database_url:
        pytest.skip("requires the dedicated M5 PostgreSQL fixture")
    first = setup_task("implement_scene", database_url=database_url)
    with first.factory.begin() as database:
        job = RunJob(
            run_id=first.attempt.run_id,
            kind=first.handoff.skill,
            operation_key="second-external",
            input_hash="e" * 64,
        )
        database.add(job)
        database.flush()
        database.add(UsageLedger(operation_key=job.operation_key, provider="codex"))
        handoff = first.handoff.model_copy(
            update={"operation_id": job.id, "budget_reservation_id": job.operation_key}
        )
        row = AgentTask(
            owner_id=first.attempt.owner_id,
            run_id=first.attempt.run_id,
            operation_id=job.id,
            message_id=uuid4(),
            context_id=uuid4(),
            skill=first.handoff.skill,
            request=handoff.model_dump(mode="json"),
            input_hash="f" * 64,
            deadline_at=first.attempt.deadline_at,
        )
        database.add(row)
        database.flush()
        claimed = claim_agent(database, row.id)
        assert claimed is not None
    second = live.LiveTask(first.factory, first.settings, claimed, first.limits, handoff)

    def reserve(task: live.LiveTask) -> str:
        try:
            task.claim_call(planner=False)
        except AiError as error:
            return str(error)
        return "reserved"

    with ThreadPoolExecutor(max_workers=2) as workers:
        assert sorted(workers.map(reserve, (first, second))) == [
            "codex_budget_exhausted",
            "reserved",
        ]
    with first.factory() as database:
        ledgers = [database.get(UsageLedger, task.key) for task in (first, second)]
        assert sum(ledger.calls_started for ledger in ledgers if ledger) == 1
        assert sum(ledger.seconds_reserved for ledger in ledgers if ledger) == 40


@pytest.mark.parametrize("echoes_key", [False, True])
def test_planner_repairs_once_with_same_model_and_credential(
    monkeypatch: pytest.MonkeyPatch,
    echoes_key: bool,
) -> None:
    task = setup_task("plan_scenes")
    prompts: list[dict[str, object]] = []
    scene = SceneIntent(
        ordinal=0,
        start_frame=0,
        duration_frames=900,
        text="A single scene.",
        visual_direction="Animate a bold caption.",
    )

    def gateway(
        _settings: object,
        base: str,
        key: str,
        path: str,
        payload: dict[str, object],
        timeout: int,
    ) -> dict[str, object]:
        assert (base, key, path) == (
            "https://example.com/v1",
            "planning-test-key",
            "chat/completions",
        )
        assert payload["model"] == "selected-model"
        prompts.append(payload)
        if len(prompts) == 1 and not echoes_key:
            raise AiError("planning_incompatible")
        output = scene.model_dump()
        if len(prompts) == 1:
            output["visual_direction"] = key
        encoded = json.dumps({"scenes": [output]})
        return {
            "choices": [{"finish_reason": "stop", "message": {"content": encoded}}],
            "usage": {"prompt_tokens": 200, "completion_tokens": 110},
        }

    monkeypatch.setattr(live, "gateway_request", gateway)
    monkeypatch.setattr(
        live, "codex_call", lambda *args, **kwargs: pytest.fail("Planner called Codex")
    )
    assert task.plan("A single scene.", "en", 900) == [scene]
    assert "response_format" not in prompts[1]
    with pytest.raises(AiError, match="live_budget_exhausted"):
        task.claim_call(planner=True)
    with task.factory() as database:
        ledger = database.get(UsageLedger, task.key)
        assert ledger is not None and ledger.calls_started == 2
        assert ledger.tokens_reserved == 8192
        assert ledger.tokens_reported == (620 if echoes_key else 310)


def test_codex_kind_validation_and_bounded_repair(monkeypatch: pytest.MonkeyPatch) -> None:
    task = setup_task("implement_scene", calls=2)
    intent = SceneIntent(ordinal=0, start_frame=0, duration_frames=900, text="A single scene.")
    prompts: list[str] = []

    def codex(_settings: object, owner: str, *, prompt: str, **_: object) -> RunnerReply:
        assert owner == "operator" and "planning-test-key" not in prompt
        prompts.append(prompt)
        if len(prompts) == 1:
            return RunnerReply(output='{"layers":[{"type":"script"}]}')
        return RunnerReply(output=json.dumps(render_scene(intent)))

    monkeypatch.setattr(live, "codex_call", codex)
    assert task.implement(intent).scene_id == "scene-1"
    assert len(prompts) == 2 and "Correct the previous" in prompts[1]
    with pytest.raises(AiError, match="live_budget_exhausted"):
        task.claim_call(planner=False)


def test_worker_loss_with_inflight_usage_never_replays() -> None:
    task = setup_task("implement_scene")
    task.claim_call(planner=False)
    with task.factory.begin() as database:
        claimed = database.get(AgentTask, task.attempt.id)
        assert claimed is not None
        claimed.lease_expires_at = utc_now() - timedelta(seconds=2)
    process_agent(task.factory, task.settings, task.attempt.id)
    with task.factory() as database:
        current = database.get(AgentTask, task.attempt.id)
        ledger = database.get(UsageLedger, task.key)
        assert current and current.error_code == "live_outcome_unknown" and current.attempt == 1
        assert ledger and ledger.status == "outcome_unknown" and ledger.calls_started == 1


@pytest.mark.parametrize("disconnect", [False, True])
def test_cli_isolated_environment_and_structured_result(tmp_path: Path, disconnect: bool) -> None:
    executable = tmp_path / "fake-codex"
    started = tmp_path / "fake-codex.pid"
    executable.write_text(f"""#!{sys.executable}
import json, os, sys, time
from pathlib import Path
assert 'OPENAI_API_KEY' not in os.environ and 'DATABASE_URL' not in os.environ
if '--version' in sys.argv:
    print('codex-cli 0.173.0')
elif 'login' in sys.argv:
    print('Logged in using ChatGPT')
else:
    for argument in ('--ephemeral', '--ignore-user-config', '--strict-config', 'read-only'):
        assert argument in sys.argv
    assert sys.stdin.read() == 'approved scene'
    if {disconnect!r}:
        Path({str(started)!r}).write_text(str(os.getpid()))
        time.sleep(30)
    usage = {{'input_tokens': 30, 'output_tokens': 10}}
    print(json.dumps({{'type': 'turn.completed', 'usage': usage}}))
    Path(sys.argv[sys.argv.index('-o') + 1]).write_text(json.dumps({{
        'scene_json': '{{"schema_version": 1}}', 'needs_replan': False
    }}))
""")
    executable.chmod(0o700)
    reply = execute_cli(
        str(executable),
        {"CODEX_HOME": str(tmp_path / "isolated-auth")},
        RunnerRequest(owner="operator", binding="private-runner", prompt="approved scene"),
        lambda: not started.exists(),
    )
    if disconnect:
        assert reply.error == "codex_outcome_unknown"
        with pytest.raises(ProcessLookupError):
            os.kill(int(started.read_text()), 0)
    else:
        assert reply.output == '{"schema_version": 1}' and reply.error is None
        assert reply.tokens_reported == 40


def test_runner_recognizes_an_idle_client_until_it_disconnects() -> None:
    server, client = socket.socketpair()
    with server, client:
        server.settimeout(0.05)
        handler = object.__new__(RunnerHandler)
        handler.request = server
        assert handler.connected()
        client.close()
        assert not handler.connected()
