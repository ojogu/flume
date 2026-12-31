# ── Celery app factory ────────────────────────────────────────────────────────
# Configures the Celery instance with broker, result backend, queue routing,and beat schedule.

from celery import Celery
from celery.schedules import crontab
from celery.signals import celeryd_init, worker_process_init

from src.utils.sentry import init_sentry

from .celery_config import CeleryConfig

bg_task = Celery(
    "celery",
    include=[
        "celery_app.email",
        "celery_app.download",
        "celery_app.orchestrator",
        "celery_app.webhook",
        "celery_app.operations",
        "celery_app.cleanup",
    ],
)

bg_task.conf.update(
    task_always_eager=False,
)
bg_task.conf.broker_connection_retry_on_startup = True

bg_task.config_from_object(CeleryConfig)


# interval = config.celery_beat_interval
bg_task.conf.beat_schedule = {
    "cleanup-stale-workspaces": {
        "task": "celery_app.cleanup_stale_workspaces",
        "schedule": crontab(minute="*/20"),
    },
}

# Schedule,Crontab Code,Description
# Every 2 minutes,crontab(minute='*/2'),"12:00, 12:02, 12:04..."
# Every hour at minute 2,crontab(minute=2),"12:02, 1:02, 2:02..."
# Every 2 hours,"crontab(hour='*/2', minute=0)","12:00, 2:00, 4:00..."
# Specific minutes,"crontab(minute='0,15,30,45')",Every quarter hour


# Before the worker loads its tasks: Sentry has to wrap them as they are set up.
@celeryd_init.connect
def on_worker_start(**_kwargs):
    init_sentry("flume-worker")


@worker_process_init.connect
def on_worker_process_init(**_kwargs):
    from src.utils.log import configure_structlog
    configure_structlog()
