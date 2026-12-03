from repo_queue import ExampleJobResult

from worker.tasks import run_example_job


def test_task_serializes_the_public_result() -> None:
    result = run_example_job.run({"message": "hello"})
    assert set(result) == {"processedAt"}
    assert ExampleJobResult.model_validate(result).processed_at.utcoffset() is not None
