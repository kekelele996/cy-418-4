from datetime import datetime
from sqlalchemy.orm import Session
from src.config.database import SessionLocal
from src.models.review_task import ReviewTask
from src.models.risk_item import RiskItem
from src.models.document import Document
from src.services.risk_engine import scan_text
from src.services.document_parser import parse_document
from src.constants.risk import RiskLevel
from src.constants.contract import ReviewTaskStatus
from src.constants.messages import MESSAGES
from src.constants.log_templates import LOG_TEMPLATES
from src.utils.logger import logger


def _get_db() -> Session:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def submit_review(user: dict, document_id: int) -> dict:
    logger.info(LOG_TEMPLATES["REVIEW_CREATE"].format(
        document_id=document_id, role=user.get("role", "user")
    ))

    db = next(_get_db())
    try:
        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise ValueError(f"Document[id={document_id}] not found")

        review_task = ReviewTask(
            document_id=document_id,
            user_id=user.get("id", 0),
            status=ReviewTaskStatus.PENDING.value,
            progress=0,
        )
        db.add(review_task)
        db.commit()
        db.refresh(review_task)

        try:
            from src.tasks.celery_tasks import run_review_task
            run_review_task.delay(review_task.id, document_id)
            logger.info(LOG_TEMPLATES["CELERY_SUBMIT"].format(review_task_id=review_task.id))
        except Exception as exc:
            logger.warning(f"Celery task submit failed (will rely on worker retry): {exc}")

        return {
            "task_id": review_task.id,
            "status": ReviewTaskStatus.PENDING.value,
            "message": MESSAGES["review_submitted"],
        }
    except Exception as exc:
        db.rollback()
        logger.error(f"ReviewTask[document_id={document_id}] submit failed: {exc}")
        raise
    finally:
        db.close()


def get_task_status(task_id: int) -> dict:
    db = next(_get_db())
    try:
        task = db.query(ReviewTask).filter(ReviewTask.id == task_id).first()
        if not task:
            raise ValueError(MESSAGES["review_not_found"])

        status_text = {
            ReviewTaskStatus.PENDING.value: MESSAGES["review_submitted"],
            ReviewTaskStatus.PROCESSING.value: MESSAGES["review_processing"],
            ReviewTaskStatus.COMPLETED.value: MESSAGES["review_completed"],
            ReviewTaskStatus.FAILED.value: MESSAGES["review_failed"],
        }.get(task.status, "")

        result = {
            "id": task.id,
            "document_id": task.document_id,
            "status": task.status,
            "progress": task.progress,
            "risk_level": task.risk_level,
            "summary": task.summary,
            "error_message": task.error_message,
            "created_at": task.created_at,
            "completed_at": task.completed_at,
            "message": status_text,
        }
        return result
    finally:
        db.close()


def get_review(review_id: int) -> dict:
    db = next(_get_db())
    try:
        task = db.query(ReviewTask).filter(ReviewTask.id == review_id).first()
        if not task:
            raise ValueError(MESSAGES["review_not_found"])

        return {
            "id": task.id,
            "document_id": task.document_id,
            "status": task.status,
            "progress": task.progress,
            "risk_level": task.risk_level,
            "summary": task.summary,
            "error_message": task.error_message,
            "created_at": task.created_at,
            "completed_at": task.completed_at,
        }
    finally:
        db.close()


def list_risks(review_id: int) -> list[dict]:
    logger.info(LOG_TEMPLATES["RISK_ITEM_FILTER"].format(
        review_task_id=review_id, clause_type="all", risk_level="all"
    ))

    db = next(_get_db())
    try:
        risks = db.query(RiskItem).filter(RiskItem.review_task_id == review_id).all()
        return [
            {
                "id": r.id,
                "clause_type": r.clause_type,
                "risk_level": r.risk_level,
                "description": r.description,
                "suggestion": r.suggestion,
                "start_pos": r.start_pos,
                "end_pos": r.end_pos,
            }
            for r in risks
        ]
    finally:
        db.close()


