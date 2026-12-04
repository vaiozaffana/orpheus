from repo_queue import create_celery
from repo_queue.contracts import DISPATCH_TASK_NAME

from worker.settings import Settings

settings = Settings()
celery_app = create_celery(settings.redis_url, include=["worker.tasks"])
celery_app.conf.beat_schedule = {
    "dispatch-production-outbox": {"task": DISPATCH_TASK_NAME, "schedule": 1.0},
}
celery_app.conf.broker_transport_options = {"visibility_timeout": 900}
