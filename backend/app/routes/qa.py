
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies.auth import require_patient
from app.models import User
from app.rag.qa_service import answer_medical_question


router = APIRouter(
    prefix="/qa",
    tags=["Medical Question Answering"]
)


class QuestionRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)

    @field_validator("question")
    @classmethod
    def validate_question(cls, value: str) -> str:
        value = value.strip()

        if not value:
            raise ValueError("Question cannot be empty.")

        return value


@router.post("/ask")
def ask_medical_question(
    request: QuestionRequest,
    db: Session = Depends(get_db),
    current_patient: User = Depends(require_patient)
):
    try:
        return answer_medical_question(
            db=db,
            patient_id=current_patient.id,
            question=request.question
        )

    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error

    except Exception as error:
        # Do not expose internal errors or patient information.
        raise HTTPException(
            status_code=500,
            detail="Unable to process your medical question. Please try again."
        ) from error