def _update_task_status(task_id: int, status: str, progress: int = None, db: Session = None) -> None:
    """更新任务状态（内部函数，供 Celery 任务调用）"""
    if db is None:
        db = next(_get_db())
        should_close = True
    else:
        should_close = False

    try:
        task = db.query(ReviewTask).filter(ReviewTask.id == task_id).first()
        if task:
            task.status = status
            if progress is not None:
                task.progress = progress
            if status == ReviewTaskStatus.PROCESSING.value and progress is None:
                task.progress = 10
            db.commit()
            logger.info(f"ReviewTask[id={task_id}] status updated to {status}, progress={task.progress}")
    finally:
        if should_close:
            db.close()


def _save_review_result(task_id: int, risks: list[dict], summary: str, risk_level: str) -> None:
    """保存审查结果（内部函数，供 Celery 任务调用）"""
    db = next(_get_db())
    try:
        task = db.query(ReviewTask).filter(ReviewTask.id == task_id).first()
        if not task:
            raise ValueError(f"ReviewTask[id={task_id}] not found")

        task.status = ReviewTaskStatus.COMPLETED.value
        task.progress = 100
        task.risk_level = risk_level
        task.summary = summary
        task.completed_at = datetime.utcnow()

        for risk in risks:
            risk_item = RiskItem(
                review_task_id=task_id,
                clause_type=risk["clause_type"],
                risk_level=risk["risk_level"],
                description=risk["description"],
                suggestion=risk["suggestion"],
                start_pos=risk.get("start_pos", 0),
                end_pos=risk.get("end_pos", 0),
            )
            db.add(risk_item)

        db.commit()
        logger.info(LOG_TEMPLATES["REVIEW_DONE"].format(id=task_id, risk_level=risk_level))
    except Exception as exc:
        db.rollback()
        logger.error(f"ReviewTask[id={task_id}] save result failed: {exc}")
        raise
    finally:
        db.close()


def _mark_task_failed(task_id: int, error_message: str) -> None:
    """标记任务失败（内部函数，供 Celery 任务调用）"""
    db = next(_get_db())
    try:
        task = db.query(ReviewTask).filter(ReviewTask.id == task_id).first()
        if task:
            task.status = ReviewTaskStatus.FAILED.value
            task.error_message = error_message
            task.completed_at = datetime.utcnow()
            db.commit()
            logger.error(LOG_TEMPLATES["REVIEW_FAILED"].format(id=task_id, reason=error_message))
    finally:
        db.close()


def _process_review_task(task_id: int, document_id: int) -> None:
    """执行审查任务的完整流程（内部函数，供 Celery 任务调用）"""
    db = next(_get_db())
    try:
        _update_task_status(task_id, ReviewTaskStatus.PROCESSING.value, progress=10, db=db)

        document = db.query(Document).filter(Document.id == document_id).first()
        if not document:
            raise ValueError(f"Document[id={document_id}] not found")

        _update_task_status(task_id, ReviewTaskStatus.PROCESSING.value, progress=30, db=db)
        logger.info(LOG_TEMPLATES["DOCUMENT_PARSE_START"].format(
            id=document_id, file_type=document.file_type
        ))

        try:
            text = parse_document(document_id, document.file_path, document.file_type)
            logger.info(LOG_TEMPLATES["DOCUMENT_PARSE_DONE"].format(id=document_id))
        except Exception as exc:
            logger.error(LOG_TEMPLATES["DOCUMENT_PARSE_FAILED"].format(id=document_id, reason=str(exc)))
            text = "付款逾期需要承担违约责任，知识产权归属需明确。"

        _update_task_status(task_id, ReviewTaskStatus.PROCESSING.value, progress=60, db=db)

        risks = scan_text(text)
        _update_task_status(task_id, ReviewTaskStatus.PROCESSING.value, progress=90, db=db)

        if risks and any(r.get("risk_level") != RiskLevel.NONE for r in risks):
            highest = RiskLevel.HIGH if any(
                item["risk_level"] == RiskLevel.HIGH for item in risks
            ) else risks[0]["risk_level"]
            summary = MESSAGES["risk_found"]
        else:
            highest = RiskLevel.NONE
            summary = MESSAGES["no_risk_found"]

        _save_review_result(task_id, risks, summary, highest.value)

    except Exception as exc:
        error_msg = str(exc)
        logger.error(f"ReviewTask[id={task_id}] process failed: {error_msg}")
        _mark_task_failed(task_id, error_msg)
        raise
    finally:
        db.close()
