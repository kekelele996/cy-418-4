from pydantic import BaseModel
from datetime import datetime
from src.constants.risk import RiskLevel
from src.constants.contract import ClauseType, ReviewTaskStatus

class ReviewCreate(BaseModel):
    document_id: int

class RiskItemOut(BaseModel):
    id: int
    clause_type: ClauseType
    risk_level: RiskLevel
    description: str
    suggestion: str

class ReviewTaskOut(BaseModel):
    id: int
    document_id: int
    status: ReviewTaskStatus
    progress: int
    risk_level: RiskLevel
    summary: str
    error_message: str
    created_at: datetime
    completed_at: datetime | None

class ReviewSubmitOut(BaseModel):
    task_id: int
    status: ReviewTaskStatus
    message: str

