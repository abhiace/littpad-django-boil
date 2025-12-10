import logging
from typing import Iterable, Optional

from celery import Celery
from django.conf import settings
from django.db import connection
from kombu import Exchange, Queue
from kombu.common import Broadcast
from .storage import normalize_blob_reference


logger = logging.getLogger(__name__)


def _build_celery_app() -> Optional[Celery]:
    broker_url = getattr(settings, "CELERY_BROKER_URL", None)
    if not broker_url:
        logger.warning("CELERY_BROKER_URL is not configured; skipping Celery initialization.")
        return None

    app = Celery("portal.tasks", broker=broker_url)
    transport_options = getattr(settings, "CELERY_BROKER_TRANSPORT_OPTIONS", None)
    if transport_options:
        app.conf.broker_transport_options = transport_options

    app.conf.task_queues = (
        Queue('celery', Exchange('celery'), routing_key='celery'),
        Queue(
            'broadcast.tasks',
            Exchange('broadcast.tasks', type='fanout'),
            durable=False,
            auto_delete=True,
        ),
    )
    return app


celery_app = _build_celery_app()


def _broadcast_task(task_name: str, *, args: Optional[Iterable] = None, kwargs: Optional[dict] = None) -> None:
    if not celery_app:
        logger.warning("Celery app is not initialized; cannot broadcast task %s", task_name)
        return

    task_args = list(args or [])
    task_kwargs = dict(kwargs or {})
    
    # Add tenant_id (schema_name) as the last parameter
    tenant_id = connection.schema_name
    task_kwargs['tenant_id'] = tenant_id

    try:
        t = celery_app.send_task(
            task_name,
            args=task_args,
            kwargs=task_kwargs,
        )
        print("task - ------")
        print("bqt - ------ {}".format(task_name))
        print(t)
        print("broadcast tasks called!")
    except Exception:  # pragma: no cover - network / routing failure
        print("Failed to broadcast %s", task_name)
