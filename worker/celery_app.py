"""Celery application configuration."""
import os
from celery import Celery

REDIS_URL = os.environ.get("REDIS_URL", "redis://localhost:6379/0")

celery_app = Celery(
    "caseflow",
    broker=REDIS_URL,
    backend=REDIS_URL,
    include=["worker.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    # Periodic tasks
    beat_schedule={
        "timeout-check-every-minute": {
            "task": "worker.tasks.timeout_check_task",
            "schedule": 60.0,
        },
    },
)
