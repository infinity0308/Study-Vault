import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("studyvault")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.conf.task_annotations = {
    "apps.ingestion.tasks.process_document_task": {
        "ignore_result": True,
        "soft_time_limit": 3600,
        "time_limit": 3900,
    },
    "apps.ingestion.tasks.delete_document_task": {
        "ignore_result": True,
        "soft_time_limit": 600,
        "time_limit": 660,
    },
}
app.autodiscover_tasks()


@app.task(bind=True, ignore_result=True)
def debug_task(self):
    print(f"Request: {self.request!r}")
