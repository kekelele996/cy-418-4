from fastapi import APIRouter, Depends
from src.schemas.review import ReviewCreate, ReviewSubmitOut, ReviewTaskOut, RiskItemOut
from src.controllers import review_controller
from src.middlewares.auth_middleware import require_auth

router = APIRouter(prefix="/api/reviews", tags=["reviews"])


@router.post("", response_model=ReviewSubmitOut)
def submit_review(payload: ReviewCreate, user: dict = Depends(require_auth)):
    return review_controller.submit(user, payload.document_id)


@router.get("/{task_id}/status", response_model=ReviewTaskOut)
def get_task_status(task_id: int, user: dict = Depends(require_auth)):
    return review_controller.get_status(task_id)


@router.get("/{review_id}", response_model=ReviewTaskOut)
def get_review(review_id: int, user: dict = Depends(require_auth)):
    return review_controller.get(review_id)


@router.get("/{review_id}/risks", response_model=list[RiskItemOut])
def get_risks(review_id: int, user: dict = Depends(require_auth)):
    return review_controller.risks(review_id)

