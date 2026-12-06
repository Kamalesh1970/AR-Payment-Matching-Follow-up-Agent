from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.db import get_db
from app.seed.data import reset_and_seed

router = APIRouter(tags=["admin"])


@router.post("/admin/reset-demo", response_model=dict)
def reset_demo_endpoint(db: Session = Depends(get_db)) -> dict:
    counts = reset_and_seed(db)
    return {"status": "reset", "counts": counts}

