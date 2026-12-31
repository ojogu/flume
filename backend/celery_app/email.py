# ── Celery task definitions ────────────────────────────────────────────────────
# Email dispatch task with retry. Async-to-sync bridge for calling async
# service methods from Celery's synchronous execution context.

from celery_app.celery import bg_task
from src.core.email_service import send_email_notification
from src.utils.log import get_logger

logger = get_logger(__name__)




# 3 retries, 60s apart. When they run out Celery logs the exception as an ERROR
# with its traceback, so only the attempts before that are logged here.
@bg_task.task(bind=True, name="jobs.email.send", max_retries=3, default_retry_delay=60)
def send_email_task(self, to_email, subject, html_content):
    """Send an email via the notification service."""
    try:
        result = send_email_notification(to_email, subject, html_content)
        logger.info(f"Email sent to {to_email}: {result}")
        return result
    except Exception as e:
        logger.warning(
            f"Email attempt {self.request.retries + 1} of {self.max_retries + 1} "
            f"to {to_email} failed: {e}"
        )
        raise self.retry(exc=e)
