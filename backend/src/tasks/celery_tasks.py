from src.config.celery import celery_app
from src.services.review_service import _process_review_task
from src.constants.log_templates import LOG_TEMPLATES
from src.utils.logger import logger

@celery_app.task
def run_review_task(review_task_id: int, document_id: int):
    logger.info(LOG_TEMPLATES["CELERY_SUBMIT"].format(review_task_id=review_task_id))
    try:
        _process_review_task(review_task_id, document_id)
        logger.info(LOG_TEMPLATES["CELERY_DONE"].format(review_task_id=review_task_id))
        return {"status": "success", "review_task_id": review_task_id}
    except Exception as exc:
        logger.error(f"Celery[review_task_id={review_task_id}] failed: {exc}")
        return {"status": "failed", "review_task_id": review_task_id, "error": str(exc)}

