from src.services import review_service
from src.utils.logger import logger


def submit(user: dict, document_id: int) -> dict:
    try:
        return review_service.submit_review(user, document_id)
    except Exception as exc:
        msg = f"ReviewTask[document_id={document_id}] submit failed: user role={user.get('role')}: {exc}"
        logger.error(msg)
        raise


def get_status(task_id: int) -> dict:
    try:
        return review_service.get_task_status(task_id)
    except Exception as exc:
        msg = f"ReviewTask[task_id={task_id}] get status failed: {exc}"
        logger.error(msg)
        raise


def get(review_id: int) -> dict:
    try:
        return review_service.get_review(review_id)
    except Exception as exc:
        msg = f"ReviewTask[review_id={review_id}] get failed: {exc}"
        logger.error(msg)
        raise


def risks(review_id: int) -> list[dict]:
    try:
        return review_service.list_risks(review_id)
    except Exception as exc:
        msg = f"ReviewTask[review_id={review_id}] list risks failed: {exc}"
        logger.error(msg)
        raise
